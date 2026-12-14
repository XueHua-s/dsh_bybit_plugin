"""Read Testnet observations and compare like-for-like strategy cohorts."""

from collections import defaultdict
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass, replace
from decimal import Context, Decimal, localcontext
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Event
from typing import Annotated
from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from quant_data.model_evidence_store import ModelEvidenceDocument, ScheduledReviewEvidence
from quant_execution.bybit_klines import HOUR_MS
from quant_execution.bybit_preflight import ProviderUnavailable

from .bybit_operator_frame import parse_json_object, require_object
from .local_capability import read_local_capability
from .research_evaluation import TestnetSymbol
from .research_history import artifact_digest, artifact_json
from .strategy_regime import Regime
from .testnet_position_contract import POSITION_QUERY_WINDOW_MS, TestnetClosedPosition, TestnetStrategyPerformance

_MAX_RESPONSE = 512 * 1024
_BASIS_POINTS = 10_000
_ZERO = Decimal(0)


class TestnetFeedbackPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    session_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]
    minimum_closed_positions: Annotated[int, Field(ge=2, le=256)] = 5
    degradation_bps: Annotated[int, Field(ge=1, le=10_000)] = 20
    opening_lookback_hours: Annotated[int, Field(ge=0, le=24)] = 24

    def opening_start(self, start_ms: int) -> int | None:
        return max(1, start_ms - self.opening_lookback_hours * HOUR_MS) if self.opening_lookback_hours else None


type TestnetFeedbackRead = Callable[[str, TestnetSymbol, int, int, int | None], TestnetStrategyPerformance]
type TestnetCohort = tuple[str, str, str, str]


@dataclass(frozen=True, slots=True)
class TestnetFeedbackObserver:
    socket_path: Path
    origin: str

    def read(
        self, session_id: str, symbol: TestnetSymbol, start_ms: int, end_ms: int, opened_since_ms: int | None = None
    ) -> TestnetStrategyPerformance:
        try:
            token = read_local_capability(self.socket_path, self.origin, session_id, "testnet")
        except (ValueError, OSError):
            raise ProviderUnavailable("testnet_feedback_observation_unavailable") from None
        origin = urlsplit(self.origin)
        host, port = origin.hostname, origin.port
        if host is None or port is None:
            raise ValueError("testnet_feedback_origin_invalid")
        query = {"symbol": symbol, "start_ms": start_ms, "end_ms": end_ms}
        if opened_since_ms is not None:
            query["opened_since_ms"] = opened_since_ms
        params = urlencode(query)
        try:
            with closing(HTTPConnection(host, port, timeout=12)) as client:
                client.request(
                    "GET",
                    f"/api/v1/testnet/strategy-performance?{params}",
                    headers={"Authorization": f"Bearer {token}"},
                )
                response = client.getresponse()
                if response.status in (401, 503):
                    raise ProviderUnavailable("testnet_feedback_observation_unavailable")
                if response.status != 200:
                    raise ValueError("testnet_feedback_observation_refused")
                raw = response.read(_MAX_RESPONSE + 1)
        except (OSError, HTTPException):
            raise ProviderUnavailable("testnet_feedback_observation_unavailable") from None
        try:
            if len(raw) <= _MAX_RESPONSE and token.encode("ascii") not in raw:
                return TestnetStrategyPerformance.model_validate_json(raw)
        except ValidationError:
            pass
        raise ValueError("testnet_feedback_observation_invalid")


def collect_testnet_feedback(
    read: TestnetFeedbackRead,
    policy: TestnetFeedbackPolicy,
    symbol: TestnetSymbol,
    start_ms: int,
    end_ms: int,
    stop: Event,
) -> tuple[TestnetStrategyPerformance, ...]:
    windows = []
    for left in range(start_ms, end_ms, POSITION_QUERY_WINDOW_MS):
        if stop.is_set():
            break
        right = min(left + POSITION_QUERY_WINDOW_MS, end_ms)
        window = read(policy.session_id, symbol, left, right, policy.opening_start(left))
        _require_window(window, policy, symbol, left, right)
        windows.append(window)
    return tuple(windows)


