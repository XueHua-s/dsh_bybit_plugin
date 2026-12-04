"""Closed wire contracts for installed strategies and offline replay evidence."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_strategies.metadata import ConfigKind, LifecycleStatus, Market, ValidationStatus
from quant_strategies.passive import PassiveStrategyId

from .research_evaluation import Digest, OpaqueRef, TestnetSymbol

_StrategyId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")]
_Version = Annotated[
    str, Field(pattern=r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?$", max_length=64)
]
_Count = Annotated[int, Field(ge=0, le=2**53 - 1)]
_Number = Annotated[float, Field(allow_inf_nan=False)]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class StrategyRef(_Contract):
    strategy_id: _StrategyId
    version: _Version


class StrategyEntry(StrategyRef):
    name: str
    supported_markets: tuple[Market, ...]
    supported_instruments: tuple[str, ...]
    timeframes: tuple[str, ...]
    validation_status: ValidationStatus
    current_status: LifecycleStatus


class StrategySetting(_Contract):
    name: str
    value: str | bool | _Number


class StrategyField(_Contract):
    name: str
    kind: ConfigKind
    required: bool
    minimum: _Number | None
    maximum: _Number | None
    choices: tuple[str, ...]
    min_length: _Count
    max_length: _Count


class StrategyMetric(_Contract):
    name: str
    value: bool | _Number | None


class StrategyDetail(StrategyEntry):
    source_repository: str
    source_commit: str | None
    license: str
    required_features: tuple[str, ...]
    warmup_period: _Count
    configuration_schema: tuple[StrategyField, ...]
    defaults: tuple[StrategySetting, ...]
    entry_conditions: tuple[str, ...]
    exit_conditions: tuple[str, ...]
    target_exposure: str
    risk_constraints: tuple[str, ...]
    backtest_metrics: tuple[StrategyMetric, ...]


class StrategyDataset(_Contract):
    dataset_version: OpaqueRef
    symbol: TestnetSymbol
    source: Literal["bybit_testnet_public", "bybit_demo_archive", "offline_fixture"]
    candles: _Count
    first_bar_ms: _Count
    last_close_ms: _Count
    archive_bytes_sha256: Digest
    data_sha256: Digest
    cost_model_sha256: Digest
    assumptions_sha256: Digest


class StrategyVenueDataset(_Contract):
    kind: Literal["market_events"]
    dataset_version: OpaqueRef
    symbol: TestnetSymbol
    source: Literal["bybit_testnet_public", "offline_fixture"]
    samples: Annotated[int, Field(ge=9, le=4096)]
    interval_ms: Annotated[int, Field(ge=1000, le=60_000)]
    first_capture_ms: _Count
    last_capture_ms: _Count
    archive_bytes_sha256: Digest
    assumptions_sha256: Digest
    capture_implementation_sha256: Digest
    strategy_ids: Annotated[tuple[_StrategyId, ...], Field(min_length=1, max_length=5)]


class StrategyPassiveDataset(_Contract):
    kind: Literal["passive_tape"]
    dataset_version: OpaqueRef
    symbol: TestnetSymbol
    source: Literal["bybit_testnet_public", "offline_fixture"]
    depth_records: Annotated[int, Field(ge=8, le=20_000)]
    trades: Annotated[int, Field(ge=0, le=50_000)]
    first_capture_ms: _Count
    last_capture_ms: _Count
    archive_bytes_sha256: Digest
    assumptions_sha256: Digest
    capture_implementation_sha256: Digest
    strategy_ids: Annotated[tuple[PassiveStrategyId, ...], Field(min_length=2, max_length=2)]


class StrategyPairDataset(_Contract):
    kind: Literal["paired_candles"]
    dataset_version: OpaqueRef
    symbol: TestnetSymbol
    hedge_symbol: TestnetSymbol
    source: Literal["bybit_testnet_public", "bybit_demo_archive", "offline_fixture"]
    candles: Annotated[int, Field(ge=250, le=4096)]
    first_bar_ms: _Count
    last_close_ms: _Count
    replay_start_ms: _Count
    delay_hours: Annotated[int, Field(ge=1, le=24)]
    calibration_bars: Annotated[int, Field(ge=64, le=128)]
    archive_bytes_sha256: Digest
    dependent_data_sha256: Digest
    hedge_data_sha256: Digest
    assumptions_sha256: Digest
    statsmodels_version: str
    strategy_ids: Annotated[tuple[Literal["statistical_arbitrage"], ...], Field(min_length=1, max_length=1)]


type ReplayDataset = StrategyDataset | StrategyVenueDataset | StrategyPassiveDataset | StrategyPairDataset


class StrategyCatalog(_Contract):
    strategies: tuple[StrategyEntry, ...]
    datasets: tuple[ReplayDataset, ...]


class StrategyBacktestRequest(_Contract):
    dataset_version: OpaqueRef
    strategies: Annotated[list[StrategyRef], Field(min_length=1, max_length=4)]

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len({(ref.strategy_id, ref.version) for ref in self.strategies}) != len(self.strategies):
            raise ValueError("duplicate_strategy")
        return self


class StrategyPerformanceQuery(StrategyRef):
    dataset_version: OpaqueRef


class StrategyWindow(_Contract):
    phase: Literal["backtest", "out_of_sample", "walk_forward", "native"]
    start_ms: _Count
    end_ms: _Count
    samples: _Count
    signal_ready_samples: _Count
    trace_sha256: Digest
    artifact_sha256: Digest
    train_start_ms: _Count | None
    train_end_ms: _Count | None
    metrics: tuple[StrategyMetric, ...]


class StrategyReplay(StrategyRef):
    engine: Literal["nautilus_trader"]
    engine_version: str
    implementation_sha256: Digest
    defaults_sha256: Digest
    metrics_code_sha256: Digest
    windows: Annotated[tuple[StrategyWindow, ...], Field(min_length=5, max_length=19)]


class StrategyStudy(_Contract):
    dataset: ReplayDataset
    replays: Annotated[tuple[StrategyReplay, ...], Field(min_length=1, max_length=4)]
    research_only: Literal[True]
    deployment_eligible: Literal[False]


class StrategyBacktestReceipt(_Contract):
    id: Digest
    study: StrategyStudy
