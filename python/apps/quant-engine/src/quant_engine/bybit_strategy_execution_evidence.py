"""Attribute finalized signed fills to the strategy that directed each order."""

from collections.abc import Iterator
from decimal import Context, Decimal, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_data.commands import CommandState, Side, decimal_text
from quant_data.native_execution_evidence import SignedOrderExecution
from quant_data.native_strategy_store import NativeStrategyStore, RecordedStrategyExecutions

from .bybit_strategy_history import parse_retained_plan
from .bybit_strategy_plan import TestnetStrategyPlan
from .research_evaluation import Digest, TestnetSymbol
from .research_strategy_models import StrategyRef
from .strategy_regime import Regime

_Ref = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
_Clock = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Amount = Annotated[str, Field(pattern=r"^[0-9]{1,31}(\.[0-9]{1,24})?$")]
_SignedAmount = Annotated[str, Field(pattern=r"^-?[0-9]{1,64}(\.[0-9]{1,24})?$")]
_Evaluation = Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
_MS = 1_000_000


class StrategyExecutionEvidenceLeg(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    leg: Literal["initial", "reverse_entry"]
    action: Literal["increase", "reduce"]
    command_id: _Ref
    command_state: CommandState
    symbol: TestnetSymbol
    side: Side
    strategy: StrategyRef
    evaluation_ref: _Evaluation
    decision_at_ms: _Clock
    regime: Regime
    signal_funding_rate: Annotated[float, Field(ge=-0.1, le=0.1, allow_inf_nan=False)]
    reference_mid_usdt: _Amount | None
    filled_quantity: _Amount
    fill_count: Annotated[int, Field(ge=1, le=10_000)]
    average_fill_price: _Amount
    fee_usdt: _SignedAmount | None
    slippage_bps: _SignedAmount | None
    reconciliation_revision: _Clock
    reconciled_at_ms: _Clock
    reconciliation_sha256: Digest


class TestnetStrategyExecutionEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"] = "testnet"
    source: Literal["signed_reconciliation"] = "signed_reconciliation"
    session_id: _Ref
    request_id: _Ref
    legs: Annotated[list[StrategyExecutionEvidenceLeg], Field(max_length=2)]


def strategy_execution_evidence(
    store: NativeStrategyStore, session_id: str, request_id: str
) -> TestnetStrategyExecutionEvidence | None:
    recorded = store.executed_plan(request_id)
    if recorded is None:
        return None
    return TestnetStrategyExecutionEvidence(
        session_id=session_id, request_id=request_id, legs=[leg for _, leg in _attributed_legs(recorded, session_id)]
    )


def verified_strategy_opening(
    store: NativeStrategyStore, session_id: str, client_order_id: str
) -> tuple[str, SignedOrderExecution, StrategyExecutionEvidenceLeg] | None:
    recorded = store.executed_plan_for_order(client_order_id)
    if recorded is None or recorded.plan is None:
        return None
    for execution, leg in _attributed_legs(recorded, session_id):
        if execution.command.native_client_order_id == client_order_id and leg.action == "increase":
            return recorded.plan.request.request_id, execution, leg
    return None


def _attributed_legs(
    recorded: RecordedStrategyExecutions, session_id: str
) -> Iterator[tuple[SignedOrderExecution, StrategyExecutionEvidenceLeg]]:
    plan = recorded.plan
    if plan is not None and (recorded.initial is not None or recorded.reversal is not None):
        initial = parse_retained_plan(plan.initial_json, plan.request, session_id)
        if recorded.initial is not None:
            yield recorded.initial, _leg("initial", initial, recorded.initial)
        if recorded.reversal is not None and plan.reverse_json is not None:
            reverse = parse_retained_plan(plan.reverse_json, plan.request, session_id, reversing=True)
            if reverse.as_of_ms < initial.as_of_ms:
                raise ValueError("strategy_execution_reversal_out_of_order")
            yield recorded.reversal, _leg("reverse_entry", reverse, recorded.reversal)


def _leg(
    label: Literal["initial", "reverse_entry"], plan: TestnetStrategyPlan, execution: SignedOrderExecution
) -> StrategyExecutionEvidenceLeg:
    order = execution.command.command
    choice = next((item for item in plan.choices if item.symbol == order.symbol), None)
    changes = [change for change in plan.changes if change.symbol == order.symbol]
    if (
        choice is None
        or choice.strategy_id is None
        or choice.strategy_version is None
        or choice.evaluation_ref is None
        or len(changes) != 1
        or execution.revision <= plan.reconciliation_revision
        or execution.observed_at_ns // _MS < plan.as_of_ms
    ):
        raise ValueError("strategy_execution_plan_scope_mismatch")
    (change,) = changes
    step = change.steps[0]
    if (
        change.strategy_id != choice.strategy_id
        or change.evidence_ref != choice.evaluation_ref
        or step.phase == "hold"
        or (step.phase == "reduce") != order.reduce_only
        or (step.delta_exposure > 0) != (order.side is Side.BUY)
        or (label == "reverse_entry" and step.phase != "increase")
    ):
        raise ValueError("strategy_execution_order_unattributed")

    quote = None if choice.regime_evidence is None else choice.regime_evidence.quote_mid_usdt
    with localcontext(Context(prec=100)):
        qty = execution.command.cumulative_filled
        average = sum((fill.quantity * fill.price for fill in execution.fills), Decimal(0)) / qty
        fees = [fill.fee_usdt for fill in execution.fills if fill.fee_usdt is not None]
        fee = sum(fees, Decimal(0)) if len(fees) == len(execution.fills) else None
        midpoint = None if quote is None else Decimal(quote)
        slippage = None
        if midpoint is not None and midpoint > 0:
            direction = 1 if order.side is Side.BUY else -1
            slippage = _text(10_000 * direction * (average - midpoint) / midpoint, 8)
    return StrategyExecutionEvidenceLeg(
        leg=label,
        action=step.phase,
        command_id=execution.command.id,
        command_state=execution.command.state,
        symbol=order.symbol,
        side=order.side,
        strategy=StrategyRef(strategy_id=choice.strategy_id, version=choice.strategy_version),
        evaluation_ref=choice.evaluation_ref,
        decision_at_ms=plan.as_of_ms,
        regime=choice.regime,
        signal_funding_rate=choice.funding_rate,
        reference_mid_usdt=quote if slippage is not None else None,
        filled_quantity=decimal_text(qty),
        fill_count=len(execution.fills),
        average_fill_price=_text(average, 18),
        fee_usdt=None if fee is None else _text(fee, 18),
        slippage_bps=slippage,
        reconciliation_revision=execution.revision,
        reconciled_at_ms=execution.observed_at_ns // _MS,
        reconciliation_sha256=execution.evidence_digest,
    )


def _text(value: Decimal, places: int) -> str:
    rounded = format(value, f".{places}f").rstrip("0").rstrip(".")
    return "0" if rounded == "-0" else rounded
