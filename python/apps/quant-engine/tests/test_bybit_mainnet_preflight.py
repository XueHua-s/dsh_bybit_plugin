"""Drive the Mainnet operator entry point with a credential pipe and signed fixture."""

import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from quant_engine.bybit_mainnet_bootstrap import main
from quant_engine.bybit_private_frame import ProfileCredential
from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader, run_mainnet_preflight
from quant_execution.bybit_preflight import BybitRestEndpoint, PreflightStatus, ProfileBinding, ProviderUnavailable
from quant_execution.bybit_read_transport import BybitCredential, BybitSignedReader, UrllibReadTransport

_NOW = 1_794_886_400_000
_ENDPOINT = BybitRestEndpoint.MAINNET
_PROFILE = ProfileBinding("fixture-profile", "81234567", "81230000", "mainnet", "linear", _ENDPOINT.value)
_KEY = "mainnet-preflight-fixture-key"
_SECRET = b"mock-preflight-only-secret-material"
_SECRETS = {"api_key": _KEY, "api_secret": _SECRET.decode()}
_FRAME = {**_SECRETS, "profile_ref": _PROFILE.profile_ref, "environment": "mainnet"}
_UNIFIED_CONTRACT_SCOPES = {"ContractTrade": ["Position", "Order"], "Derivatives": ["DerivativesTrade"], "Wallet": []}


