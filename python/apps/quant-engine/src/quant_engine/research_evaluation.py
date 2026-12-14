"""Structured research evidence and the installed-strategy qualification boundary."""

import hashlib
import json
from importlib.resources import files
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_data.research_ledger import StrategyApproval
from quant_execution.bybit_klines import HOUR_MS, LINEAR_USDT, WINDOW
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.metadata import Market

from .research_economics import EconomicEvidence
from .strategy_regime import ReviewRegime
from .strategy_selector import MAX_EVALUATION_AGE_MS, MIN_OOS_SAMPLE_COUNT

TestnetSymbol = Annotated[str, Field(pattern=LINEAR_USDT)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
OpaqueRef = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,95}$")]
_Time = Annotated[int, Field(gt=0, le=2**53 - 1)]
_Fraction = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
_Score = Annotated[float, Field(ge=-100, le=100, allow_inf_nan=False)]
_BasisPoints = Annotated[float, Field(ge=0, le=10_000, allow_inf_nan=False)]
_Observations = Annotated[int, Field(ge=1, le=1_000_000)]
ReviewRegimes = Annotated[list[ReviewRegime], Field(min_length=1, max_length=6)]


class _Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ReviewedStrategy(_Evidence):
    """Existing launcher roster entry, also returned by the local approval CLI."""

    symbol: TestnetSymbol
    strategy_id: OpaqueRef
    version: OpaqueRef
    approval_ref: OpaqueRef
    defaults_sha256: Digest
    evaluation_sha256: Digest
    evaluated_at_ms: _Time
    oos_score: _Score
    confidence: _Fraction
    expected_cost_bps: _BasisPoints
    out_of_sample_samples: Annotated[int, Field(ge=MIN_OOS_SAMPLE_COUNT, le=1_000_000)]
    regimes: ReviewRegimes
    candidate_sha256: Digest | None = None


class _Receipt(_Evidence):
    artifact_sha256: Digest
    finished_at_ms: _Time
    passed: bool


class _IsolatedReceipt(_Receipt):
    runtime_sha256: Digest
    network_disabled: bool
    credential_free: bool


class _WindowReceipt(_Receipt):
    economics_sha256: Digest | None = None
    start_ms: _Time
    end_ms: _Time
    samples: _Observations
    trades: Annotated[int, Field(ge=0, le=1_000_000)]
    net_return: Annotated[float, Field(ge=-1, le=100, allow_inf_nan=False)]
    max_drawdown: _Fraction

    @model_validator(mode="after")
    def valid_window(self) -> Self:
        if not self.start_ms < self.end_ms <= self.finished_at_ms:
            raise ValueError("strategy_evaluation_window_invalid")
        return self


class _OosReceipt(_WindowReceipt):
    score: _Score | None
    confidence: _Fraction
    expected_cost_bps: _BasisPoints
    regimes: ReviewRegimes


class _FoldReceipt(_WindowReceipt):
    train_start_ms: _Time
    train_end_ms: _Time

    @model_validator(mode="after")
    def prior_training(self) -> Self:
        if not self.train_start_ms < self.train_end_ms <= self.start_ms:
            raise ValueError("strategy_evaluation_fold_leakage")
        return self


class _NativeReceipt(_WindowReceipt):
    engine: Literal["nautilus_trader"]


class _PaperReceipt(_WindowReceipt):
    environment: Literal["internal_paper", "demo"]


