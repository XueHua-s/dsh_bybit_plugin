"""Capture public maintenance evidence and replay a single-contract margin scenario."""

from dataclasses import asdict, replace
from decimal import Decimal
from importlib.metadata import version
from time import time_ns
from typing import Annotated, Literal
from urllib.parse import urlencode

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_read_transport import TESTNET_ENDPOINT, ReadTransport, UrllibReadTransport
from quant_execution.bybit_report_reader import parse_v5_result
from quant_execution.bybit_risk_reference import MARK_HISTORY_PATH, RISK_LIMIT_PATH
from quant_execution.historical import replay_history
from quant_execution.historical_margin import HistoricalMargin, MaintenanceTier
from quant_strategies.advanced import DCA
from quant_strategies.passive import PASSIVE_STRATEGIES

from .research_evaluation import Digest, TestnetSymbol
from .research_history import (
    HistoricalInput,
    _decimal,
    _replay_identity,
    _replay_instrument,
    _split_windows,
    _strategy_steps,
    artifact_digest,
)
from .research_metrics import execution_trace, replay_metrics

_QuoteAmount = Annotated[Decimal, BeforeValidator(_decimal), Field(gt=0, le=Decimal("1e18"))]
_Deduction = Annotated[Decimal, BeforeValidator(_decimal), Field(ge=0, le=Decimal("1e18"))]
_Leverage = Annotated[Decimal, BeforeValidator(_decimal), Field(ge=1, le=200)]
_Rate = Annotated[Decimal, BeforeValidator(_decimal), Field(gt=0, lt=1)]
_Timestamp = Annotated[int, Field(gt=0, le=2**53 - 1)]
_MARK_PAGE_LENGTH = 1_000


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class CapturedMark(_Input):
    start_ms: _Timestamp
    opening_price: _QuoteAmount


class CapturedTier(_Input):
    notional_limit: _QuoteAmount
    maintenance_rate: _Rate
    deduction_usdt: _Deduction
    maximum_leverage: _Leverage

    def terms(self) -> MaintenanceTier:
        return MaintenanceTier(self.notional_limit, self.maintenance_rate, self.deduction_usdt, self.maximum_leverage)


class MarginEvidence(_Input):
    environment: Literal["testnet"]
    symbol: TestnetSymbol
    dataset_sha256: Digest
    observed_at_ms: _Timestamp
    mark_opens: Annotated[list[CapturedMark], Field(min_length=3, max_length=4096)]
    tiers: Annotated[list[CapturedTier], Field(min_length=1, max_length=128)]

    def match(self, job: HistoricalInput, dataset_sha256: str) -> None:
        now_ms = time_ns() // 1_000_000
        expected = [bar.start_ms for bar in job.candles]
        if (
            self.symbol != job.symbol
            or self.dataset_sha256 != dataset_sha256
            or [mark.start_ms for mark in self.mark_opens] != expected
            or not expected[-1] + HOUR_MS <= self.observed_at_ms <= now_ms
        ):
            raise ValueError("historical_margin_evidence_mismatch")