def _require_window(
    window: TestnetStrategyPerformance, policy: TestnetFeedbackPolicy, symbol: str, start_ms: int, end_ms: int
) -> None:
    span = end_ms - start_ms
    if (
        (window.session_id, window.symbol, window.start_ms, window.end_ms)
        != (policy.session_id, symbol, start_ms, end_ms)
        or window.opened_since_ms != policy.opening_start(start_ms)
        or not 0 < span <= POSITION_QUERY_WINDOW_MS
        or window.covered_ms > span
        or (window.covered_ms == span) != (window.gap_count == 0)
    ):
        raise ValueError("testnet_feedback_window_scope_invalid")
    opening_start = start_ms if window.opened_since_ms is None else window.opened_since_ms
    previous_close = opening_start
    with localcontext(Context(prec=100)):
        for position in window.closed_positions:
            if (
                not opening_start < position.opened_at_ms <= position.closed_at_ms
                or not start_ms < position.closed_at_ms <= end_ms
                or position.opened_at_ms < previous_close
                or position.first_revision >= position.confirmed_revision
                or (position.sampled_drawdown_usdt is None) != (position.mark_samples == 0)
                or Decimal(position.gross_pnl_usdt) + Decimal(position.funding_usdt) - Decimal(position.fees_usdt)
                != Decimal(position.net_pnl_usdt)
            ):
                raise ValueError("testnet_feedback_position_invalid")
            previous_close = position.closed_at_ms


@dataclass(frozen=True, slots=True)
class _Interval:
    windows: tuple[TestnetStrategyPerformance, ...]
    start_ms: int
    end_ms: int
    covered_ms: int
    gap_count: int
    ambiguous: int
    unattributed: int
    omitted: int
    limited: bool
    open_at_boundary: bool

    @classmethod
    def check(
        cls, windows: tuple[TestnetStrategyPerformance, ...], policy: TestnetFeedbackPolicy, symbol: str, end_ms: int
    ) -> "_Interval":
        if not 1 <= len(windows) <= 7:
            raise ValueError("testnet_feedback_intervals_invalid")
        start = before = next(iter(windows)).start_ms
        last_close = 0
        for window in windows:
            _require_window(window, policy, symbol, before, window.end_ms)
            if window.closed_positions:
                if window.closed_positions[0].opened_at_ms < last_close:
                    raise ValueError("testnet_feedback_positions_overlap")
                last_close = window.closed_positions[-1].closed_at_ms
            before = window.end_ms
        if before != end_ms:
            raise ValueError("testnet_feedback_end_invalid")
        return cls(
            windows,
            start,
            end_ms,
            sum(window.covered_ms for window in windows),
            sum(window.gap_count for window in windows),
            sum(window.ambiguous_movements for window in windows),
            sum(window.unattributed_closures for window in windows),
            sum(window.closed_positions_omitted for window in windows),
            any(window.read_limit_reached for window in windows),
            any(window.open_position_seen for window in windows[:-1]),
        )

    @property
    def complete(self) -> bool:
        return not any((self.gap_count, self.ambiguous, self.unattributed, self.omitted, self.limited))

    def groups(self) -> dict[TestnetCohort, list[TestnetClosedPosition]]:
        groups: dict[TestnetCohort, list[TestnetClosedPosition]] = defaultdict(list)
        for window in self.windows:
            for row in window.closed_positions:
                regime = row.opening_regime or Regime.UNKNOWN
                groups[(row.strategy.strategy_id, row.strategy.version, row.evaluation_ref, regime.value)].append(row)
        return groups

    def coverage(self) -> dict[str, object]:
        return {
            "state": "complete" if self.complete else "partial",
            "covered_ms": self.covered_ms,
            "gap_count": self.gap_count,
            "ambiguous_movements": self.ambiguous,
            "unattributed_closures": self.unattributed,
            "closed_positions_omitted": self.omitted,
            "read_limit_reached": self.limited,
            "open_position_at_internal_cutoff": self.open_at_boundary,
            "open_position_at_end": self.windows[-1].open_position_seen,
        }