class FixtureTransport:
    def __init__(
        self,
        *,
        key_overrides: Mapping[str, object] | None = None,
        available: str = "24.00",
        instrument_status: str = "Trading",
        foreign_position: bool = False,
        bad_category: bool = False,
        fixed_clock: bool = True,
    ) -> None:
        self.key_overrides = key_overrides or {}
        self.available = available
        self.instrument_status = instrument_status
        self.foreign_position = foreign_position
        self.bad_category = bad_category
        self.fixed_clock = fixed_clock
        self.calls: list[tuple[str, Mapping[str, list[str]]]] = []

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        parsed = urlsplit(url)
        params = parse_qs(query)
        timestamp = headers.get("X-BAPI-TIMESTAMP", "")
        window = headers.get("X-BAPI-RECV-WINDOW", "")
        expected_hmac = hmac.new(_SECRET, (timestamp + _KEY + window + query).encode(), hashlib.sha256).hexdigest()
        if (
            parsed.scheme != "https"
            or parsed.netloc != "api.bybit.com"
            or parsed.query
            or not 0 < timeout_seconds <= 5
            or not timestamp.isascii()
            or not timestamp.isdigit()
            or abs(int(timestamp) - (_NOW if self.fixed_clock else time.time_ns() // 1_000_000))
            > (0 if self.fixed_clock else 5_000)
            or window != "5000"
            or headers.get("X-BAPI-API-KEY") != _KEY
            or not hmac.compare_digest(headers.get("X-BAPI-SIGN", ""), expected_hmac)
        ):
            raise AssertionError("Mainnet fixture received an invalid signed read")
        self.calls.append((parsed.path, params))
        result = self._result(parsed.path, params)
        return json.dumps({"retCode": 0, "result": result}).encode()

    def _result(self, path: str, params: Mapping[str, list[str]]) -> dict[str, object]:
        if path == "/v5/user/query-api":
            return {
                "apiKey": _KEY,
                "secret": "",
                "userID": 81234567,
                "parentUid": "81230000",
                "isMaster": False,
                "readOnly": 0,
                "uta": 1,
                "unified": 0,
                "expiredAt": "1970-01-01T00:00:00Z",
                "ips": ["203.0.113.8"],
                "permissions": {"ContractTrade": ["Order", "Position"], "Wallet": [], "Other": []},
                **self.key_overrides,
            }
        if path == "/v5/account/info":
            return {"unifiedMarginStatus": 5, "marginMode": "REGULAR_MARGIN", "spotHedgingStatus": "OFF"}
        if path == "/v5/account/wallet-balance":
            return {
                "list": [
                    {
                        "accountType": "UNIFIED",
                        "totalEquity": "25",
                        "totalAvailableBalance": self.available,
                        "coin": [
                            {
                                "coin": "USDT",
                                "equity": "25",
                                "walletBalance": "25",
                                "unrealisedPnl": "0",
                                "cumRealisedPnl": "0.125",
                                "usdValue": "25",
                                "bonus": "0",
                                "locked": "0",
                                "borrowAmount": "0",
                                "spotBorrow": "0",
                                "marginCollateral": True,
                                "collateralSwitch": True,
                            }
                        ],
                    }
                ]
            }
        category = params.get("category", [""])[0]
        if path == "/v5/market/instruments-info":
            return {
                "category": category,
                "list": [
                    {
                        "symbol": params["symbol"][0],
                        "settleCoin": "USDT",
                        "contractType": "LinearPerpetual",
                        "status": self.instrument_status,
                        "priceFilter": {"tickSize": "0.1"},
                        "lotSizeFilter": {
                            "qtyStep": "0.001",
                            "minOrderQty": "0.001",
                            "maxOrderQty": "5",
                            "minNotionalValue": "5",
                        },
                    }
                ],
            }
        if path not in ("/v5/order/realtime", "/v5/position/list"):
            raise AssertionError("unexpected Mainnet fixture route")
        if params.get("settleCoin") != ["USDT"]:
            return {"category": category, "list": []}
        if self.bad_category:
            return {"category": "spot", "list": []}
        if path == "/v5/position/list":
            return {
                "category": "linear",
                "list": [
                    {
                        "symbol": "ETHUSDT" if self.foreign_position else "BTCUSDT",
                        "side": "Buy",
                        "size": "0.001",
                        "avgPrice": "50000",
                        "updatedTime": str(_NOW),
                        "positionIdx": 0,
                    }
                ],
            }
        second_page = params.get("cursor") == ["working/2"]
        return {
            "category": "linear",
            "nextPageCursor": "" if second_page else "working/2",
            "list": [
                {
                    "symbol": "BTCUSDT",
                    "orderId": "fixture-second" if second_page else "fixture-first",
                    "orderLinkId": "",
                    "updatedTime": str(_NOW),
                    "cumExecQty": "0",
                    "qty": "0.001",
                    "orderStatus": "New",
                    "side": "Sell",
                    "reduceOnly": True,
                }
            ],
        }


def _reader(transport: FixtureTransport, endpoint: BybitRestEndpoint = _ENDPOINT) -> BybitSignedReader:
    credential = ProfileCredential(_PROFILE.profile_ref, BybitCredential(_KEY, _SECRET))
    return BybitSignedReader(endpoint, credential, transport, lambda: _NOW, 5)


@pytest.mark.parametrize("key_overrides", [{}, {"permissions": _UNIFIED_CONTRACT_SCOPES}], ids=["contract", "unified"])
def test_mainnet_preflight_returns_fresh_scoped_account_and_rules_without_authority(
    key_overrides: Mapping[str, object],
) -> None:
    transport = FixtureTransport(key_overrides=key_overrides)
    evidence = run_mainnet_preflight(_PROFILE, _reader(transport), ("BTCUSDT",))
    assert evidence.status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
    assert evidence.order_submission_allowed is False and evidence.ip_bound is True
    assert (evidence.positions, evidence.open_orders, evidence.available_margin_usdt) == (1, 2, "24")
    assert [row.symbol for row in evidence.instrument_rules] == ["BTCUSDT"]
    assert (
        "/v5/order/realtime",
        {"category": ["linear"], "settleCoin": ["USDT"], "openOnly": ["0"], "cursor": ["working/2"]},
    ) in transport.calls


def test_mainnet_private_stream_rechecks_the_signed_unified_key_scope() -> None:
    transport = FixtureTransport(key_overrides={"permissions": _UNIFIED_CONTRACT_SCOPES})
    credential = BybitCredential(_KEY, _SECRET)
    resolver = ProfileCredential(_PROFILE.profile_ref, credential)
    reader = BybitMainnetReconciliationReader(resolver, transport, lambda: _NOW)
    assert reader.verified_stream_credential(_PROFILE) is credential

    transport.key_overrides = {"permissions": {**_UNIFIED_CONTRACT_SCOPES, "Wallet": ["AccountTransfer"]}}
    with pytest.raises(ProviderUnavailable, match="mainnet_key_scope_denied"):
        reader.verified_stream_credential(_PROFILE)


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"permissions": {"ContractTrade": ["Order"], "Wallet": ["Withdraw"]}}, "permissions_unknown_or_excessive"),
        (
            {"permissions": {"ContractTrade": ["Order"], "Wallet": ["SubMemberTransfer"]}},
            "permissions_unknown_or_excessive",
        ),
        ({"permissions": {"ContractTrade": ["Order"], "Wallet": {}}}, "permission_evidence_invalid"),
        (
            {"permissions": {**_UNIFIED_CONTRACT_SCOPES, "Wallet": ["AccountTransfer"], "Other": ["NewScope"]}},
            "permissions_unknown_or_excessive",
        ),
        (
            {"permissions": {**_UNIFIED_CONTRACT_SCOPES, "Spot": ["SpotTrade"]}},
            "permissions_unknown_or_excessive",
        ),
        (
            {"permissions": {**_UNIFIED_CONTRACT_SCOPES, "Derivatives": ["DerivativesTrade", "Other"]}},
            "permissions_unknown_or_excessive",
        ),
        (
            {"permissions": {**_UNIFIED_CONTRACT_SCOPES, "Derivatives": ["DerivativesTrade", "DerivativesTrade"]}},
            "permissions_unknown_or_excessive",
        ),
        (
            {"permissions": {**_UNIFIED_CONTRACT_SCOPES, "ContractTrade": ["Order"]}},
            "permissions_unknown_or_excessive",
        ),
        ({"permissions": _UNIFIED_CONTRACT_SCOPES, "uta": 0}, "account_type_unsupported"),
        ({"permissions": _UNIFIED_CONTRACT_SCOPES, "readOnly": 1}, "trading_permission_missing"),
        ({"permissions": _UNIFIED_CONTRACT_SCOPES, "userID": 81234568}, "identity_mismatch"),
        ({"userID": 81234568}, "identity_mismatch"),
        ({"apiKey": "mismatched-fixture"}, "key_identity_mismatch"),
        ({"isMaster": True}, "account_type_unsupported"),
        ({"expiredAt": _NOW}, "key_expired"),
    ],
)
def test_invalid_key_scope_stops_before_account_reads(overrides: Mapping[str, object], reason: str) -> None:
    transport = FixtureTransport(key_overrides=overrides)
    evidence = run_mainnet_preflight(_PROFILE, _reader(transport), ("BTCUSDT",))
    assert evidence.status is PreflightStatus.DENIED and reason in evidence.reason_codes
    assert evidence.order_submission_allowed is False
    assert [path for path, _query in transport.calls] == ["/v5/user/query-api"]