def capture_margin_evidence(
    job: HistoricalInput, dataset_sha256: str, *, transport: ReadTransport | None = None
) -> MarginEvidence:
    """Use credential-free Testnet routes and archive exactly the sealed candle range."""
    job.require_closed()
    reader = transport if transport is not None else UrllibReadTransport(max_response_bytes=512_000)

    def read(path: str, query: dict[str, str]) -> dict[str, object]:
        raw = reader.get(
            TESTNET_ENDPOINT + path, urlencode({"category": "linear", "symbol": job.symbol, **query}), {}, 5
        )
        return dict(parse_v5_result(raw))

    marks: list[CapturedMark] = []
    for offset in range(0, len(job.candles), _MARK_PAGE_LENGTH):
        page = job.candles[offset : offset + _MARK_PAGE_LENGTH]
        result = read(
            MARK_HISTORY_PATH,
            {
                "interval": "60",
                "start": str(page[0].start_ms),
                "end": str(page[-1].start_ms + HOUR_MS - 1),
                "limit": str(len(page)),
            },
        )
        rows = result.get("list")
        if result.get("category") != "linear" or result.get("symbol") != job.symbol or not isinstance(rows, list):
            raise ValueError("historical_margin_market_scope_invalid")
        if len(rows) != len(page):
            raise ValueError("historical_margin_mark_coverage_incomplete")
        for row, candle in zip(reversed(rows), page, strict=True):
            if not isinstance(row, list) or len(row) != 5 or row[0] != str(candle.start_ms):
                raise ValueError("historical_margin_mark_coverage_incomplete")
            marks.append(CapturedMark.model_validate({"start_ms": candle.start_ms, "opening_price": row[1]}))

    result = read(RISK_LIMIT_PATH, {})
    rows = result.get("list")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 128 or result.get("nextPageCursor"):
        raise ValueError("historical_margin_tier_coverage_incomplete")
    tiers = []
    for row in rows:
        if not isinstance(row, dict) or row.get("symbol") != job.symbol:
            raise ValueError("historical_margin_market_scope_invalid")
        deduction = row.get("mmDeduction")
        tiers.append(
            CapturedTier.model_validate(
                {
                    "notional_limit": row.get("riskLimitValue"),
                    "maintenance_rate": row.get("maintenanceMargin"),
                    "deduction_usdt": "0" if deduction == "" else deduction,
                    "maximum_leverage": row.get("maxLeverage"),
                }
            )
        )
    tiers.sort(key=lambda item: item.notional_limit)
    HistoricalMargin(Decimal(1), tuple(item.terms() for item in tiers))
    return MarginEvidence(
        environment="testnet",
        symbol=job.symbol,
        dataset_sha256=dataset_sha256,
        observed_at_ms=time_ns() // 1_000_000,
        mark_opens=marks,
        tiers=tiers,
    )


def replay_margin_scenario(
    job: HistoricalInput,
    evidence: MarginEvidence,
    dataset_sha256: str,
    evidence_sha256: str,
    strategy_id: str,
    leverage: Decimal,
) -> dict[str, object]:
    """Return research evidence separate from the venue approval registry."""
    job.require_closed()
    evidence.match(job, dataset_sha256)
    if strategy_id == DCA or strategy_id in PASSIVE_STRATEGIES:
        raise ValueError("historical_margin_requires_directional_targets")
    instrument = _replay_instrument(job)
    identity = _replay_identity(job, strategy_id, instrument)
    steps, _ = _strategy_steps(job, strategy_id, None)
    tier_terms = tuple(item.terms() for item in evidence.tiers)
    trials = []
    for multiple in dict.fromkeys((Decimal(1), leverage)):
        margin = HistoricalMargin(multiple, tier_terms)
        partitions = []
        final_trace: dict[str, object] | None = None
        for window in _split_windows(job):
            window_steps = tuple(
                replace(steps[i], risk_mark=evidence.mark_opens[i].opening_price)
                for i in range(window.first, window.end)
            )
            terminal = replace(steps[window.end], target=None, risk_mark=evidence.mark_opens[window.end].opening_price)
            replay = replay_history(
                instrument,
                (*window_steps, terminal),
                initial_cash=job.costs.initial_cash,
                exposure_fraction=job.costs.exposure_fraction,
                margin=margin,
            )
            final_trace = execution_trace(replay)
            breach = replay.liquidation
            partitions.append(
                {
                    "phase": window.phase,
                    "start_ms": job.candles[window.first].start_ms,
                    "end_ms": job.candles[window.end].start_ms,
                    "valuation_samples": len(replay.marks),
                    "liquidation": None if breach is None else asdict(breach),
                    "liquidation_fills": 0
                    if breach is None
                    else sum(item.timestamp_ns >= breach.timestamp_ns for item in replay.fills),
                    "remaining_position": replay.marks[-1].position,
                    "margin_limit_rejections": replay.margin_limit_rejections,
                    "metrics": replay_metrics(replay, job.costs.initial_cash, slippage_bps=job.costs.slippage_bps),
                    "trace_sha256": artifact_digest(final_trace),
                }
            )
        trials.append({"leverage": multiple, "windows": partitions, "final_trace": final_trace})
    return {
        "format_version": 1,
        "research_only": True,
        "scope": "single_usdt_contract_hourly_mark",
        "basis": identity,
        "engine": "nautilus_trader",
        "engine_version": version("nautilus_trader"),
        "dataset_sha256": dataset_sha256,
        "margin_evidence_sha256": evidence_sha256,
        "tier_snapshot_observed_at_ms": evidence.observed_at_ms,
        "trials": trials,
    }
