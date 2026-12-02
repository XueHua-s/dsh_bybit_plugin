"""Project retained native strategy plans and the observed outcome of each order leg."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_data.native_strategy_store import StrategyRequest

from .bybit_strategy_adjustment import TestnetStrategyAdjustment
from .bybit_strategy_execution import TestnetStrategyReceipt, TestnetStrategyRequests
from .bybit_strategy_plan import TestnetStrategyPlan
from .research_evaluation import OpaqueRef, TestnetSymbol
from .research_strategy_models import StrategyRef

_Counter = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Exposure = Annotated[float, Field(ge=-1, le=1, allow_inf_nan=False)]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class AuthorizedStrategy(StrategyRef):
    symbol: TestnetSymbol


class RecordedTarget(_Contract):
    symbol: TestnetSymbol
    strategy: StrategyRef | None
    selection_reason: OpaqueRef
    current_exposure: _Exposure | None
    target_exposure: _Exposure | None
    adjustment: TestnetStrategyAdjustment | None = Field(default=None, exclude_if=lambda value: value is None)


class ObservedStrategyPlan(_Contract):
    as_of_ms: _Counter
    targets: Annotated[list[RecordedTarget], Field(min_length=1, max_length=4)]


class StrategyTransition(_Contract):
    generation: _Counter
    entry_revision: _Counter
    receipt: TestnetStrategyReceipt
    initial: ObservedStrategyPlan
    reversal: ObservedStrategyPlan | None


class TestnetStrategyHistory(_Contract):
    environment: Literal["testnet"] = "testnet"
    session_id: OpaqueRef
    generation: _Counter
    entry_revision: _Counter
    strategy_grant_active: bool
    authorized: Annotated[list[AuthorizedStrategy], Field(max_length=32)]
    transitions: Annotated[list[StrategyTransition], Field(max_length=12)]


def parse_retained_plan(
    text: str, row: StrategyRequest, session_id: str, *, reversing: bool = False
) -> TestnetStrategyPlan:
    plan = TestnetStrategyPlan.model_validate_json(text)
    symbols = {choice.symbol for choice in plan.choices}
    requested = set(row.symbols)
    if (
        plan.session_id != session_id
        or (plan.generation, plan.entry_revision) != (row.generation, row.entry_revision)
        or len(symbols) != len(plan.choices)
        or (symbols != requested if not reversing else (len(symbols) != 1 or not symbols <= requested))
    ):
        raise ValueError("strategy_history_scope_mismatch")
    return plan


def _project(text: str, row: StrategyRequest, session_id: str, *, reversing: bool = False) -> ObservedStrategyPlan:
    plan = parse_retained_plan(text, row, session_id, reversing=reversing)
    changes = {change.symbol: change for change in plan.changes}
    targets = []
    for choice in plan.choices:
        strategy = None
        if choice.strategy_id is not None and choice.strategy_version is not None:
            strategy = StrategyRef(strategy_id=choice.strategy_id, version=choice.strategy_version)
        elif choice.strategy_id is not None or choice.strategy_version is not None:
            raise ValueError("strategy_history_version_incomplete")
        change = changes.get(choice.symbol)
        targets.append(
            RecordedTarget(
                symbol=choice.symbol,
                strategy=strategy,
                selection_reason=choice.reason,
                current_exposure=None if change is None else change.current_exposure,
                target_exposure=None if change is None else change.target_exposure,
                adjustment=choice.adjustment,
            )
        )
    return ObservedStrategyPlan(as_of_ms=plan.as_of_ms, targets=targets)


def observe_strategy_history(
    requests: TestnetStrategyRequests | None,
    session_id: str,
    generation: int,
    entry_revision: int,
    grant_active: bool,
    authorized: tuple[tuple[str, str, str], ...],
) -> TestnetStrategyHistory:
    transitions = []
    if requests is not None:
        for record in requests.store.recent_plans():
            row = record.request
            if row.generation > generation or row.entry_revision > entry_revision:
                raise ValueError("strategy_history_scope_mismatch")
            initial = _project(record.initial_json, row, session_id)
            reversal = (
                None if record.reverse_json is None else _project(record.reverse_json, row, session_id, reversing=True)
            )
            if reversal is not None and reversal.as_of_ms < initial.as_of_ms:
                raise ValueError("strategy_history_reversal_out_of_order")
            transitions.append(
                StrategyTransition(
                    generation=row.generation,
                    entry_revision=row.entry_revision,
                    receipt=requests.receipt(row),
                    initial=initial,
                    reversal=reversal,
                )
            )
    return TestnetStrategyHistory(
        session_id=session_id,
        generation=generation,
        entry_revision=entry_revision,
        strategy_grant_active=grant_active,
        authorized=[
            AuthorizedStrategy(symbol=symbol, strategy_id=key, version=version) for symbol, key, version in authorized
        ],
        transitions=transitions,
    )