def _text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    result = format(value, ".18f").rstrip("0").rstrip(".")
    return "0" if result == "-0" else result


def _notional(rows: list[TestnetClosedPosition]) -> Decimal | None:
    amounts = [Decimal(row.entry_notional_usdt) for row in rows if row.entry_notional_usdt is not None]
    return sum(amounts, _ZERO) if rows and len(amounts) == len(rows) and min(amounts) > 0 else None


def _net_return_bps(rows: list[TestnetClosedPosition]) -> Decimal | None:
    notional = _notional(rows)
    return (
        None if notional is None else _BASIS_POINTS * sum((Decimal(row.net_pnl_usdt) for row in rows), _ZERO) / notional
    )


def _cohort(
    key: TestnetCohort,
    current: list[TestnetClosedPosition],
    prior: list[TestnetClosedPosition],
    policy: TestnetFeedbackPolicy,
    complete: bool,
) -> dict[str, object]:
    strategy_id, version, evaluation, regime = key
    present = _net_return_bps(current)
    prior_return = _net_return_bps(prior)
    eligible = (
        complete
        and Regime(regime).allows_strategy
        and len(current) >= policy.minimum_closed_positions
        and present is not None
    )
    pnl_state = "insufficient_evidence"
    if eligible and present is not None:
        pnl_state = "profitable" if present > 0 else "loss_making" if present < 0 else "break_even"
    change = None
    stability = "insufficient_evidence"
    if eligible and len(prior) >= policy.minimum_closed_positions and present is not None and prior_return is not None:
        change = present - prior_return
        if change <= -policy.degradation_bps:
            stability = "deteriorating"
        elif change >= policy.degradation_bps:
            stability = "improving"
        else:
            stability = "within_tolerance"
    drawdowns = [Decimal(row.sampled_drawdown_usdt) for row in current if row.sampled_drawdown_usdt is not None]
    slippage = [Decimal(row.entry_slippage_bps) for row in current if row.entry_slippage_bps is not None]
    return {
        "strategy": {"strategy_id": strategy_id, "version": version},
        "evaluation_ref": evaluation,
        "opening_regime": regime,
        "closed_positions": len(current),
        "winning_positions": sum(Decimal(row.net_pnl_usdt) > 0 for row in current),
        "losing_positions": sum(Decimal(row.net_pnl_usdt) < 0 for row in current),
        "entry_notional_usdt": _text(_notional(current)),
        "net_pnl_usdt": _text(sum((Decimal(row.net_pnl_usdt) for row in current), _ZERO)),
        "funding_usdt": _text(sum((Decimal(row.funding_usdt) for row in current), _ZERO)),
        "fees_usdt": _text(sum((Decimal(row.fees_usdt) for row in current), _ZERO)),
        "drawdown_samples": len(drawdowns),
        "worst_sampled_position_drawdown_usdt": _text(max(drawdowns, default=None)),
        "entry_slippage_samples": len(slippage),
        "mean_position_entry_slippage_bps": _text(sum(slippage, _ZERO) / len(slippage) if slippage else None),
        "profitability": pnl_state,
        "net_return_bps": _text(present),
        "prior_closed_positions": len(prior),
        "prior_net_return_bps": _text(prior_return),
        "change_bps": _text(change),
        "stability": stability,
        "research_action": "review_strategy_parameters" if stability == "deteriorating" else "continue_observing",
    }


_WINDOWS = TypeAdapter(tuple[TestnetStrategyPerformance, ...])


