"""Testnet AI proposal admission into the durable native ledger.

This is deliberately a venue-free boundary.  The returned claim is a durable
handoff for a future native owner; this module never creates an exchange
client, retries a submission, or treats an approved risk decision as a bearer
authorization token.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal, Protocol

from quant_data.commands import CommandRecord, CommandState, Environment, OrderCommand, OrderType, RiskCode, Side
from quant_data.ledger import CommandLedger
from quant_data.native_risk_book import NativeRiskBook
from quant_risk.evaluator import evaluate
from quant_risk.models import RiskContext, RiskPolicy

from .bybit_session import BybitEntrySession, BybitSessionUnavailable, order_intent
from .native_risk_context import bind_native_context


class RiskContextSource(Protocol):
    """Engine-owned source of a fresh private/market context."""

    def context_for(self, command: OrderCommand, book: NativeRiskBook, *, now_ns: int) -> RiskContext: ...


@dataclass(frozen=True)
class NativeDispatchClaim:
    """Durable one-shot claim; no venue response is implied."""

    command_id: str
    native_client_order_id: str
    generation: int
    reconciliation_revision: int
    expires_at_ns: int | None = None


@dataclass(frozen=True)
class NativeAdmissionReceipt:
    command: CommandRecord
    reasons: tuple[str, ...]
    claim: NativeDispatchClaim | None


@dataclass(frozen=True)
class NativeProposal:
    """The only AI input accepted by the Testnet admission boundary."""

    request_id: str
    symbol: str
    side: Literal["buy", "sell"]
    quantity: Decimal
    limit_price: Decimal
    reduce_only: bool = False


_RISK_CODE_BY_REASON = {
    "account_identity": RiskCode.ACCOUNT,
    "trading_permission": RiskCode.ACCOUNT,
    "reconciliation_required": RiskCode.ACCOUNT,
    "insufficient_margin": RiskCode.BALANCE,
    "instrument_precision": RiskCode.INSTRUMENT,
    "emergency_stop": RiskCode.EMERGENCY_STOP,
    "stale_snapshot": RiskCode.STALE_DATA,
    "future_snapshot": RiskCode.STALE_DATA,
}


class NativeAdmission:
    """Serialize one AI proposal through engine risk and native ledger state."""

    def __init__(self, session: BybitEntrySession, ledger: CommandLedger) -> None:
        self._session = session
        self._ledger = ledger

    def admit(
        self,
        command: OrderCommand,
        source: RiskContextSource,
        policy: RiskPolicy,
        *,
        now_ns: int,
        dispatch_before_ns: int | None = None,
    ) -> NativeAdmissionReceipt:
        if command.reduce_only:
            raise BybitSessionUnavailable("native_position_exit_requires_operator_authority")
        account = self._session.require_ready(command.symbol)
        if command.account_ref != account.account_ref or command.environment.value != account.environment:
            raise BybitSessionUnavailable(f"{account.environment}_account_mismatch")
        book = self._ledger.native_risk_book(
            self._session.session_id,
            account.account_ref,
            account.generation,
            account.reconciliation_revision,
            now_ns,
            environment=command.environment,
        )
        context = source.context_for(command, book, now_ns=now_ns)
        if not isinstance(context, RiskContext):
            raise TypeError("risk context source returned an invalid context")
        context = replace(context, now_ms=now_ns // 1_000_000)
        intent = order_intent(command)
        if context.account.account_id != account.account_ref or context.account.environment != account.environment:
            raise BybitSessionUnavailable("risk_context_identity_mismatch")
        expected_snapshot = f"{self._session.session_id}:{account.generation}:{account.reconciliation_revision}"
        if context.snapshot_id != expected_snapshot or not context.account.reconciled:
            raise BybitSessionUnavailable("risk_context_reconciliation_mismatch")
        context = bind_native_context(context, book)
        decision = evaluate(intent, context, policy)
        reason = decision.reasons[0] if decision.reasons else None
        code = RiskCode.APPROVED if decision.approved else _RISK_CODE_BY_REASON.get(reason or "", RiskCode.LIMIT)
        if account.reconciliation_revision <= 0:
            raise BybitSessionUnavailable(f"{account.environment}_reconciliation_missing")
        evaluated_at_ns = now_ns
        expires_at_ns = (
            decision.approved_plan.expires_at_ms * 1_000_000 if decision.approved_plan is not None else now_ns + 1
        )
        if dispatch_before_ns is not None:
            expires_at_ns = min(expires_at_ns, dispatch_before_ns)
        reservation_price = (
            max(context.market.executable_price, intent.price_limit) if decision.approved else intent.price_limit
        )
        record = self._ledger.admit_native(
            command,
            self._session.session_id,
            account.generation,
            account.reconciliation_revision,
            decision.approved,
            code,
            risk_book_version=book.version,
            policy_fingerprint=_fingerprint_policy(policy),
            context_fingerprint=_fingerprint_context(context),
            evaluated_at_ns=evaluated_at_ns,
            expires_at_ns=expires_at_ns,
            reservation_price=reservation_price,
        )
        if not decision.approved:
            return NativeAdmissionReceipt(record, decision.reasons, None)
        claimed, record = self._ledger.claim_native_dispatch(
            record.id,
            self._session.session_id,
            account.generation,
            account.reconciliation_revision,
            now_ns,
        )
        if not claimed or record.state is not CommandState.DISPATCHING:
            raise BybitSessionUnavailable("native_dispatch_claim_unavailable")
        return NativeAdmissionReceipt(
            record,
            (),
            NativeDispatchClaim(
                record.id,
                record.native_client_order_id,
                account.generation,
                account.reconciliation_revision,
                expires_at_ns,
            ),
        )

    def admit_proposal(
        self,
        proposal: NativeProposal,
        source: RiskContextSource,
        policy: RiskPolicy,
        *,
        now_ns: int,
    ) -> NativeAdmissionReceipt:
        """Build an environment/account-scoped command before invoking ``admit``."""
        if not isinstance(proposal, NativeProposal):
            raise TypeError("typed native proposal required")
        if proposal.side not in ("buy", "sell"):
            raise ValueError("native_proposal_side_invalid")
        command = OrderCommand(
            Environment.TESTNET,
            self._session.account_ref,
            proposal.request_id,
            proposal.symbol,
            Side.BUY if proposal.side == "buy" else Side.SELL,
            OrderType.LIMIT,
            proposal.quantity,
            proposal.limit_price,
            proposal.reduce_only,
        )
        return self.admit(command, source, policy, now_ns=now_ns)


def _fingerprint_policy(policy: RiskPolicy) -> str:
    import hashlib
    import json
    from dataclasses import asdict

    return hashlib.sha256(json.dumps(asdict(policy), default=str, sort_keys=True).encode("utf-8")).hexdigest()


def _fingerprint_context(context: RiskContext) -> str:
    import hashlib
    import json

    return hashlib.sha256(json.dumps(context, default=str, sort_keys=True).encode("utf-8")).hexdigest()


__all__ = [
    "NativeAdmission",
    "NativeAdmissionReceipt",
    "NativeDispatchClaim",
    "NativeProposal",
    "RiskContextSource",
]
