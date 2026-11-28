"""Conservative valuation of explicit synthetic native state for the real risk evaluator."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from quant_data.admission_contracts import SessionSnapshot
from quant_data.paper_equity import PaperEquityReference
from quant_execution.paper_models import PaperSnapshot
from quant_risk.models import AccountSnapshot, MarketSnapshot, OrderIntent, RiskContext
from quant_strategies import Bar
from quant_strategies import MarketSnapshot as StrategyMarketSnapshot
from quant_strategies.families import DEFAULT_CONFIGS, STRATEGY_METADATA
from quant_strategies.metadata import LifecycleStatus, ValidationStatus

from .paper_config import PaperConfig
from .paper_risk_mark import PaperRiskMark
from .strategy_registry import StrategyRegistry
from .strategy_selector import SelectionCandidate
from .synthetic_fixture_registry import PaperFixtureBundle


def selector_inputs(
    bundle: PaperFixtureBundle, symbol: str
) -> tuple[StrategyMarketSnapshot, tuple[SelectionCandidate, ...], StrategyRegistry]:
    """Convert one immutable fixture symbol into selector-owned typed inputs."""

    if type(bundle) is not PaperFixtureBundle or type(symbol) is not str:
        raise ValueError("invalid_selector_context")
    bundle.resolve(symbol)
    bars = bundle.bars_by_symbol[symbol]
    if len(bars) < 21:
        raise ValueError("insufficient_fixture_bars")
    strategy_bars = tuple(
        Bar(
            datetime.fromtimestamp(item.timestamp_ns / 1_000_000_000, tz=UTC),
            float(item.open),
            float(item.high),
            float(item.low),
            float(item.close),
            float(item.volume),
        )
        for item in bars
    )
    evidence = bundle.evidence_by_symbol[symbol]
    candidates = tuple(item.candidate() for item in evidence)
    registry = StrategyRegistry()
    registered = 0
    metadata_by_key = {(item.strategy_id, item.version): item for item in STRATEGY_METADATA}
    for item in evidence:
        metadata = metadata_by_key.get((item.strategy_id, item.version))
        if metadata is None:
            continue
        approved = replace(
            metadata,
            validation_status=ValidationStatus.PAPER_PASSED,
            current_status=LifecycleStatus.APPROVED,
            approval_ref=item.approval_ref,
        )
        registry.register(approved, DEFAULT_CONFIGS[item.strategy_id])
        registered += 1
    if registered == 0:
        raise ValueError("no_fixture_approved_strategies")
    return StrategyMarketSnapshot(strategy_bars), candidates, registry


def risk_context(
    config: PaperConfig,
    durable: SessionSnapshot,
    native: PaperSnapshot,
    intent: OrderIntent,
    now_ms: int,
    consumed_bid: Decimal,
    consumed_ask: Decimal,
    mark: PaperRiskMark,
    reference: PaperEquityReference | None,
    *,
    funding_rate: Decimal = Decimal(0),
) -> RiskContext:
    """Use durable positions/reservations, delivered fixture depth and native account truth.

    Every position is charged gross at the larger quote. Unknown native/durable position
    divergence is reconciled by the caller before this function can authorize submission.
    Finite depth is depleted cumulatively and is never refreshed by a request.
    """
    fixture = config.fixture_for(intent.symbol)
    spec = fixture.instrument
    target_market = next(item for item in native.instruments if item.symbol == intent.symbol)
    executable = target_market.ask if intent.side == "BUY" else target_market.bid
    depth = max(
        Decimal(0),
        (target_market.ask_size - consumed_ask) if intent.side == "BUY" else (target_market.bid_size - consumed_bid),
    )
    market = MarketSnapshot(
        spec.symbol,
        intent,
        target_market.market_timestamp_ns // 1_000_000,
        target_market.bid,
        target_market.ask,
        executable,
        depth * executable,
        funding_rate,
        Decimal(1),
        spec.size_increment,
        spec.price_increment,
        spec.min_quantity,
        spec.max_quantity,
        spec.min_notional,
    )
    window = mark.loss_window(reference)
    account = AccountSnapshot(
        native.account_id,
        "internal_paper",
        mark.observed_at_ms,
        mark.equity,
        mark.available_margin,
        mark.equity if window is None else window.daily_reference,
        Decimal(0) if window is None else window.daily_loss,
        mark.equity if window is None else window.drawdown_reference,
        True,
        not durable.protected,
        window is not None,
    )
    return RiskContext(
        str(durable.generation),
        now_ms,
        now_ms,
        now_ms,
        (durable.last_admitted_at_ns or 0) // 1_000_000,
        account,
        market,
        mark.positions,
        mark.reservations,
        config.correlations,
        durable.protected,
        equity_loss_window=window,
    )
