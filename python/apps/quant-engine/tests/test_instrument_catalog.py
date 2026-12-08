"""Test independent market catalogue paging through the real observation guard."""

import json
from collections.abc import Mapping
from contextlib import closing
from urllib.parse import parse_qs

import pytest
from market_http_fixture import create_test_app, market_client
from quant_engine import instrument_catalog
from quant_engine.instrument_catalog import InstrumentCatalog

_PATH = "/api/v1/instruments"


def product(base: str, quote: str = "USDT", contract: str = "LinearPerpetual") -> dict[str, str]:
    return {
        "symbol": base + quote,
        "baseCoin": base,
        "quoteCoin": quote,
        "status": "Trading",
        "contractType": contract,
        "settleCoin": quote,
    }


class _PublicDirectory:
    def __init__(self) -> None:
        self.spot = [product("SOL"), product("BTC"), product("ETH", "USDC")]
        self.calls: list[dict[str, list[str]]] = []
        self.repeat_cursor = False

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert url == "https://api-testnet.bybit.com/v5/market/instruments-info" and headers == {}
        assert timeout_seconds <= 3
        params = parse_qs(query)
        self.calls.append(params)
        category = params["category"][0]
        if category == "spot":
            assert params.keys() == {"category"}
            rows, next_cursor = self.spot, None
        elif "cursor" not in params:
            assert params["limit"] == ["500"]
            rows, next_cursor = [product("ETH"), product("BTC", contract="LinearFutures")], "venue-cursor"
        else:
            assert params["cursor"] == ["venue-cursor"]
            rows = [product("BTC"), product("SOL", "USDC")]
            next_cursor = "venue-cursor" if self.repeat_cursor else None
        result = {"category": category, "list": rows}
        if next_cursor is not None:
            result["nextPageCursor"] = next_cursor
        return json.dumps({"retCode": 0, "result": result}).encode()


def test_spot_uses_local_paging_and_rejects_stale_cursor(monkeypatch: pytest.MonkeyPatch) -> None:
    now = [1.0]
    monkeypatch.setattr(instrument_catalog, "monotonic", lambda: now[0])
    upstream = _PublicDirectory()
    app = create_test_app(("BTCUSDT",), instrument_catalog=InstrumentCatalog(upstream))
    with closing(market_client(app)) as client:
        assert (
            client.get(_PATH, headers={"Origin": "https://elsewhere"}, params={"category": "spot"}).status_code == 403
        )
        # The app transport can be exercised without starting its public WebSocket engine.
        denied = client.get(_PATH, headers={"Authorization": ""}, params={"category": "spot"})
        assert denied.status_code == 401
        first = client.get(_PATH, params={"category": "spot", "limit": 1})
        assert first.status_code == 200
        result = first.json()
        assert result["execution_ready"] is False and result["instruments"][0]["symbol"] == "BTCUSDT"
        next_page = {"category": "spot", "cursor": result["next_cursor"]}
        second = client.get(_PATH, params=next_page).json()
        assert [row["symbol"] for row in second["instruments"]] == ["ETHUSDC", "SOLUSDT"]
        assert second["next_cursor"] is None
        assert upstream.calls == [{"category": ["spot"]}]
        now[0] += 61
        assert client.get(_PATH, params=next_page).status_code == 200
        now[0] += 61
        upstream.spot.append(product("XRP"))
        assert client.get(_PATH, params=next_page).status_code == 409
        assert client.get(_PATH, params={"category": "spot", "cursor": "upstream-guess"}).status_code == 422


def test_linear_pages_upstream_and_filters_rejected_products() -> None:
    upstream = _PublicDirectory()
    good_app = create_test_app(("BTCUSDT",), instrument_catalog=InstrumentCatalog(upstream))
    client = market_client(good_app)
    response = client.get(_PATH, params={"category": "linear"})
    assert response.status_code == 200
    assert [row["symbol"] for row in response.json()["instruments"]] == ["BTCUSDT", "ETHUSDT"]
    assert upstream.calls == [
        {"category": ["linear"], "limit": ["500"]},
        {"category": ["linear"], "limit": ["500"], "cursor": ["venue-cursor"]},
    ]
    upstream.repeat_cursor = True
    bad_app = create_test_app(("BTCUSDT",), instrument_catalog=InstrumentCatalog(upstream))
    bad_client = market_client(bad_app)
    assert bad_client.get(_PATH, params={"category": "linear"}).json() == {"detail": "instrument_catalog_unavailable"}
    attempts = len(upstream.calls)
    assert bad_client.get(_PATH, params={"category": "linear"}).status_code == 503
    assert len(upstream.calls) == attempts
