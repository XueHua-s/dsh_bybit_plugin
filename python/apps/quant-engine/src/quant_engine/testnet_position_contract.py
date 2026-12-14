"""Read-only Testnet position contracts shared by the owner and research."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from quant_data.position_outcome_source import MAX_POSITION_QUERY_MS

from .research_evaluation import TestnetSymbol
from .research_strategy_models import StrategyRef
from .strategy_regime import Regime

POSITION_QUERY_WINDOW_MS = 86_400_000
POSITION_OPENING_LOOKBACK_MS = 86_400_000
POSITION_RESULT_LIMIT = 256
PositionQueryTime = Annotated[int, Field(gt=0, le=MAX_POSITION_QUERY_MS)]
_Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Reference = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
_Amount = Annotated[str, Field(pattern=r"^-?[0-9]{1,64}(\.[0-9]{1,18})?$")]
_PositiveAmount = Annotated[str, Field(pattern=r"^[0-9]{1,64}(\.[0-9]{1,18})?$")]


class TestnetClosedPosition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    strategy: StrategyRef
    evaluation_ref: Annotated[str, Field(pattern=r"^sha256:[0-9a-f]{64}$")]
    opening_request_id: _Reference
    side: Literal["long", "short"]
    opened_at_ms: PositionQueryTime
    closed_at_ms: PositionQueryTime
    first_revision: _Count
    confirmed_revision: _Count
    gross_pnl_usdt: _Amount
    funding_usdt: _Amount
    fees_usdt: _Amount
    net_pnl_usdt: _Amount
    sampled_drawdown_usdt: _PositiveAmount | None
    mark_samples: _Count
    opening_regime: Regime | None = None
    entry_notional_usdt: _PositiveAmount | None = None
    entry_slippage_bps: _Amount | None = None


class TestnetStrategyPerformance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    environment: Literal["testnet"] = "testnet"
    source: Literal["signed_position_ledger"] = "signed_position_ledger"
    session_id: _Reference
    symbol: TestnetSymbol
    start_ms: PositionQueryTime
    end_ms: PositionQueryTime
    opened_since_ms: PositionQueryTime | None = None
    covered_ms: _Count
    gap_count: _Count
    read_limit_reached: bool
    open_position_seen: bool
    unattributed_closures: _Count
    ambiguous_movements: _Count
    closed_positions_omitted: _Count
    closed_positions: Annotated[list[TestnetClosedPosition], Field(max_length=POSITION_RESULT_LIMIT)]