class EvaluationReport(_Evidence):
    format_version: Literal[1]
    hypothesis: Annotated[str, Field(min_length=1, max_length=1000)]
    symbol: TestnetSymbol
    market: Literal["linear"]
    interval: Literal["1h"]
    strategy_id: OpaqueRef
    version: OpaqueRef
    source_repository: Annotated[str, Field(min_length=1, max_length=256)]
    license: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9.+-]{0,63}$")]
    model_version: OpaqueRef
    dataset_version: OpaqueRef
    implementation_sha256: Digest
    defaults_sha256: Digest
    data_sha256: Digest
    cost_model_sha256: Digest
    isolated: _IsolatedReceipt | None = None
    backtest: _WindowReceipt | None = None
    out_of_sample: _OosReceipt | None = None
    walk_forward: Annotated[list[_FoldReceipt], Field(max_length=16)] = Field(default_factory=list)
    native: _NativeReceipt | None = None
    paper: _PaperReceipt | None = None
    economics: EconomicEvidence | None = None

    @model_validator(mode="after")
    def ordered_evidence(self) -> Self:
        backtest, oos, native, paper = self.backtest, self.out_of_sample, self.native, self.paper
        phases = (self.isolated, backtest, oos, next(iter(self.walk_forward), None), native, paper)
        windows = tuple(window for window in (backtest, oos, *self.walk_forward, native) if window is not None)
        stages = tuple(stage for stage in (self.isolated, *windows, paper) if stage is not None)
        if (
            not self.hypothesis.strip()
            or any(left is None and right is not None for left, right in pairwise(phases))
            or (backtest is not None and oos is not None and backtest.end_ms > oos.start_ms)
            or any(left.end_ms > right.start_ms for left, right in pairwise(self.walk_forward))
            or any(left.finished_at_ms > right.finished_at_ms for left, right in pairwise(stages))
            or (native is not None and len(self.walk_forward) < 2)
            or (native is not None and paper is not None and native.finished_at_ms > paper.start_ms)
            or (
                native is not None
                and oos is not None
                and (native.start_ms > oos.start_ms or native.end_ms < oos.end_ms)
            )
            or any((window.end_ms - window.start_ms) // HOUR_MS < window.samples for window in windows)
            or (oos is not None and len(set(oos.regimes)) != len(oos.regimes))
        ):
            raise ValueError("strategy_evaluation_stage_order_invalid")
        return self

    def canonical_json(self) -> str:
        document = self.model_dump(mode="json")
        # Preserve v1 content addresses: only these additive optional fields were
        # absent from old producers. Existing nullable fields remain serialized.
        if self.economics is None:
            document.pop("economics")
        for receipt in [document[name] for name in ("backtest", "out_of_sample", "native", "paper")] + document[
            "walk_forward"
        ]:
            if isinstance(receipt, dict) and receipt.get("economics_sha256") is None:
                receipt.pop("economics_sha256", None)
        return _canonical(document)

    def require_testnet_eligible(self, now_ms: int) -> None:
        paper = self.paper
        if paper is None:
            raise ValueError("strategy_evaluation_incomplete")
        self._require_historical(now_ms)
        self._require_economics(now_ms)
        if not 0 <= now_ms - paper.finished_at_ms <= MAX_EVALUATION_AGE_MS or not paper.passed or not paper.trades:
            raise ValueError("strategy_evaluation_not_qualified")

    def require_paper_candidate(self, now_ms: int) -> None:
        if self.paper is not None:
            raise ValueError("paper_evaluation_already_attached")
        self._require_historical(now_ms)

    def _require_historical(self, now_ms: int) -> None:
        isolated, backtest, oos, native = self.isolated, self.backtest, self.out_of_sample, self.native
        if isolated is None or backtest is None or oos is None or native is None or len(self.walk_forward) < 2:
            raise ValueError("strategy_evaluation_incomplete")
        if (
            native.finished_at_ms > now_ms
            or not all(stage.passed for stage in (isolated, backtest, oos, *self.walk_forward, native))
            or not isolated.network_disabled
            or not isolated.credential_free
            or oos.samples < MIN_OOS_SAMPLE_COUNT
            or native.trades == 0
        ):
            raise ValueError("strategy_evaluation_not_qualified")
        definition = next(
            (
                item
                for item in STRATEGY_METADATA
                if (item.strategy_id, item.version) == (self.strategy_id, self.version)
            ),
            None,
        )
        if (
            definition is None
            or (definition.source_repository, definition.license) != (self.source_repository, self.license)
            or Market.LINEAR not in definition.supported_markets
            or self.interval not in definition.timeframes
            or definition.warmup_period > WINDOW
            or not ({"ALL", self.symbol} & set(definition.supported_instruments))
            or self.defaults_sha256 != defaults_digest(self.strategy_id)
            or self.implementation_sha256 != implementation_digest()
        ):
            raise ValueError("strategy_evaluation_implementation_mismatch")

    def _require_economics(self, now_ms: int) -> None:
        economics = self.economics
        receipts = [self.backtest, self.out_of_sample, *self.walk_forward, self.native]
        if economics is None:
            raise ValueError("strategy_economics_missing")
        if not 0 <= now_ms - economics.windows[1].end_ms <= MAX_EVALUATION_AGE_MS:
            raise ValueError("strategy_economics_stale")
        if (economics.symbol, economics.data_sha256, economics.cost_model_sha256) != (
            self.symbol,
            self.data_sha256,
            self.cost_model_sha256,
        ) or len(economics.windows) != len(receipts):
            raise ValueError("strategy_economics_receipt_mismatch")
        digest = economics.digest()
        for row, receipt in zip(economics.windows, receipts, strict=True):
            if receipt is None or (
                receipt.economics_sha256 != digest
                or (
                    row.start_ms,
                    row.end_ms,
                    row.samples,
                    row.strategy.filled_orders,
                    row.strategy.net_return,
                    row.strategy.max_drawdown,
                )
                != (
                    receipt.start_ms,
                    receipt.end_ms,
                    receipt.samples,
                    receipt.trades,
                    receipt.net_return,
                    receipt.max_drawdown,
                )
                or (
                    isinstance(receipt, _OosReceipt)
                    and receipt.score
                    != (
                        None
                        if row.strategy.annualized_hourly_sharpe is None
                        else max(-100, min(100, row.strategy.annualized_hourly_sharpe))
                    )
                )
                or (
                    isinstance(receipt, _FoldReceipt)
                    and (receipt.train_start_ms, receipt.train_end_ms) != (row.train_start_ms, row.train_end_ms)
                )
            ):
                raise ValueError("strategy_economics_receipt_mismatch")
        economics.require_eligible(changed=False)

    def attach_paper_receipt(self, paper: dict[str, object]) -> Self:
        return type(self).model_validate(self.model_dump() | {"paper": paper})

    def roster_entry(self, approval: StrategyApproval) -> ReviewedStrategy:
        oos, paper = self.out_of_sample, self.paper
        if oos is None or paper is None:
            raise ValueError("strategy_evaluation_incomplete")
        return ReviewedStrategy(
            symbol=self.symbol,
            strategy_id=self.strategy_id,
            version=self.version,
            approval_ref=approval.review_ref,
            defaults_sha256=self.defaults_sha256,
            evaluation_sha256=approval.evaluation_digest,
            evaluated_at_ms=paper.finished_at_ms,
            oos_score=oos.score or 0,
            confidence=oos.confidence,
            expected_cost_bps=oos.expected_cost_bps,
            out_of_sample_samples=oos.samples,
            regimes=oos.regimes,
        )


def defaults_digest(strategy_id: str) -> str:
    return hashlib.sha256(_canonical(DEFAULT_CONFIGS[strategy_id]).encode("ascii")).hexdigest()


def implementation_digest() -> str:
    source = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in files("quant_strategies").iterdir()
        if path.is_file() and path.name.endswith(".py")
    }
    if "families.py" not in source:
        raise ValueError("strategy_implementation_unavailable")
    return hashlib.sha256(_canonical(source).encode("ascii")).hexdigest()


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