def retained_testnet_declines(
    current: ScheduledReviewEvidence, previous: ScheduledReviewEvidence, session_id: str, symbol: str
) -> dict[TestnetCohort, Decimal] | None:
    """Recompute qualified declines from retained money and position facts."""
    current_body = _retained_body(current, session_id, symbol)
    previous_body = _retained_body(previous, session_id, symbol)
    policy = TestnetFeedbackPolicy.model_validate(current_body["policy"])
    if previous_body["policy"] != current_body["policy"] or policy.session_id != session_id:
        raise ValueError("testnet_feedback_policy_changed")
    active = _Interval.check(_read_windows(current_body), policy, symbol, current.run.end_ms)
    prior = _Interval.check(_read_windows(previous_body), policy, symbol, previous.run.end_ms)
    if active.start_ms != prior.end_ms or not active.complete or not prior.complete:
        return None
    baseline = prior.groups()
    declines: dict[TestnetCohort, Decimal] = {}
    with localcontext(Context(prec=100)):
        for key, present in active.groups().items():
            earlier = baseline.get(key, [])
            if not Regime(key[3]).allows_strategy or min(len(present), len(earlier)) < policy.minimum_closed_positions:
                continue
            actual, reference = _net_return_bps(present), _net_return_bps(earlier)
            if actual is not None and reference is not None and actual - reference <= -policy.degradation_bps:
                declines[key] = actual - reference
    return declines


def _retained_body(receipt: ScheduledReviewEvidence, session_id: str, symbol: str) -> dict[str, object]:
    report = parse_json_object(receipt.report_text.encode())
    body = require_object(report.get("testnet_feedback"))
    if (body.get("session_id"), body.get("symbol"), body.get("end_ms"), body.get("source")) != (
        session_id,
        symbol,
        receipt.run.end_ms,
        "signed_position_ledger",
    ):
        raise ValueError("testnet_feedback_scope_invalid")
    return body


def _read_windows(body: dict[str, object]) -> tuple[TestnetStrategyPerformance, ...]:
    if body.get("observations_sha256") != artifact_digest(body.get("windows")):
        raise ValueError("testnet_feedback_observation_digest_invalid")
    return _WINDOWS.validate_json(artifact_json(body["windows"]))


def attach_testnet_feedback(
    evidence: ModelEvidenceDocument,
    previous: dict[str, object],
    windows: tuple[TestnetStrategyPerformance, ...],
    policy: TestnetFeedbackPolicy,
    symbol: str,
    end_ms: int,
) -> ModelEvidenceDocument:
    interval = _Interval.check(windows, policy, symbol, end_ms)
    baseline: dict[TestnetCohort, list[TestnetClosedPosition]] = {}
    if "testnet_feedback" in previous:
        last = require_object(previous["testnet_feedback"])
        prior = _Interval.check(_read_windows(last), policy, symbol, interval.start_ms)
        if prior.complete:
            baseline = prior.groups()
    with localcontext(Context(prec=100)):
        cohorts = [
            _cohort(key, current, baseline.get(key, []), policy, interval.complete)
            for key, current in sorted(interval.groups().items())
        ]
    observations = [window.model_dump(mode="json") for window in windows]
    report = parse_json_object(evidence.report_text.encode("utf-8"))
    report.pop("artifact_sha256")
    report["testnet_feedback"] = {
        "source": "signed_position_ledger",
        "session_id": policy.session_id,
        "symbol": symbol,
        "start_ms": interval.start_ms,
        "end_ms": interval.end_ms,
        "policy": policy.model_dump(mode="json", exclude_defaults=True),
        "coverage": interval.coverage(),
        "observations_sha256": artifact_digest(observations),
        "windows": observations,
        "cohorts": cohorts,
    }
    checksum = artifact_digest(report)
    return replace(
        evidence, artifact_sha256=checksum, report_text=artifact_json(report | {"artifact_sha256": checksum})
    )


def testnet_feedback_status(report: dict[str, object]) -> dict[str, object] | None:
    body = report.get("testnet_feedback")
    if body is None:
        return None
    feedback = require_object(body)
    cohorts = feedback["cohorts"]
    if not isinstance(cohorts, list):
        raise TypeError("testnet_feedback_cohorts_invalid")
    return {
        "end_ms": feedback["end_ms"],
        "coverage": require_object(feedback["coverage"])["state"],
        "cohorts": len(cohorts),
        "deteriorating_cohorts": sum(require_object(cohort)["stability"] == "deteriorating" for cohort in cohorts),
        "observations_sha256": feedback["observations_sha256"],
    }
