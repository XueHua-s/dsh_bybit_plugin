"""Durable intake and bounded owner-loop processing for Testnet strategy requests."""

from collections.abc import Callable
from decimal import Decimal
from functools import partial
from time import time_ns
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from quant_data.commands import CommandState, EmergencyState, LedgerConflict, decimal_text
from quant_data.ledger import CommandLedger
from quant_data.native_entry_control import EntryControlState
from quant_data.native_strategy_store import (
    NativeStrategyStore,
    StrategyQueueUnavailable,
    StrategyRequest,
    StrategyReversal,
)
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitReadOnlyProvider
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_native_market import NativeStressMarket

from .bybit_entry_gate import BybitEntryGate
from .bybit_operator_exit import ExitRuntime, OperatorExit, OperatorExitExecution
from .bybit_operator_frame import OperatorReceipt
from .bybit_operator_order import OperatorOrder, OperatorOrderExecution
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitSession
from .bybit_strategy_grant import PositionActions, StrategyGrant
from .bybit_strategy_order import StrategyIncrease, StrategyReduction
from .bybit_strategy_plan import MAX_PLAN_SYMBOLS, TestnetStrategyPlan, TestnetStrategyPlanner, TestnetTargetChange
from .bybit_strategy_policy import TestnetStrategyPolicy
from .native_risk_context import native_last_trade_at_ms, portfolio_basis
from .research_evaluation import TestnetSymbol

_MS = 1_000_000
_PLAN_LIFETIME_MS = 20_000
Opaque = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
type Snapshot = Callable[[], tuple[int, ReconciliationRecord]]


class StrategyRuntime(ExitRuntime, Protocol):
    def require_flat(self, symbol: str) -> None: ...


class TestnetStrategyRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    request_id: Opaque
    symbols: Annotated[list[TestnetSymbol], Field(min_length=1, max_length=MAX_PLAN_SYMBOLS)]
    entry_revision: Annotated[int, Field(ge=0, le=2**53 - 1)]


class TestnetStrategyLeg(BaseModel):
    model_config = ConfigDict(extra="forbid")

    native_request_id: Opaque
    command_id: Opaque | None
    command_state: CommandState | None
    cumulative_filled: Annotated[str, Field(pattern=r"^[0-9]{1,31}(\.[0-9]{1,18})?$")] | None


class TestnetStrategyReceipt(TestnetStrategyLeg):
    model_config = ConfigDict(extra="forbid")

    environment: Literal["testnet"] = "testnet"
    session_id: Opaque
    request_id: Opaque
    outcome: Literal[
        "queued",
        "evaluating",
        "awaiting_close",
        "evaluating_reverse",
        "refused",
        "risk_rejected",
        "handed_off",
        "reconciliation_pending",
        "interrupted",
        "existing",
    ]
    reason: Opaque | None
    reverse_entry: TestnetStrategyLeg | None = None


class TestnetStrategyRequests:
    """Receipts survive the launcher grant and are joined by the original native key."""

    def __init__(self, session: BybitSession, ledger: CommandLedger, store: NativeStrategyStore) -> None:
        self._session = session
        self._ledger = ledger
        self.store = store

    def read(self, request_id: str) -> TestnetStrategyReceipt | None:
        row = self.store.get(request_id)
        return None if row is None else self.receipt(row)

    def receipt(self, row: StrategyRequest) -> TestnetStrategyReceipt:
        reversal = self.store.reversal(row.request_id)
        order = self._order_receipt(row.native_request_id)
        entry = None if reversal is None else self._order_receipt(reversal.entry_request_id)
        state, reason = row.outcome, row.reason
        if state in {"queued", "evaluating", "awaiting_close", "evaluating_reverse"}:
            if (state in {"queued", "evaluating"} and order.command_id is not None) or (
                entry is not None and entry.command_id is not None
            ):
                state, reason = "reconciliation_pending", "native_receipt_recovered"
            elif row.generation != self._session.snapshot().generation:
                state, reason = "interrupted", "owner_generation_changed"
        return TestnetStrategyReceipt.model_validate(
            {
                "session_id": self._session.session_id,
                "request_id": row.request_id,
                "outcome": state,
                "reason": reason,
                **order.model_dump(),
                "reverse_entry": entry,
            }
        )

    def _order_receipt(self, request_id: str) -> TestnetStrategyLeg:
        record = self._ledger.native_request(self._session.session_id, self._session.account_ref, request_id)
        return TestnetStrategyLeg(
            native_request_id=request_id,
            command_id=None if record is None else record.id,
            command_state=None if record is None else record.state,
            cumulative_filled=None if record is None else decimal_text(record.cumulative_filled),
        )