def test_mainnet_does_not_assume_wildcard_ip_is_an_expiry_exemption() -> None:
    transport = FixtureTransport(key_overrides={"ips": ["*"]})
    invalid = run_mainnet_preflight(_PROFILE, _reader(transport), ("BTCUSDT",))
    assert invalid.status is PreflightStatus.UNAVAILABLE
    transport = FixtureTransport(key_overrides={"ips": ["*"], "expiredAt": _NOW + 60_000})
    valid = run_mainnet_preflight(_PROFILE, _reader(transport), ("BTCUSDT",))
    assert valid.status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION and valid.ip_bound is False


@pytest.mark.parametrize(
    ("transport", "status", "reason"),
    [
        (FixtureTransport(available="0"), PreflightStatus.DENIED, "insufficient_available_margin"),
        (FixtureTransport(foreign_position=True), PreflightStatus.DENIED, "exposure_outside_instrument_scope"),
        (FixtureTransport(instrument_status="PreLaunch"), PreflightStatus.UNAVAILABLE, "instrument_rules_unavailable"),
        (FixtureTransport(bad_category=True), PreflightStatus.UNAVAILABLE, "account_reports_unavailable"),
    ],
)
def test_mainnet_accounts_require_current_eligible_evidence(
    transport: FixtureTransport, status: PreflightStatus, reason: str
) -> None:
    evidence = run_mainnet_preflight(_PROFILE, _reader(transport), ("BTCUSDT",))
    assert evidence.status is status and reason in evidence.reason_codes
    assert evidence.verified_for_protection is (reason == "insufficient_available_margin")
    assert evidence.order_submission_allowed is False


def test_mainnet_refuses_cross_environment_snapshots_before_any_request() -> None:
    transport = FixtureTransport()
    for result in (
        run_mainnet_preflight(replace(_PROFILE, environment="testnet"), _reader(transport), ("BTCUSDT",)),
        run_mainnet_preflight(_PROFILE, _reader(transport, BybitRestEndpoint.TESTNET), ("BTCUSDT",)),
        run_mainnet_preflight(_PROFILE, _reader(transport), ("BTCUSDT", "BTCUSDT")),
    ):
        assert result.status is not PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
    assert transport.calls == []
    http = UrllibReadTransport(endpoint=_ENDPOINT)
    with pytest.raises(ProviderUnavailable, match="endpoint_denied"):
        http.get("https://api-testnet.bybit.com/v5/user/query-api", "", {}, 1)
    with pytest.raises(ProviderUnavailable, match="path_denied"):
        http.get("https://api.bybit.com/v5/order/create", "", {}, 1)


@pytest.mark.parametrize("frame,exit_code", [(_FRAME, 0), (_SECRETS, 1), ({**_FRAME, "profile_ref": "other"}, 1)])
def test_mainnet_operator_entry_uses_one_inherited_scope_and_redacts_identity(
    frame: dict[str, str], exit_code: int
) -> None:
    reader, writer = os.pipe()
    try:
        try:
            os.write(writer, json.dumps(frame).encode())
        finally:
            os.close(writer)
        result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--profile-ref",
                _PROFILE.profile_ref,
                "--expected-uid",
                _PROFILE.expected_uid,
                "--expected-parent-uid",
                _PROFILE.expected_parent_uid or "",
                "--credentials-fd",
                str(reader),
                "--symbol",
                "BTCUSDT",
            ],
            pass_fds=(reader,),
            env={"PATH": os.environ["PATH"]},
            capture_output=True,
            timeout=8,
            check=False,
        )
    finally:
        os.close(reader)
    for secret in (_KEY.encode(), _SECRET, _PROFILE.expected_uid.encode()):
        if secret in result.stdout or secret in result.stderr:
            pytest.fail("Mainnet operator output disclosed private data", pytrace=False)
    assert not result.stderr
    assert result.returncode == exit_code
    report = json.loads(result.stdout)
    assert report["order_submission_allowed"] is False
    assert report["status"] == ("eligible_for_reconciliation" if exit_code == 0 else "denied")


if __name__ == "__main__":
    main(transport=FixtureTransport(), clock_ms=lambda: _NOW)
