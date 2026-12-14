"""Encode public candle and funding observations for the native replay schema."""

from decimal import Decimal

from quant_execution.bybit_paper_market import PublicResearchHistory

from .research_history import _Costs, _Split


def cost_document(costs: _Costs) -> dict[str, str | int]:
    return {
        key: format(value, "f") if isinstance(value, Decimal) else value for key, value in costs.model_dump().items()
    }


def history_document(
    history: PublicResearchHistory, symbol: str, end_ms: int, costs: _Costs, splits: _Split
) -> dict[str, object]:
    rules = history.instrument
    return {
        "format_version": 1,
        "symbol": symbol,
        "dataset_version": f"{symbol.lower()}-{end_ms}",
        "source": "bybit_testnet_public",
        "funding_interval_hours": history.funding_interval_hours,
        "funding": [{"timestamp_ms": stamp, "rate": format(rate, "f")} for stamp, rate in history.funding],
        "candles": [
            {"start_ms": candle.start_ms}
            | {name: format(getattr(candle, name), "f") for name in ("open", "high", "low", "close", "volume")}
            for candle in history.candles
        ],
        "instrument": {
            name: format(getattr(rules, name), "f")
            for name in ("price_increment", "size_increment", "min_quantity", "max_quantity", "min_notional")
        },
        "costs": cost_document(costs),
        "splits": splits.model_dump(mode="json"),
    }
