"""Durable, idempotent Mainnet proposal queue owned by the native process."""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from time import time_ns

from sqlalchemy import and_, func, select, true
from sqlalchemy.orm import Session, sessionmaker

from .commands import CommandState, Environment, LedgerConflict, fingerprint, identifier
from .mainnet_authorization_events import lock_mainnet_account
from .models import ExecutionCommand, NativeStrategyRequest, ReconciliationSnapshot
from .native_strategy_models import MainnetStrategyAbandonment
from .native_strategy_store import ACTIVE_STRATEGY_PHASES, StrategyQueueUnavailable
from .runtime_order_metrics import RuntimeOrderTotals


@dataclass(frozen=True, slots=True)
class MainnetStrategyRequest:
    request_id: str
    native_request_id: str
    grant_id: str
    grant_digest: str
    generation: int
    reconciliation_revision: int
    expires_at_ns: int
    symbol: str
    strategy_id: str
    strategy_version: str
    evidence_digest: str
    target_exposure: Decimal
    cycle_id: str
    outcome: str
    reason: str | None
    plan_json: str | None
    proposal_revision: int | None = None
    dispatch_revision: int | None = None


@dataclass(frozen=True, slots=True)
class MainnetProposalObservation:
    strategy_id: str
    strategy_version: str
    received_at_ns: int
    recorded_outcome: str
    command_state: CommandState | None


@dataclass(frozen=True, slots=True)
class MainnetStrategyActivity:
    queue_depth: int
    risk_vetoes: int
    latest: MainnetProposalObservation | None