class TestnetStrategyExecution:
    """HTTP intake persists requests. Only the owner loop can prepare and hand off an order."""

    def __init__(
        self,
        grant: StrategyGrant,
        policy: TestnetStrategyPolicy,
        planner: TestnetStrategyPlanner,
        session: BybitSession,
        ledger: CommandLedger,
        requests: TestnetStrategyRequests,
        entry_gate: BybitEntryGate,
        native: StrategyRuntime,
        provider: BybitReadOnlyProvider,
        stream: BybitPrivateStream,
        native_symbols: tuple[str, ...],
    ) -> None:
        self._grant = grant
        self._grant_digest = grant.digest()
        self._policy = policy
        self._planner = planner
        self._session = session
        self._ledger = ledger
        self._requests = requests
        self._gate = entry_gate
        self._native = native
        self._provider = provider
        self._stream = stream
        self._native_symbols = native_symbols

    def open_for(self, entry_revision: int) -> bool:
        return self._grant.entry_revision == entry_revision and time_ns() < self._grant.expires_at_ns

    @property
    def position_actions(self) -> PositionActions:
        return self._grant.position_actions

    def authorized_versions(self) -> tuple[tuple[str, str, str], ...]:
        return self._policy.authorized_versions(self._grant.symbols)

    def enqueue(self, request: TestnetStrategyRequestInput, capture: Snapshot) -> TestnetStrategyReceipt:
        symbols = tuple(sorted(request.symbols))
        if len(set(symbols)) != len(symbols):
            raise StrategyQueueUnavailable("strategy_symbols_invalid")
        existing = self._requests.store.get(request.request_id)
        if existing is not None:
            if (existing.symbols, existing.entry_revision) != (symbols, request.entry_revision):
                raise LedgerConflict("strategy_request_conflict")
            return self._requests.receipt(existing)
        if not set(symbols) <= set(self._grant.symbols) or not self.open_for(request.entry_revision):
            raise StrategyQueueUnavailable("strategy_grant_unavailable")
        state = self._gate.control.state()
        with self._gate.opening_window(state) as window:
            revision, snapshot = capture()
            if revision != request.entry_revision or not self.open_for(revision):
                raise StrategyQueueUnavailable("strategy_grant_unavailable")
            window.require()
            self._session.require_owner()
            row = self._requests.store.enqueue(
                request.request_id,
                symbols,
                grant_id=self._grant.grant_id,
                grant_digest=self._grant_digest,
                generation=snapshot.generation,
                entry_revision=revision,
                expires_at_ns=self._grant.expires_at_ns,
                max_attempts=self._grant.max_attempts,
            )
        return self._requests.receipt(row)

    async def advance(self, capture: Snapshot, stopping: Callable[[], bool]) -> None:
        generation = self._session.snapshot().generation
        awaiting = self._requests.store.awaiting_reversal(generation)
        if awaiting is not None:
            await self._advance_reversal(*awaiting, capture, stopping)
            return
        row = self._requests.store.claim(generation)
        if row is None:
            return
        try:
            receipt = await self._execute(row, capture, stopping)
        except (ValueError, RuntimeError):
            record = self._ledger.native_request(
                self._session.session_id, self._session.account_ref, row.native_request_id
            )
            receipt = (
                OperatorReceipt("refused", ("strategy_evidence_unavailable",))
                if record is None
                else OperatorReceipt("reconciliation_pending", ("strategy_dispatch_unconfirmed",), record.id)
            )
        self._requests.store.finish(row.request_id, receipt.outcome, next(iter(receipt.reasons), None))

    async def _execute(self, row: StrategyRequest, capture: Snapshot, stopping: Callable[[], bool]) -> OperatorReceipt:
        if row.grant_digest != self._grant_digest or not self.open_for(row.entry_revision) or stopping():
            return OperatorReceipt("refused", ("strategy_grant_unavailable",))
        plan = await self._planner.plan(row.symbols, capture)
        revision, snapshot = capture()
        if (plan.generation, plan.entry_revision, plan.reconciliation_revision) != (
            row.generation,
            row.entry_revision,
            snapshot.revision,
        ) or revision != row.entry_revision:
            return OperatorReceipt("refused", ("strategy_plan_superseded",))
        try:
            self._requests.store.record_plan(row.request_id, plan.model_dump_json())
        except StrategyQueueUnavailable:
            return OperatorReceipt("refused", ("strategy_plan_superseded",))
        expires = _plan_expiry(row, plan)
        entry = self._gate.control.state()
        if entry.frozen or entry.revision != row.entry_revision or time_ns() >= expires or stopping():
            return OperatorReceipt("refused", ("strategy_plan_superseded",))
        baseline = {
            choice.symbol: choice.adjustment.baseline_target_exposure
            for choice in plan.choices
            if choice.adjustment is not None and choice.adjustment.reason == "applied"
        }
        changes = sorted(
            plan.changes,
            key=lambda item: (
                -abs(baseline[item.symbol] - item.current_exposure)
                if item.symbol in baseline
                else -abs(item.steps[0].delta_exposure),
                item.symbol,
            ),
        )
        if self.position_actions != "increase_only":
            for change in changes:
                if change.steps[0].phase != "reduce" or (len(change.steps) == 2 and self.position_actions != "reverse"):
                    continue
                receipt = await self._reduce(row, change, snapshot, entry, expires, stopping)
                if receipt is not None:
                    return receipt
        for change in changes:
            if change.steps[0].phase == "increase":
                receipt = await self._enter(row.native_request_id, change, snapshot, entry, expires, stopping)
                if receipt is not None:
                    return receipt
        return OperatorReceipt("refused", ("strategy_no_eligible_transition",))

    async def _reduce(
        self,
        row: StrategyRequest,
        change: TestnetTargetChange,
        snapshot: ReconciliationRecord,
        entry: EntryControlState,
        expires: int,
        stopping: Callable[[], bool],
    ) -> OperatorReceipt | None:
        target = StrategyReduction(change, self._session.account_ref, self._grant.risk_policy)
        now = time_ns()
        command = target.command(row.native_request_id, snapshot, self._native.stress_market(change.symbol, now), now)
        if command is None:
            return None
        reversing = len(change.steps) == 2
        if reversing:
            self._requests.store.stage_reversal(row.request_id, change.symbol, Decimal(str(change.target_exposure)))
        execution = OperatorExitExecution(
            OperatorExit(command, expires, target.limits()),
            self._session,
            self._ledger,
            entry_guard=(self._gate, entry),
            validate_target=partial(target.require_current, command),
        )
        result = await execution.attempt(
            snapshot,
            self._stream,
            self._native,
            self._provider,
            self._native_symbols,
            stopping=stopping,
        )
        if result is None:
            return OperatorReceipt("refused", ("strategy_exit_evidence_unavailable",))
        if reversing and result.outcome in {"handed_off", "reconciliation_pending"}:
            return OperatorReceipt("awaiting_close", command_id=result.command_id)
        return result

    async def _advance_reversal(
        self, row: StrategyRequest, reversal: StrategyReversal, capture: Snapshot, stopping: Callable[[], bool]
    ) -> None:
        store = self._requests.store
        entry = self._gate.control.state()
        if (
            row.grant_digest != self._grant_digest
            or self.position_actions != "reverse"
            or entry.frozen
            or entry.revision != row.entry_revision
            or not self.open_for(row.entry_revision)
            or stopping()
        ):
            store.finish(row.request_id, "refused", "strategy_reversal_grant_unavailable", expected="awaiting_close")
            return
        close = self._ledger.native_request(self._session.session_id, self._session.account_ref, row.native_request_id)
        if close is None or close.state in {CommandState.CANCELLED, CommandState.REJECTED, CommandState.RISK_REJECTED}:
            store.finish(row.request_id, "refused", "strategy_reversal_close_incomplete", expected="awaiting_close")
            return
        if close.state is not CommandState.FILLED:
            return
        if (
            close.command.exit_mode is not EmergencyState.CLOSE_POSITIONS
            or close.command.symbol != reversal.symbol
            or close.cumulative_filled != close.command.quantity
        ):
            store.finish(row.request_id, "refused", "strategy_reversal_close_unverified", expected="awaiting_close")
            return
        try:
            _, settled = capture()
            now = time_ns()
            self._require_flat(reversal.symbol, settled, now)
            book = self._ledger.native_risk_book(
                settled.session_id,
                self._session.account_ref,
                settled.generation,
                settled.revision,
                now,
                position_exit=True,
            )
            if now // _MS - native_last_trade_at_ms(book) < self._grant.risk_policy.cooldown_ms:
                return
            plan = await self._planner.plan((reversal.symbol,), capture)
            revision, snapshot = capture()
            self._require_flat(reversal.symbol, snapshot, time_ns())
        except (ValueError, RuntimeError):
            return  # Wait for fresh, flat evidence until the entry grant expires.
        if (plan.generation, plan.entry_revision, plan.reconciliation_revision) != (
            row.generation,
            row.entry_revision,
            snapshot.revision,
        ) or (snapshot.generation, revision) != (row.generation, row.entry_revision):
            return
        change = _confirmed_reversal_target(plan, reversal)
        if change is None:
            store.finish(row.request_id, "refused", "strategy_reversal_signal_changed", expected="awaiting_close")
            return
        try:
            store.record_reverse_plan(row.request_id, plan.model_dump_json())
        except StrategyQueueUnavailable:
            return  # Recheck the entry grant or owner generation on the next turn.
        try:
            receipt = await self._enter(
                reversal.entry_request_id,
                change,
                snapshot,
                entry,
                _plan_expiry(row, plan),
                stopping,
                flat=True,
            )
        except (ValueError, RuntimeError):
            record = self._ledger.native_request(
                self._session.session_id, self._session.account_ref, reversal.entry_request_id
            )
            receipt = (
                OperatorReceipt("reconciliation_pending", ("strategy_dispatch_unconfirmed",), record.id)
                if record
                else None
            )
        result = receipt or OperatorReceipt("refused", ("strategy_reversal_entry_unavailable",))
        store.finish(row.request_id, result.outcome, next(iter(result.reasons), None), expected="evaluating_reverse")

    def _require_flat(self, symbol: str, snapshot: ReconciliationRecord, now_ns: int) -> None:
        _, positions = portfolio_basis(snapshot, now_ns // _MS)
        if any(position.symbol == symbol for position in positions):
            raise ValueError("strategy_reversal_position_not_flat")
        self._native.require_flat(symbol)

    async def _enter(
        self,
        request_id: str,
        change: TestnetTargetChange,
        snapshot: ReconciliationRecord,
        entry: EntryControlState,
        expires: int,
        stopping: Callable[[], bool],
        *,
        flat: bool = False,
    ) -> OperatorReceipt | None:
        now = time_ns()
        if now >= expires or stopping():
            return None
        policy = self._grant.risk_policy
        gross_cap = Decimal(str(self._policy.limits(now // _MS).max_gross_exposure))
        target = StrategyIncrease(change, self._session.account_ref, gross_cap, policy)
        command = target.command(request_id, snapshot, self._native.stress_market(change.symbol, now), now)
        if command is None:
            return None

        def validate(fresh: ReconciliationRecord, market: NativeStressMarket, observed: int) -> None:
            if flat:
                self._native.require_flat(change.symbol)
            target.require_current(command, fresh, market, observed, must_be_flat=flat)

        order = OperatorOrder(command, expires, policy, entry.revision)
        execution = OperatorOrderExecution(order, self._session, self._ledger, self._gate, entry, validate)
        return await execution.attempt(
            snapshot,
            self._stream,
            self._native,
            self._provider,
            self._native_symbols,
            stopping=stopping,
        ) or OperatorReceipt("refused", ("strategy_evidence_unavailable",))


def _plan_expiry(row: StrategyRequest, plan: TestnetStrategyPlan) -> int:
    next_hour = (plan.as_of_ms // HOUR_MS + 1) * HOUR_MS
    feedback_until = [
        choice.adjustment.valid_until_ms * _MS
        for choice in plan.choices
        if choice.adjustment is not None and choice.adjustment.valid_until_ms is not None
    ]
    return min(row.expires_at_ns, (plan.as_of_ms + _PLAN_LIFETIME_MS) * _MS, next_hour * _MS, *feedback_until)


def _confirmed_reversal_target(plan: TestnetStrategyPlan, reversal: StrategyReversal) -> TestnetTargetChange | None:
    for change in plan.changes:
        if (
            change.symbol == reversal.symbol
            and change.current_exposure == 0
            and change.steps[0].phase == "increase"
            and Decimal(str(change.target_exposure)) * reversal.target_exposure > 0
        ):
            cap = float(reversal.target_exposure)
            exposure = min(change.target_exposure, cap) if cap > 0 else max(change.target_exposure, cap)
            return change.model_copy(
                update={
                    "target_exposure": exposure,
                    "steps": (
                        change.steps[0].model_copy(update={"target_exposure": exposure, "delta_exposure": exposure}),
                    ),
                }
            )
    return None
