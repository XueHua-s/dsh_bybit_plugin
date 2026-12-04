import json
from collections.abc import Mapping
from decimal import Decimal
from urllib.parse import parse_qs

import pytest
from quant_execution.bybit_http_provider import PUBLIC_FUNDING_HISTORY_PATH, TESTNET_ENDPOINT
from quant_execution.bybit_klines import HOUR_MS, KLINE_PATH
from quant_execution.bybit_paper_market import BybitPaperMarket
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_risk_reference import MARK_HISTORY_PATH

_DUE = 1_700_000_040_000
_MARK_START = _DUE - 60_000


class _Public:
    def __init__(self, case: str) -> None:
        self.case = case

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert not headers and timeout_seconds == 3
        filters = parse_qs(query)
        assert filters.pop("symbol") == ["SOLUSDT"]
        assert filters.pop("category") == ["linear"]
        if url == TESTNET_ENDPOINT + PUBLIC_FUNDING_HISTORY_PATH:
            assert filters == {"startTime": [str(_DUE - 1)], "endTime": [str(_DUE)], "limit": ["1"]}
            timestamp = _DUE - 60_000 if self.case == "wrong_rate_time" else _DUE
            rows = [{"symbol": "SOLUSDT", "fundingRateTimestamp": str(timestamp), "fundingRate": "-0.0002"}]
        else:
            assert url == TESTNET_ENDPOINT + MARK_HISTORY_PATH
            assert filters == {"interval": ["1"], "start": [str(_MARK_START)], "end": [str(_DUE - 1)], "limit": ["1"]}
            timestamp = _DUE if self.case == "wrong_mark_time" else _MARK_START
            rows = [[str(timestamp), "70.1", "71.9", "70", "71.2"]]
        return json.dumps({"retCode": 0, "result": {"category": "linear", "symbol": "SOLUSDT", "list": rows}}).encode()


@pytest.mark.parametrize("case", ["complete", "wrong_rate_time", "wrong_mark_time"])
def test_paper_funding_matches_exact_settlement_and_preceding_mark_close(case: str) -> None:
    market = BybitPaperMarket("SOLUSDT", _Public(case))
    if case == "complete":
        settlement = market.funding(_DUE)
        assert settlement.settled_at_ms == _DUE
        assert settlement.rate == Decimal("-0.0002")
        assert settlement.mark_price == Decimal("71.2")
    else:
        with pytest.raises(ProviderUnavailable, match="paper_settled_funding_mismatch|paper_funding_mark_unaligned"):
            market.funding(_DUE)


class _PublicHistory:
    def __init__(self, *, duplicate_funding: bool = False) -> None:
        self.duplicate_funding = duplicate_funding
        self.candle_pages: list[int] = []
        self.funding_pages: list[int] = []

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert not headers and timeout_seconds == 3
        filters = parse_qs(query)
        assert filters.pop("symbol") == ["SOLUSDT"]
        assert filters.pop("category") == ["linear"]
        if url == TESTNET_ENDPOINT + "/v5/market/instruments-info":
            rows = [
                {
                    "symbol": "SOLUSDT",
                    "status": "Trading",
                    "settleCoin": "USDT",
                    "contractType": "LinearPerpetual",
                    "baseCoin": "SOL",
                    "fundingInterval": 60,
                    "priceFilter": {"tickSize": "0.001"},
                    "lotSizeFilter": {
                        "qtyStep": "0.1",
                        "minOrderQty": "0.1",
                        "maxOrderQty": "100",
                        "minNotionalValue": "5",
                    },
                }
            ]
        elif url == TESTNET_ENDPOINT + KLINE_PATH:
            begin, end, limit = (int(filters[key][0]) for key in ("start", "end", "limit"))
            assert filters["interval"] == ["60"] and end - begin + 1 == limit * HOUR_MS
            self.candle_pages.append(limit)
            rows = [
                [str(stamp), "70", "71", "69", "70", "100", "7000"]
                for stamp in reversed(range(begin, end + 1, HOUR_MS))
            ]
        else:
            assert url == TESTNET_ENDPOINT + PUBLIC_FUNDING_HISTORY_PATH
            begin, end, limit = (int(filters[key][0]) for key in ("startTime", "endTime", "limit"))
            assert end - begin == (limit - 1) * HOUR_MS + 1
            self.funding_pages.append(limit)
            rows = [
                {"symbol": "SOLUSDT", "fundingRateTimestamp": str(stamp), "fundingRate": "0.00005"}
                for stamp in reversed(range(begin + 1, end + 1, HOUR_MS))
            ]
            if self.duplicate_funding:
                rows[-1] = rows[0]
        return json.dumps({"retCode": 0, "result": {"category": "linear", "symbol": "SOLUSDT", "list": rows}}).encode()


def test_public_history_pages_exact_ranges_and_rejects_duplicate_funding() -> None:
    start = _DUE // HOUR_MS * HOUR_MS
    transport = _PublicHistory()
    history = BybitPaperMarket("SOLUSDT", transport).history(start, start + 1001 * HOUR_MS)
    assert transport.candle_pages == [1000, 1]
    assert transport.funding_pages == [200, 200, 200, 200, 200, 1]
    assert [row.start_ms for row in history.candles] == list(range(start, start + 1001 * HOUR_MS, HOUR_MS))
    assert [at for at, _ in history.funding] == [row.start_ms for row in history.candles]
    corrupt = BybitPaperMarket("SOLUSDT", _PublicHistory(duplicate_funding=True))
    with pytest.raises(ProviderUnavailable, match="funding_row_invalid"):
        corrupt.history(start, start + 2 * HOUR_MS)