class MainnetStrategyStore:
    """Append-only proposal history with one active request per generation."""

    def __init__(self, sessions: sessionmaker[Session], session_id: str, account_ref: str) -> None:
        self._sessions = sessions
        self._session_id = identifier(session_id, "session_id")
        self._account_ref = identifier(account_ref, "account_ref")

    def get(self, request_id: str) -> MainnetStrategyRequest | None:
        with self._sessions() as session:
            row = session.get(NativeStrategyRequest, (self._session_id, identifier(request_id, "request_id")))
            return None if row is None or row.strategy_id is None else _record(row)

    def activity(self, generation: int) -> MainnetStrategyActivity:
        """Read committed strategy activity and the session's risk admission total."""
        request = NativeStrategyRequest
        command = ExecutionCommand
        active = (
            select(func.count())
            .select_from(request)
            .where(
                request.session_id == self._session_id,
                request.generation == generation,
                request.outcome.in_(ACTIVE_STRATEGY_PHASES),
                request.strategy_id.is_not(None),
            )
        )
        vetoes = select(RuntimeOrderTotals.risk_rejections).where(
            RuntimeOrderTotals.environment == Environment.MAINNET.value,
            RuntimeOrderTotals.session_id == self._session_id,
        )
        latest_proposal = (
            select(
                request.strategy_id, request.strategy_version, request.received_at_ns, request.outcome, command.state
            )
            .outerjoin(
                command,
                and_(
                    command.environment == Environment.MAINNET.value,
                    command.account_ref == self._account_ref,
                    command.request_id == request.native_request_id,
                ),
            )
            .where(request.session_id == self._session_id, request.received_at_ns.is_not(None))
            .order_by(request.received_at_ns.desc(), request.request_id.desc())
            .limit(1)
            .subquery()
        )
        totals = select(active.scalar_subquery(), vetoes.scalar_subquery()).subquery()
        with self._sessions() as session:
            depth, risk, strategy_id, version, received_at_ns, outcome, state = session.execute(
                select(totals, latest_proposal).select_from(totals.outerjoin(latest_proposal, true()))
            ).one()
        latest = None
        if strategy_id is not None and version is not None and received_at_ns is not None and outcome is not None:
            latest = MainnetProposalObservation(
                strategy_id, version, received_at_ns, outcome, None if state is None else CommandState(state)
            )
        return MainnetStrategyActivity(depth, risk if risk is not None else 0, latest)

    def abandon_missing(self, request_id: str) -> None:
        """Permanently close a missing ID. Intake racing this call keeps the original receipt if it wins."""
        request_id = identifier(request_id, "request_id")
        identity = (self._session_id, request_id)
        with self._sessions.begin() as session:
            lock_mainnet_account(session, self._session_id, self._account_ref)
            if session.get(NativeStrategyRequest, identity) is not None:
                raise LedgerConflict("mainnet_strategy_request_already_recorded")
            if session.get(MainnetStrategyAbandonment, identity) is None:
                session.add(
                    MainnetStrategyAbandonment(
                        session_id=self._session_id, request_id=request_id, abandoned_at_ns=time_ns()
                    )
                )

    def enqueue(
        self,
        request_id: str,
        *,
        symbol: str,
        strategy_id: str,
        strategy_version: str,
        evidence_digest: str,
        target_exposure: Decimal,
        cycle_id: str,
        grant_id: str,
        grant_digest: str,
        generation: int,
        reconciliation_revision: int,
        expires_at_ns: int,
        bind_latest_reconciliation: bool = False,
    ) -> MainnetStrategyRequest:
        request_id, cycle_id = identifier(request_id, "request_id"), identifier(cycle_id, "cycle_id")
        if not target_exposure.is_finite() or not Decimal(-1) <= target_exposure <= Decimal(1):
            raise ValueError("mainnet_target_exposure_invalid")
        if not strategy_id or len(strategy_id) > 96 or not strategy_version or len(strategy_version) > 64:
            raise ValueError("mainnet_strategy_reference_invalid")
        if len(evidence_digest) != 64 or any(char not in "0123456789abcdef" for char in evidence_digest):
            raise ValueError("mainnet_evidence_digest_invalid")
        with self._sessions.begin() as session:
            account = lock_mainnet_account(session, self._session_id, self._account_ref)
            identity = (self._session_id, request_id)
            row = session.get(NativeStrategyRequest, identity)
            if row is not None:
                existing = _record(row)
                if (
                    existing.grant_id,
                    existing.grant_digest,
                    existing.generation,
                    existing.proposal_revision if bind_latest_reconciliation else None,
                    existing.symbol,
                    existing.strategy_id,
                    existing.strategy_version,
                    existing.evidence_digest,
                    existing.target_exposure,
                    existing.cycle_id,
                ) != (
                    grant_id,
                    grant_digest,
                    generation,
                    reconciliation_revision if bind_latest_reconciliation else None,
                    symbol,
                    strategy_id,
                    strategy_version,
                    evidence_digest,
                    target_exposure,
                    cycle_id,
                ):
                    raise LedgerConflict("mainnet_strategy_request_conflict")
                return existing
            if session.get(MainnetStrategyAbandonment, identity) is not None:
                raise LedgerConflict("mainnet_strategy_request_abandoned")
            bound_revision = reconciliation_revision
            if bind_latest_reconciliation:
                if type(reconciliation_revision) is not int or reconciliation_revision < 0:
                    raise ValueError("mainnet_strategy_proposal_revision_invalid")
                if account.generation != generation:
                    raise StrategyQueueUnavailable("mainnet_strategy_generation_changed")
                if reconciliation_revision > account.reconciliation_revision:
                    raise StrategyQueueUnavailable("mainnet_strategy_revision_ahead")
                latest = session.scalar(
                    select(ReconciliationSnapshot).where(
                        ReconciliationSnapshot.session_id == self._session_id,
                        ReconciliationSnapshot.generation == account.generation,
                        ReconciliationSnapshot.revision == account.reconciliation_revision,
                        ReconciliationSnapshot.complete == 1,
                    )
                )
                if latest is None:
                    raise StrategyQueueUnavailable("mainnet_strategy_reconciliation_unavailable")
                bound_revision = latest.revision
            active = session.scalar(
                select(NativeStrategyRequest.request_id)
                .where(
                    NativeStrategyRequest.session_id == self._session_id,
                    NativeStrategyRequest.generation == generation,
                    NativeStrategyRequest.outcome.in_(ACTIVE_STRATEGY_PHASES),
                    NativeStrategyRequest.strategy_id.is_not(None),
                )
                .limit(1)
            )
            if active is not None:
                raise StrategyQueueUnavailable("mainnet_strategy_queue_busy")
            native_request_id = "mainnet-strategy-" + fingerprint(f"{self._session_id}:{request_id}")
            row = NativeStrategyRequest(
                session_id=self._session_id,
                request_id=request_id,
                native_request_id=native_request_id,
                grant_id=grant_id,
                grant_digest=grant_digest,
                generation=generation,
                entry_revision=bound_revision,
                expires_at_ns=expires_at_ns,
                symbols_json=json.dumps([symbol], separators=(",", ":")),
                outcome="queued",
                reason=None,
                plan_json=None,
                strategy_id=strategy_id,
                strategy_version=strategy_version,
                evidence_digest=evidence_digest,
                target_exposure=str(target_exposure),
                cycle_id=cycle_id,
                proposal_revision=reconciliation_revision if bind_latest_reconciliation else None,
                dispatch_revision=None,
                received_at_ns=time_ns(),
            )
            session.add(row)
            return _record(row)

    def claim(self, generation: int) -> MainnetStrategyRequest | None:
        with self._sessions.begin() as session:
            row = session.scalar(
                select(NativeStrategyRequest)
                .where(
                    NativeStrategyRequest.session_id == self._session_id,
                    NativeStrategyRequest.generation == generation,
                    NativeStrategyRequest.outcome.in_(("queued", "evaluating")),
                    NativeStrategyRequest.strategy_id.is_not(None),
                )
                .limit(1)
            )
            if row is None:
                return None
            row.outcome = "evaluating"
            return _record(row)

    def record_plan(self, request_id: str, plan: str, dispatch_revision: int | None = None) -> None:
        if len(plan.encode("utf-8")) > 65_536:
            raise ValueError("mainnet_strategy_plan_size")
        if dispatch_revision is not None and (type(dispatch_revision) is not int or dispatch_revision <= 0):
            raise ValueError("mainnet_strategy_dispatch_revision_invalid")
        with self._sessions.begin() as session:
            row = session.get(NativeStrategyRequest, (self._session_id, identifier(request_id, "request_id")))
            if row is None or row.strategy_id is None or row.outcome != "evaluating":
                raise LedgerConflict("mainnet_strategy_request_not_owned")
            if row.plan_json is not None:
                if row.plan_json != plan or row.dispatch_revision != dispatch_revision:
                    raise LedgerConflict("mainnet_strategy_plan_changed")
                return
            row.plan_json = plan
            row.dispatch_revision = dispatch_revision

    def finish(self, request_id: str, outcome: str, reason: str | None) -> None:
        with self._sessions.begin() as session:
            row = session.get(NativeStrategyRequest, (self._session_id, identifier(request_id, "request_id")))
            if row is None or row.strategy_id is None or row.outcome not in {"queued", "evaluating"}:
                raise LedgerConflict("mainnet_strategy_request_not_owned")
            row.outcome, row.reason = outcome, reason


def _record(row: NativeStrategyRequest) -> MainnetStrategyRequest:
    if row.strategy_id is None or row.strategy_version is None or row.evidence_digest is None:
        raise ValueError("mainnet_strategy_metadata_missing")
    return MainnetStrategyRequest(
        row.request_id,
        row.native_request_id,
        row.grant_id,
        row.grant_digest,
        row.generation,
        row.entry_revision,
        row.expires_at_ns,
        json.loads(row.symbols_json)[0],
        row.strategy_id,
        row.strategy_version,
        row.evidence_digest,
        Decimal(row.target_exposure or "0"),
        row.cycle_id or "legacy",
        row.outcome,
        row.reason,
        row.plan_json,
        row.proposal_revision if row.proposal_revision is not None else row.entry_revision,
        row.dispatch_revision,
    )
