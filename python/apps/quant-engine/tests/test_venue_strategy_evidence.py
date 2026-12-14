"""Scope live derivative observations to one acknowledged public connection."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from market_http_fixture import MARKET_AUTHORITY, async_market_client, create_test_app
from quant_engine.bybit_liquidations import Liquidation, LiquidationWindow
from quant_engine.bybit_public_trades import PublicTrade, PublicTradeWindow
from quant_engine.market_venue_api import _liquidations, _trades
from quant_engine.research_history import artifact_digest
from test_public_market_stream import Socket, _engine, _eventually

_ENDPOINT = "/api/v1/market/BTCUSDT/venue-evidence"
_ACK = '{"op":"subscribe","success":true}'


def test_venue_strategy_evidence_preserves_derivative_delta_and_generation() -> None:
    async def scenario() -> None:
        first, second = Socket(), Socket()
        engine = _engine(first, second)
        app = create_test_app(("BTCUSDT",), service=engine)
        async with (
            app.router.lifespan_context(app),
            async_market_client(app) as client,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=f"http://{MARKET_AUTHORITY}"
            ) as anonymous,
        ):
            assert (await anonymous.get(_ENDPOINT)).status_code == 401
            assert (await client.get("/api/v1/market/ETHUSDT/venue-evidence")).status_code == 404
            now = int(datetime.now(UTC).timestamp() * 1000) - 100
            first.frames.put_nowait(_ACK)
            first.ticker(
                "snapshot",
                now - 61_000,
                1,
                markPrice="100",
                indexPrice="100",
                fundingRate="-0.0002",
                openInterest="200",
            )
            first.ticker("delta", now, 2, markPrice="101", openInterest="203")
            first.depth(
                "snapshot",
                now,
                9,
                40,
                b=[[str(Decimal(100) - Decimal(index) / 10), "3"] for index in range(5)],
                a=[[str(Decimal("100.1") + Decimal(index) / 10), "1"] for index in range(5)],
            )
            await _eventually(lambda: engine.order_book("BTCUSDT") is not None and engine.latest("BTCUSDT") is not None)
            response = await client.get(_ENDPOINT)
            assert response.status_code == 200
            payload = response.json()
            assert 0 < payload["observation_started_ms"] <= payload["inputs"]["captured_at_ms"]
            assert payload["coverage"] == {
                "ticker": "ready",
                "open_interest": "ready",
                "order_book": "ready",
                "liquidations": "warming_up",
                "trades": "warming_up",
            }
            assert payload["inputs_sha256"] == artifact_digest(payload["inputs"])
            assert payload["inputs"]["ticker"]["funding_rate"] == "-0.0002"
            signals = {item["strategy_id"]: item for item in payload["strategies"]}
            assert all(item["research_only"] and not item["deployment_eligible"] for item in signals.values())
            assert signals["funding_basis"]["research_target_exposure"] == 0
            assert signals["open_interest_momentum"]["research_target_exposure"] == 1
            assert signals["order_book_imbalance"]["research_target_exposure"] == 1
            assert signals["liquidation_imbalance"]["research_target_exposure"] is None
            assert signals["volume_profile"]["research_target_exposure"] is None

            first.ticker("delta", now + 1, 3, indexPrice="")
            await _eventually(lambda: (event := engine.latest("BTCUSDT")) is not None and event.sequence == 3)
            assert (await client.get(_ENDPOINT)).json()["coverage"]["ticker"] == "incomplete"
            first.ticker("delta", now + 2, 4, bid1Price="malformed")
            await _eventually(lambda: bool(second.sent))
            second.frames.put_nowait(_ACK)
            second.ticker("snapshot", now + 3, 10, markPrice="102", openInterest="204")
            await _eventually(lambda: (event := engine.latest("BTCUSDT")) is not None and event.sequence == 10)
            recovered = (await client.get(_ENDPOINT)).json()
            assert recovered["observation_started_ms"] > payload["observation_started_ms"]
            assert recovered["coverage"]["ticker"] == "incomplete"
            assert recovered["coverage"]["open_interest"] == "warming_up"
            assert recovered["inputs"]["interest_reference"] is None
            assert recovered["inputs"]["ticker"]["funding_rate"] is None
            assert recovered["inputs"]["book"] is None

    asyncio.run(scenario())


def test_minute_windows_require_observation_coverage_and_use_matched_event_time() -> None:
    now = 100_000
    new = Liquidation(now - 100, now, "Buy", Decimal(100), Decimal("1.23"))
    expired = Liquidation(now - 60_001, now, "Sell", Decimal(100), Decimal(9))
    future = Liquidation(now + 1, now, "Sell", Decimal(100), Decimal(5))
    state, clean = _liquidations(LiquidationWindow(1, False, (new, expired, future)), now)
    assert state == "ready" and clean is not None
    assert (clean.long_size, clean.short_size, clean.event_count) == (Decimal("1.23"), Decimal(0), 1)
    assert _liquidations(LiquidationWindow(1, True, (new,)), now) == ("truncated", None)
    assert _liquidations(LiquidationWindow(now - 59_999, False, (new,)), now) == ("warming_up", None)
    assert _liquidations(LiquidationWindow(1, False, (expired,)), now)[0] == "quiet"

    trade = PublicTrade("fixture", now, now, 5, "Buy", Decimal(101), Decimal("0.00200"), False, None)
    state, trades = _trades(PublicTradeWindow(1, False, (trade,)), now)
    assert state == "ready" and trades is not None
    assert trades[0].size == Decimal("0.00200")
    assert _trades(PublicTradeWindow(1, True, (trade,)), now) == ("truncated", None)
    assert _trades(PublicTradeWindow(1, False, ()), now) == ("quiet", ())
    assert _trades(PublicTradeWindow(now - 59_999, False, (trade,)), now) == ("warming_up", None)


@pytest.mark.parametrize("value", ("", "Infinity", "-0.5"))
def test_malformed_derivative_delta_clears_interest(value: str) -> None:
    from quant_engine.market_derivatives import DerivativeFields

    base = DerivativeFields.from_wire({"openInterest": "19.850", "markPrice": "100"})
    new = base.with_delta(DerivativeFields.from_wire({"openInterest": value})).tick(2)
    assert new.mark_price == Decimal(100) and new.open_interest is None
