"""Durable, redacted account evidence for native execution sessions.

This module only stores server-validated projections. It does not parse venue
credentials, call an exchange, or decide whether an order is safe to submit.
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from quant_data.commands import EmergencyState, InvalidTransition, LedgerConflict, identifier
from quant_data.equity_history import EquityAnchor, fold_equity_wallet, read_equity_anchor
from quant_data.mainnet_authorization_evidence import (
    MAINNET_EVIDENCE_MAX_AGE_NS,
    approval_facts_digest,
    fence_unmanaged_orders,
    invalidate_mainnet_authority,
)
from quant_data.mainnet_authorization_models import MainnetReconciliationFacts
from quant_data.models import AccountSession, ReconciliationSnapshot
from quant_data.models import EmergencyState as EmergencyStateRow
from quant_data.native_entry_control import read_entry_control
from quant_data.native_recovery import fence_inflight, reconciliation_clients, require_resolved_dispatches
from quant_data.native_settlement import settle_native_reports
from quant_data.reconciliation_contracts import (
    AccountSessionRecord,
    ReconciliationEnvironment,
    ReconciliationEvidence,
    ReconciliationRecord,
    encode_reconciliation_json,
)
from quant_data.reconciliation_events import (
    persist_native_events,
    resolve_native_events,
)
from quant_data.reconciliation_history import reconciled_fills
from quant_data.risk_observation import ObservedRiskEvent, read_risk_activity

__all__ = ["AccountSessionRecord", "ReconciliationEvidence", "ReconciliationRecord", "ReconciliationStore"]

_MAX_RECONCILIATION_AGE_NS = 30_000_000_000
_MAX_FUTURE_SKEW_NS = 5_000_000_000


class ReconciliationStore:
    """Own append-only evidence revisions and the account protection fence."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
    ) -> None:
        if not isinstance(environment, ReconciliationEnvironment):
            raise TypeError("typed reconciliation environment required")
        self._sessions = sessions
        self._environment = environment

    def _account(self, session: Session, session_id: str) -> AccountSession:
        row = session.get(AccountSession, session_id)
        if row is None or row.environment != self._environment.value:
            raise KeyError("unknown account session")
        return row

    def open_session(
        self,
        session_id: str,
        account_ref: str,
        config_fingerprint: str,
        *,
        expected_uid: str,
        category: str = "linear",
    ) -> AccountSessionRecord:
        identifier(session_id, "session_id")
        identifier(account_ref, "account_ref")
        identifier(expected_uid, "expected_uid")
        identifier(category, "category")
        if category != "linear":
            raise ValueError(f"only {self._environment.value.title()} Linear accounts are supported")
        if len(config_fingerprint) != 64 or any(char not in "0123456789abcdef" for char in config_fingerprint):
            raise ValueError("invalid config fingerprint")
        with self._sessions.begin() as session:
            row = session.get(AccountSession, session_id)
            if row is None:
                binding = AccountSession.account_ref == account_ref
                if self._environment in (ReconciliationEnvironment.DEMO, ReconciliationEnvironment.MAINNET):
                    binding = binding | (AccountSession.expected_uid == expected_uid)
                scoped = session.scalar(
                    select(AccountSession).where(
                        AccountSession.environment == self._environment.value,
                        binding,
                    )
                )
                if scoped is not None:
                    raise LedgerConflict("account session already belongs to another generation")
                row = AccountSession(
                    id=session_id,
                    environment=self._environment.value,
                    account_ref=account_ref,
                    expected_uid=expected_uid,
                    category=category,
                    generation=0,
                    status=EmergencyState.PROTECTED.value,
                    protected=1,
                    protection_reason="initial_reconciliation_required",
                    reconciliation_revision=0,
                    config_fingerprint=config_fingerprint,
                )
                session.add(row)
                session.flush()
            elif (
                row.environment != self._environment.value
                or row.config_fingerprint != config_fingerprint
                or row.account_ref != account_ref
                or row.expected_uid != expected_uid
                or row.category != category
            ):
                raise LedgerConflict("account session configuration mismatch")
            return _session_record(row)

    def begin_generation(self, session_id: str, expected_generation: int) -> AccountSessionRecord:
        """Fence stale owners before restart and require fresh account reconciliation."""
        identifier(session_id, "session_id")
        if type(expected_generation) is not int or expected_generation < 0:
            raise ValueError("invalid expected account generation")
        with self._sessions.begin() as session:
            updated = session.scalar(
                update(AccountSession)
                .where(
                    AccountSession.id == session_id,
                    AccountSession.environment == self._environment.value,
                    AccountSession.generation == expected_generation,
                )
                .values(
                    generation=expected_generation + 1,
                    status=EmergencyState.PROTECTED.value,
                    protected=1,
                    protection_reason="generation_requires_reconciliation",
                )
                .returning(AccountSession.id)
            )
            row = self._account(session, session_id)
            if updated is None:
                raise LedgerConflict("stale account generation")
            fence_inflight(session, row)
            return _session_record(row)

    def account_session(self, session_id: str) -> AccountSessionRecord:
        identifier(session_id, "session_id")
        with self._sessions() as session:
            return _session_record(self._account(session, session_id))

    def account_observation(self, session_id: str) -> tuple[AccountSessionRecord, ReconciliationRecord | None]:
        """Read one coherent account and revision without substituting a previous generation."""
        identifier(session_id, "session_id")
        with self._sessions() as session:
            pair = session.execute(
                select(AccountSession, ReconciliationSnapshot)
                .outerjoin(
                    ReconciliationSnapshot,
                    (ReconciliationSnapshot.session_id == AccountSession.id)
                    & (ReconciliationSnapshot.generation == AccountSession.generation)
                    & (ReconciliationSnapshot.revision == AccountSession.reconciliation_revision),
                )
                .where(AccountSession.id == session_id, AccountSession.environment == self._environment.value)
            ).one_or_none()
            if pair is None:
                raise KeyError("unknown account session")
            account, evidence = pair
            return _session_record(account), None if evidence is None else _record(evidence, self._environment)

    def recent_fills(self, snapshot: ReconciliationRecord) -> tuple[object, ...]:
        if snapshot.environment is not self._environment or not snapshot.complete:
            raise ValueError("fill history requires a complete account snapshot")
        with self._sessions() as session:
            self._account(session, snapshot.session_id)
            return reconciled_fills(session, snapshot)

    def risk_activity(
        self, session_id: str, snapshot: ReconciliationRecord | None
    ) -> tuple[tuple[ObservedRiskEvent, ...], Decimal | None]:
        with self._sessions() as session:
            return read_risk_activity(session, self._account(session, session_id), snapshot, self._environment)

    def record(self, evidence: ReconciliationEvidence) -> ReconciliationRecord:
        if evidence.environment is not self._environment:
            raise LedgerConflict("reconciliation environment mismatch")
        with self._sessions.begin() as session:
            fenced = session.scalar(
                update(AccountSession)
                .where(
                    AccountSession.id == evidence.session_id,
                    AccountSession.environment == self._environment.value,
                    AccountSession.generation == evidence.generation,
                )
                .values(generation=AccountSession.generation)
                .returning(AccountSession.id)
            )
            account = self._account(session, evidence.session_id)
            if fenced is None:
                raise LedgerConflict("stale reconciliation generation")
            resolution = resolve_native_events(session, evidence.session_id, evidence.native_events)
            if resolution.conflict:
                effective = replace(
                    evidence,
                    complete=False,
                    protected_reason="native_event_conflict",
                    native_events=resolution.snapshot_events,
                )
            else:
                effective = replace(evidence, native_events=resolution.snapshot_events)
            wallet, positions, orders, executions, digest = effective.encoded()
            if evidence.revision <= account.reconciliation_revision:
                prior = session.scalar(
                    select(ReconciliationSnapshot).where(
                        ReconciliationSnapshot.session_id == evidence.session_id,
                        ReconciliationSnapshot.revision == evidence.revision,
                    )
                )
                if prior is None or prior.evidence_digest != digest:
                    raise LedgerConflict("reconciliation revision already has different evidence")
                return _record(prior, self._environment)
            if evidence.revision != account.reconciliation_revision + 1:
                raise ValueError("reconciliation revisions must be contiguous")
            if effective.complete:
                try:
                    with session.begin_nested():
                        settle_native_reports(session, account, json.loads(orders), json.loads(executions))
                except (InvalidTransition, LedgerConflict, ValueError):
                    # Keep the incoming digest for deterministic replay of a refused revision.
                    effective = replace(effective, complete=False, protected_reason="native_report_settlement_conflict")
            if effective.complete:
                wallet = encode_reconciliation_json(
                    fold_equity_wallet(session, account.id, json.loads(wallet)), "wallet"
                )
            row = ReconciliationSnapshot(
                session_id=evidence.session_id,
                generation=evidence.generation,
                revision=evidence.revision,
                evidence_digest=digest,
                wallet_json=wallet,
                positions_json=positions,
                orders_json=orders,
                executions_json=executions,
                complete=int(effective.complete),
                protected_reason=effective.protected_reason,
                observed_at_ns=effective.observed_at_ns,
            )
            session.add(row)
            persist_native_events(session, evidence.session_id, resolution.insertable_events)
            if self._environment is ReconciliationEnvironment.MAINNET:
                self._record_mainnet_facts(session, account, row)
            account.reconciliation_revision = evidence.revision
            if not effective.complete:
                account.protected = 1
                account.protection_reason = effective.protected_reason or "incomplete_reconciliation"
                account.status = EmergencyState.PROTECTED.value
                emergency = session.get(EmergencyStateRow, evidence.session_id)
                if emergency is None:
                    session.add(
                        EmergencyStateRow(
                            session_id=evidence.session_id,
                            state=EmergencyState.PROTECTED.value,
                            generation=account.generation,
                            reason=account.protection_reason,
                            command_id=None,
                            updated_at_ns=evidence.observed_at_ns,
                        )
                    )
                else:
                    emergency.state = EmergencyState.PROTECTED.value
                    emergency.generation = account.generation
                    emergency.reason = account.protection_reason
                    emergency.updated_at_ns = evidence.observed_at_ns
            session.flush()
            return _record(row, self._environment)

    def _record_mainnet_facts(self, session: Session, account: AccountSession, row: ReconciliationSnapshot) -> None:
        previous = session.scalar(
            select(ReconciliationSnapshot).where(
                ReconciliationSnapshot.session_id == account.id,
                ReconciliationSnapshot.generation == account.generation,
                ReconciliationSnapshot.revision == account.reconciliation_revision,
            )
        )
        # Ensure the reconciliation FK exists before the Mainnet-only audit trigger runs.
        session.flush()
        facts = (
            approval_facts_digest(
                json.loads(row.wallet_json),
                json.loads(row.positions_json),
                json.loads(row.orders_json),
                json.loads(row.executions_json),
            )
            if row.complete
            else None
        )
        session.add(MainnetReconciliationFacts(session_id=row.session_id, revision=row.revision, digest=facts))
        if facts is None:
            invalidate_mainnet_authority(session, account, row.revision)
        elif previous is not None and not (
            0 <= row.observed_at_ns - previous.observed_at_ns <= MAINNET_EVIDENCE_MAX_AGE_NS
        ):
            # A fresh observation after a gap can support a new approval.
            invalidate_mainnet_authority(session, account, previous.revision)
        else:
            fence_unmanaged_orders(session, account, row)

    def equity_anchor(self, session_id: str) -> EquityAnchor | None:
        with self._sessions() as session:
            self._account(session, session_id)
            return read_equity_anchor(session, session_id)

    def reconciliation_clients(
        self, session_id: str, generation: int, observed: tuple[str, ...] = ()
    ) -> tuple[str, ...]:
        """Read original IDs for open commands and known private observations."""
        with self._sessions() as session:
            account = self._account(session, session_id)
            if account.generation != generation:
                raise LedgerConflict("stale reconciliation generation")
            return reconciliation_clients(session, account, observed)

    @staticmethod
    def require_current_snapshot(
        session: Session,
        session_id: str,
        generation: int,
        revision: int,
        now_ns: int,
        *,
        environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
    ) -> ReconciliationSnapshot:
        """Return only the exact, complete, fresh evidence bound to this generation.

        Callers use this inside their transaction so an activation or dispatch
        claim cannot rely on a complete snapshot from a previous account state.
        """
        if type(now_ns) is not int or now_ns < 0:
            raise ValueError("invalid reconciliation clock")
        snapshot = session.scalar(
            select(ReconciliationSnapshot)
            .join(AccountSession)
            .where(
                AccountSession.environment == environment.value,
                ReconciliationSnapshot.session_id == session_id,
                ReconciliationSnapshot.generation == generation,
                ReconciliationSnapshot.revision == revision,
            )
        )
        if snapshot is None or not snapshot.complete:
            raise ValueError("complete reconciliation is required")
        age_ns = now_ns - snapshot.observed_at_ns
        if age_ns < -_MAX_FUTURE_SKEW_NS or age_ns > _MAX_RECONCILIATION_AGE_NS:
            raise ValueError("reconciliation snapshot is stale or future-dated")
        return snapshot

    def latest(self, session_id: str) -> ReconciliationRecord:
        identifier(session_id, "session_id")
        with self._sessions() as session:
            self._account(session, session_id)
            row = session.scalar(
                select(ReconciliationSnapshot)
                .where(ReconciliationSnapshot.session_id == session_id)
                .order_by(ReconciliationSnapshot.revision.desc())
            )
            if row is None:
                raise KeyError("no reconciliation evidence")
            return _record(row, self._environment)

    def activate(
        self,
        session_id: str,
        expected_generation: int,
        revision: int,
        activated_at_ns: int,
        *,
        demo_entry_revision: int | None = None,
    ) -> AccountSessionRecord:
        """Explicitly clear the protection fence after a complete joined snapshot."""
        if self._environment is ReconciliationEnvironment.MAINNET:
            raise InvalidTransition("Mainnet activation requires its own authorization")
        if self._environment is ReconciliationEnvironment.DEMO and (
            type(demo_entry_revision) is not int or demo_entry_revision < 0
        ):
            raise InvalidTransition("Demo activation is unavailable")
        identifier(session_id, "session_id")
        if type(expected_generation) is not int or expected_generation < 0:
            raise ValueError("invalid expected account generation")
        if type(revision) is not int or revision <= 0:
            raise ValueError("invalid reconciliation revision")
        if type(activated_at_ns) is not int or activated_at_ns < 0:
            raise ValueError("invalid activation clock")
        with self._sessions.begin() as session:
            account = self._account(session, session_id)
            if account.generation != expected_generation or account.reconciliation_revision != revision:
                raise LedgerConflict("stale account reconciliation binding")
            self.require_current_snapshot(
                session,
                session_id,
                expected_generation,
                revision,
                activated_at_ns,
                environment=self._environment,
            )
            activated = session.scalar(
                update(AccountSession)
                .where(
                    AccountSession.id == session_id,
                    AccountSession.environment == self._environment.value,
                    AccountSession.generation == expected_generation,
                    AccountSession.reconciliation_revision == revision,
                )
                .values(protected=0, protection_reason=None, status=EmergencyState.RUNNING.value)
                .returning(AccountSession.id)
            )
            if activated is None:
                raise LedgerConflict("stale account reconciliation binding")
            if self._environment is ReconciliationEnvironment.DEMO:
                entry = read_entry_control(session, session_id)
                if entry.frozen or entry.revision != demo_entry_revision:
                    raise InvalidTransition("stale Demo entry authorization")
            require_resolved_dispatches(session, account)
            session.merge(
                EmergencyStateRow(
                    session_id=session_id,
                    state=EmergencyState.RUNNING.value,
                    generation=expected_generation,
                    reason=None,
                    command_id=None,
                    updated_at_ns=activated_at_ns,
                )
            )
            session.flush()
            return _session_record(account)

    def protect(self, session_id: str, reason: str, *, expected_generation: int | None = None) -> None:
        identifier(session_id, "session_id")
        identifier(reason, "protection reason")
        with self._sessions.begin() as session:
            if expected_generation is not None:
                matched = session.scalar(
                    update(AccountSession)
                    .where(
                        AccountSession.id == session_id,
                        AccountSession.environment == self._environment.value,
                        AccountSession.generation == expected_generation,
                    )
                    .values(protected=1)
                    .returning(AccountSession.id)
                )
                if matched is None:
                    return
            if self._environment is ReconciliationEnvironment.MAINNET:
                session.execute(
                    update(AccountSession)
                    .where(AccountSession.id == session_id, AccountSession.environment == self._environment.value)
                    .values(protected=1)
                )
            row = self._account(session, session_id)
            row.protected = 1
            row.protection_reason = reason
            row.status = EmergencyState.PROTECTED.value
            if self._environment is ReconciliationEnvironment.MAINNET:
                invalidate_mainnet_authority(session, row, row.reconciliation_revision)
            emergency = session.get(EmergencyStateRow, session_id)
            if emergency is not None:
                emergency.state = EmergencyState.PROTECTED.value
                emergency.generation = row.generation
                emergency.reason = reason


def _record(
    row: ReconciliationSnapshot,
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
) -> ReconciliationRecord:
    return ReconciliationRecord(
        row.session_id,
        row.generation,
        row.revision,
        row.evidence_digest,
        json.loads(row.wallet_json),
        json.loads(row.positions_json),
        json.loads(row.orders_json),
        json.loads(row.executions_json),
        bool(row.complete),
        row.protected_reason,
        row.observed_at_ns,
        environment,
    )


def _session_record(row: AccountSession) -> AccountSessionRecord:
    if row.expected_uid is None:
        raise ValueError("account session is missing its expected UID")
    return AccountSessionRecord(
        row.id,
        row.environment,
        row.account_ref,
        row.expected_uid,
        row.category,
        row.generation,
        row.status,
        bool(row.protected),
        row.protection_reason,
        row.reconciliation_revision,
        row.config_fingerprint,
    )
