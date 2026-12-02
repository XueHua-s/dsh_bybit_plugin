"""Trusted launcher authorization for one IOC Demo or Testnet limit order."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, fields
from decimal import Decimal
from time import time_ns
from typing import Literal, Protocol

from pydantic import TypeAdapter
from quant_data.commands import Environment, LedgerConflict, OrderCommand, OrderType, Side
from quant_data.ledger import CommandLedger
from quant_data.native_entry_control import EntryControlState
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitReconciliationReader
from quant_execution.bybit_native_market import NativeStressMarket, wait_for_stress_market
from quant_execution.bybit_native_node import NativeNodeHealth
from quant_execution.bybit_preflight import PreflightStatus
from quant_risk.models import RiskPolicy
from quant_risk.validation import policy_valid

from .admission import NativeAdmission
from .bybit_entry_gate import BybitEntryGate, EntryWindow
from .bybit_operator_frame import OperatorReceipt, decimal_string, parse_operator_frame, require_object
from .bybit_private_stream import BybitPrivateStream
from .bybit_risk_estimates import BybitRiskEstimates, NativeMarketSource
from .bybit_session import BybitEntrySession
from .native_handoff import NativeHandoff, NativeOrderSink

_MS = 1_000_000
_ENTRY_REVOKED = OperatorReceipt("refused", ("operator_entry_frozen_or_changed",))


class OrderRuntime(NativeOrderSink, NativeMarketSource, Protocol):
    def health(self) -> NativeNodeHealth: ...


@dataclass(frozen=True)
class OperatorOrder:
    command: OrderCommand
    expires_at_ns: int
    policy: RiskPolicy
    entry_revision: int = 0
    demo_fee_ceiling: Decimal | None = None

    @classmethod
    def parse(
        cls,
        frame: bytes,
        *,
        session_id: str,
        account_ref: str,
        profile_ref: str,
        symbols: tuple[str, ...],
        environment: Literal["demo", "testnet"] = "testnet",
    ) -> "OperatorOrder":
        fields = {"request_id", "symbol", "side", "quantity", "limit_price", "risk_policy"}
        if environment == "demo":
            fields.add("taker_fee_ceiling")
        data, expires = parse_operator_frame(
            frame,
            fields,
            session_id=session_id,
            account_ref=account_ref,
            profile_ref=profile_ref,
            optional=frozenset({"entry_revision"}),
            environment=environment,
        )
        symbol, request_id, side = data["symbol"], data["request_id"], data["side"]
        if not isinstance(symbol, str) or symbol not in symbols or not isinstance(request_id, str):
            raise ValueError("operator_order_fields_invalid")
        if not isinstance(side, str):
            raise TypeError("operator_order_fields_invalid")
        command = OrderCommand(
            Environment(environment),
            account_ref,
            request_id,
            symbol,
            Side(side),
            OrderType.LIMIT,
            decimal_string(data["quantity"]),
            decimal_string(data["limit_price"]),
            immediate_or_cancel=True,
        )
        entry_revision = data.get("entry_revision", 0)
        if type(entry_revision) is not int or not 0 <= entry_revision <= 2**53 - 1:
            raise ValueError("operator_order_entry_revision_invalid")
        policy = parse_entry_risk_policy(data["risk_policy"], account_ref, environment=environment)
        fee = decimal_string(data["taker_fee_ceiling"]) if environment == "demo" else None
        if fee is not None and not 0 < fee <= policy.fee_buffer_fraction:
            raise ValueError("demo_fee_outside_risk_buffer")
        return cls(command, expires, policy, entry_revision, fee)


class OperatorOrderExecution:
    """Compose the trusted order, live evidence and one-shot native dispatch."""

    status_field = "operator_order"

    def __init__(
        self,
        order: OperatorOrder,
        session: BybitEntrySession,
        ledger: CommandLedger,
        entry_gate: BybitEntryGate,
        authorized: EntryControlState,
        validate_target: Callable[[ReconciliationRecord, NativeStressMarket, int], None] | None = None,
    ) -> None:
        self._order = order
        self._session = session
        self._ledger = ledger
        self._entry_gate = entry_gate
        self._authorized = authorized
        self._validate_target = validate_target

    async def attempt(
        self,
        snapshot: ReconciliationRecord | None,
        stream: BybitPrivateStream,
        native: OrderRuntime,
        provider: BybitReconciliationReader,
        symbols: tuple[str, ...],
        *,
        stopping: Callable[[], bool],
    ) -> OperatorReceipt | None:
        order = self._order
        try:
            prior = self._ledger.find(order.command)
        except LedgerConflict:
            return OperatorReceipt("refused", ("operator_order_request_conflict",))
        if prior is not None:
            return OperatorReceipt("existing", command_id=prior.id)
        if (
            self._authorized.frozen
            or self._authorized.revision != order.entry_revision
            or self._entry_gate.control.state() != self._authorized
        ):
            return _ENTRY_REVOKED
        if time_ns() >= order.expires_at_ns or stopping():
            return OperatorReceipt("refused", ("operator_order_authority_expired_or_stopping",))
        if not _can_prepare(snapshot, stream, native):
            return None
        generation = stream.health().generation
        symbol = order.command.symbol
        refusal_reason = "operator_order_risk_reference_unavailable"
        try:
            risk = await BybitRiskEstimates.acquire(self._session, provider, symbols, native)
            if self._entry_gate.control.state() != self._authorized:
                return _ENTRY_REVOKED
            refusal_reason = "operator_order_preflight_unavailable"
            evidence = await asyncio.to_thread(self._session.preflight, provider, symbol, lambda: time_ns() // _MS)
            if self._entry_gate.control.state() != self._authorized:
                return _ENTRY_REVOKED
            instrument = evidence.instrument
            if (
                evidence.status is not PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
                or evidence.funds_observed_positive is not True
                or instrument is None
            ):
                return OperatorReceipt("refused", evidence.reason_codes or ("operator_order_preflight_denied",))
            refusal_reason = "operator_order_reconciliation_unavailable"
            current = await stream.reconcile()
            refusal_reason = "operator_order_market_unavailable"
            market = await wait_for_stress_market(
                lambda now: native.stress_market(symbol, now),
                expires_at_ns=order.expires_at_ns,
                stopping=lambda: stopping() or self._entry_gate.control.state() != self._authorized,
            )
            if market is None:
                return None
            if (
                generation != current.generation
                or not _can_prepare(current, stream, native)
                or stopping()
                or time_ns() >= order.expires_at_ns
            ):
                return OperatorReceipt("refused", ("operator_order_evidence_changed",))
            now_ns = time_ns()
            if now_ns // _MS - instrument.observed_at_ms > 30_000:
                return OperatorReceipt("refused", ("operator_order_instrument_evidence_stale",))
            quote = market.quote
            if (quote.price_tick, quote.quantity_step, quote.min_quantity, quote.min_notional) != (
                instrument.tick_size,
                instrument.quantity_step,
                instrument.minimum_quantity,
                instrument.minimum_notional_usdt,
            ):
                return OperatorReceipt("refused", ("operator_order_instrument_rules_changed",))
            refusal_reason = "operator_order_evidence_unavailable"
            with self._entry_gate.opening_window(self._authorized) as window:
                if self._validate_target is not None:
                    self._validate_target(current, market, now_ns)
                return self._dispatch(current, risk, native, window)
        except (ValueError, RuntimeError):
            record = self._ledger.find(order.command)
            if record is None and self._entry_gate.control.state() != self._authorized:
                return _ENTRY_REVOKED
            if record is None:
                return OperatorReceipt("refused", (refusal_reason,))
            return OperatorReceipt("reconciliation_pending", ("operator_order_dispatch_unconfirmed",), record.id)

    def _dispatch(
        self, current: ReconciliationRecord, risk: BybitRiskEstimates, native: OrderRuntime, window: EntryWindow
    ) -> OperatorReceipt:
        order = self._order
        now = time_ns()
        if now >= order.expires_at_ns:
            return OperatorReceipt("refused", ("operator_order_authority_expired_or_stopping",))
        try:
            self._session.activate(current.revision, now)
            receipt = NativeAdmission(self._session, self._ledger).admit(
                order.command, risk, order.policy, now_ns=time_ns(), dispatch_before_ns=order.expires_at_ns
            )
            if receipt.claim is None:
                return OperatorReceipt("risk_rejected", receipt.reasons, receipt.command.id)
            record = NativeHandoff(self._session, self._ledger, native).submit(receipt.claim, window)
            return OperatorReceipt("handed_off", command_id=record.id)
        finally:
            if not self._session.status().protected:
                self._session.protect("operator_order_window_closed")


def _can_prepare(snapshot: ReconciliationRecord | None, stream: BybitPrivateStream, native: OrderRuntime) -> bool:
    private, node = stream.health(), native.health()
    return (
        snapshot is not None
        and snapshot.complete
        and isinstance(snapshot.wallet, dict)
        and "performance_checkpoint" in snapshot.wallet
        and private.healthy
        and private.queued_events == 0
        and private.generation == snapshot.generation
        and node.state == "connected"
        and node.market_queue == 0
        and node.execution_event_queue == 0
    )


def parse_entry_risk_policy(
    value: object, account_ref: str, *, environment: Literal["demo", "testnet", "mainnet"] = "testnet"
) -> RiskPolicy:
    data = require_object(value)
    policy_fields = {
        field.name: field.type for field in fields(RiskPolicy) if field.name not in {"account_id", "environment"}
    }
    if set(data) != policy_fields.keys():
        raise ValueError("operator_order_risk_policy_fields")
    if any(type(data[name]) is not int for name, kind in policy_fields.items() if kind is int):
        raise TypeError("operator_order_risk_policy_integer_required")
    policy = TypeAdapter(RiskPolicy).validate_python(
        {
            "account_id": account_ref,
            "environment": environment,
            **{
                name: decimal_string(data[name]) if kind is Decimal else data[name]
                for name, kind in policy_fields.items()
            },
        },
    )
    if not policy_valid(policy):
        raise ValueError("operator_order_risk_policy_invalid")
    return policy
