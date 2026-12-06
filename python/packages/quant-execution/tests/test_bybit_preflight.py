"""Fixture-only preflight acceptance: named reads, fixed endpoint, sanitized status."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from inspect import signature

import pytest
from quant_execution.bybit_http_provider import BybitAccountReader
from quant_execution.bybit_preflight import (
    PreflightEvidence,
    PreflightStatus,
    ProfileBinding,
    ProviderUnavailable,
    require_testnet_trade_key,
    run_testnet_preflight,
)

NOW = 1_800_000_000_000
PROFILE = ProfileBinding("test-profile", "81234567", "81230000", "testnet", "linear", "https://api-testnet.bybit.com")


@dataclass
class FixtureProvider:
    operations: list[str] = field(default_factory=list)
    account: Mapping[str, object] | None = None
    wallet: Mapping[str, object] | None = None
    instrument: Mapping[str, object] | None = None
    reports: Mapping[str, object] | None = None
    error: Exception | None = None

    def _return(self, operation: str, value: Mapping[str, object] | None) -> Mapping[str, object]:
        self.operations.append(operation)
        if self.error is not None:
            raise self.error
        if value is None:
            raise RuntimeError("fixture missing")
        return value

    def get_api_key_evidence(self, profile: ProfileBinding, timeout_seconds: float) -> Mapping[str, object]:
        assert profile.endpoint == "https://api-testnet.bybit.com"
        assert timeout_seconds == 5.0
        return self._return("GET /v5/user/query-api", self.account)

    def get_wallet_evidence(
        self, profile: ProfileBinding, account_type: str, timeout_seconds: float
    ) -> Mapping[str, object]:
        assert account_type == "UNIFIED"
        return self._return("GET /v5/account/wallet-balance", self.wallet)

    def get_linear_instrument_evidence(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> Mapping[str, object]:
        assert symbol == "BTCUSDT"
        return self._return("GET /v5/market/instruments-info", self.instrument)

    def get_initial_report_coverage(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> Mapping[str, object]:
        assert symbol == "BTCUSDT"
        return self._return("GET /v5/order/realtime + /v5/position/list + /v5/execution/list", self.reports)


def _provider() -> FixtureProvider:
    return FixtureProvider(
        account={
            "user_id": "81234567",
            "parent_uid": "81230000",
            "is_master": False,
            "read_only": False,
            "unified": True,
            "expires_at_ms": NOW + 86_400_000,
            "ip_bindings": ["203.0.113.4"],
            "permissions": ["read", "linear_trade"],
        },
        wallet={
            "observed_at_ms": NOW,
            "account_type": "UNIFIED",
            "total_equity_usdt": "0",
            "available_margin_usdt": "0",
        },
        instrument={
            "symbol": "BTCUSDT",
            "observed_at_ms": NOW,
            "tick_size": "0.1",
            "quantity_step": "0.001",
            "minimum_quantity": "0.001",
            "minimum_notional_usdt": "5",
        },
        reports={
            "symbol": "BTCUSDT",
            "observed_at_ms": NOW,
            "orders_complete": True,
            "positions_complete": True,
            "executions_complete": True,
            "pagination_complete": True,
            "skipped_symbols": [],
        },
    )


def test_eligible_means_reconciliation_only_and_zero_funds_are_visible() -> None:
    provider = _provider()
    result = run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW)

    assert result.status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
    assert result.funds_observed_positive is False
    assert result.order_submission_allowed is False
    assert result.total_equity_usdt == "0"
    assert all(operation.startswith("GET ") for operation in provider.operations)
    assert "ready_to_trade" not in result.__dict__


def test_identity_permission_staleness_and_report_gaps_deny() -> None:
    provider = _provider()
    assert run_testnet_preflight(
        ProfileBinding("test-profile", "999999999", "81230000", "testnet", "linear", PROFILE.endpoint),
        provider,
        "BTCUSDT",
        NOW,
    ).reason_codes == ("identity_mismatch",)

    for permission in ("withdraw", "transfer", "unknown:spottrade"):
        provider = _provider()
        provider.account = {**provider.account, "permissions": ["read", permission]} if provider.account else None
        assert (
            "permissions_unknown_or_excessive" in run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW).reason_codes
        )

    provider = _provider()
    provider.wallet = {**provider.wallet, "observed_at_ms": NOW - 30_001} if provider.wallet else None
    assert "source_stale_or_future" in run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW).reason_codes

    provider = _provider()
    provider.reports = {**provider.reports, "pagination_complete": False} if provider.reports else None
    assert "reports_incomplete" in run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW).reason_codes


@pytest.mark.parametrize(
    ("elapsed", "wallet_offset", "report_offset", "expiry_offset", "reasons"),
    [
        (6_001, 1, 6_001, 60_000, ()),
        (6_001, 1, 11_002, 60_000, ("source_stale_or_future",)),
        (6_001, -24_000, 6_001, 60_000, ("source_stale_or_future",)),
        (30_001, 30_000, 30_001, 60_000, ("source_stale_or_future",)),
        (-1, 0, 0, 60_000, ("source_stale_or_future",)),
        (6_001, 1, 6_001, 6_000, ("key_expired",)),
    ],
)
def test_trusted_clock_validates_freshness_at_the_end_of_collection(
    elapsed: int, wallet_offset: int, report_offset: int, expiry_offset: int, reasons: tuple[str, ...]
) -> None:
    provider = _provider()
    assert provider.wallet is not None and provider.instrument is not None and provider.reports is not None
    assert provider.account is not None
    provider.wallet = {**provider.wallet, "observed_at_ms": NOW + wallet_offset}
    provider.instrument = {**provider.instrument, "observed_at_ms": NOW + max(0, elapsed - 1)}
    provider.reports = {**provider.reports, "observed_at_ms": NOW + report_offset}
    provider.account = {**provider.account, "expires_at_ms": NOW + expiry_offset}
    ticks = iter((NOW, NOW + elapsed))
    receipt = run_testnet_preflight(PROFILE, provider, "BTCUSDT", lambda: next(ticks))
    assert receipt.reason_codes == reasons
    assert receipt.status is (PreflightStatus.DENIED if reasons else PreflightStatus.ELIGIBLE_FOR_RECONCILIATION)
    assert receipt.order_submission_allowed is False


def test_parent_identity_is_checked_when_a_trusted_binding_is_available() -> None:
    provider = _provider()
    selected_subaccount_only = ProfileBinding("test-profile", "81234567", None, "testnet", "linear", PROFILE.endpoint)
    assert run_testnet_preflight(selected_subaccount_only, provider, "BTCUSDT", NOW).status is (
        PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
    )

    provider = _provider()
    wrong_parent = ProfileBinding("test-profile", "81234567", "99999999", "testnet", "linear", PROFILE.endpoint)
    assert run_testnet_preflight(wrong_parent, provider, "BTCUSDT", NOW).reason_codes == ("identity_mismatch",)


def test_expired_or_read_only_keys_are_denied() -> None:
    for changes, expected_reason in (
        ({"read_only": True}, "trading_permission_missing"),
        ({"expires_at_ms": NOW}, "key_expired"),
    ):
        provider = _provider()
        assert provider.account is not None
        provider.account = {**provider.account, **changes}
        result = run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW)
        assert result.status is PreflightStatus.DENIED
        assert expected_reason in result.reason_codes


def test_unbound_key_requires_the_same_limited_permissions_for_preflight_and_protection() -> None:
    provider = _provider()
    assert provider.account is not None and provider.wallet is not None
    unbound_account = {**provider.account, "ip_bindings": []}
    provider.account = unbound_account
    provider.wallet = {**provider.wallet, "total_equity_usdt": "20", "available_margin_usdt": "20"}
    result = run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW)
    assert result.status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
    assert result.funds_observed_positive is True
    assert result.order_submission_allowed is False
    require_testnet_trade_key(PROFILE, provider, NOW)

    for permission in ("transfer", "withdraw", "unknown:spottrade"):
        provider.account = {**unbound_account, "permissions": ["read", "linear_trade", permission]}
        assert run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW).reason_codes == (
            "permissions_unknown_or_excessive",
        )
        with pytest.raises(ProviderUnavailable, match="testnet_trade_key_denied"):
            require_testnet_trade_key(PROFILE, provider, NOW)


def _oauth_key() -> dict[str, object]:
    return {
        "userID": "81234567",
        "parentUid": "81230000",
        "isMaster": False,
        "readOnly": 0,
        "uta": 1,
        "expiredAt": NOW + 86_400_000,
        "ips": [],
        "type": 1,
        "permissions": {
            "ContractTrade": ["Order", "Position"],
            "Wallet": ["AccountTransfer", "SubMemberTransferList"],
            "Spot": ["SpotTrade"],
            "Options": ["OptionsTrade"],
            "Derivatives": ["DerivativesTrade"],
            "Exchange": ["ExchangeHistory"],
            "Earn": ["Earn"],
            "Compliance": [],
        },
    }


def test_oauth_scope_requires_an_explicit_testnet_binding() -> None:
    provider = _provider()
    provider.account = BybitAccountReader.key_evidence(_oauth_key())
    assert run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW).reason_codes == (
        "permissions_unknown_or_excessive",
    )
    approved = replace(PROFILE, accept_testnet_oauth_scopes=True)
    result = run_testnet_preflight(approved, provider, "BTCUSDT", NOW)
    assert result.status == PreflightStatus.ELIGIBLE_FOR_RECONCILIATION
    assert result.order_submission_allowed is False
    require_testnet_trade_key(approved, provider, NOW)
    for environment in ("demo", "mainnet"):
        with pytest.raises(ValueError, match="invalid Testnet OAuth"):
            replace(approved, environment=environment)


def test_derivatives_group_alone_never_grants_testnet_trade() -> None:
    provider = _provider()
    provider.account = BybitAccountReader.key_evidence(
        {
            "userID": "81234567",
            "parentUid": "81230000",
            "isMaster": False,
            "readOnly": 0,
            "uta": 1,
            "expiredAt": NOW + 86_400_000,
            "ips": [],
            "permissions": {"ContractTrade": [], "Derivatives": ["DerivativesTrade"]},
        }
    )
    projected_permissions = provider.account["permissions"]
    assert isinstance(projected_permissions, list)
    assert "linear_trade" not in projected_permissions
    result = run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW)
    assert result.status is PreflightStatus.DENIED
    assert result.reason_codes == ("permissions_unknown_or_excessive",)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("permissions", {"ContractTrade": ["Order", "Position"], "Wallet": ["Withdraw"]}),
        ("permissions", {"ContractTrade": ["Order", "Position"], "Wallet": ["NewTransfer"]}),
        ("permissions", {"ContractTrade": ["Order", "Position"], "NewProduct": ["NewTrade"]}),
        ("permissions", {"ContractTrade": ["Order"], "Wallet": ["AccountTransfer"]}),
        ("isMaster", True),
        ("parentUid", "0"),
        ("userID", "81234568"),
        ("readOnly", 1),
        ("expiredAt", NOW - 1),
    ],
)
def test_oauth_scope_keeps_permissions_and_identity_fail_closed(field: str, value: object) -> None:
    provider = _provider()
    provider.account = BybitAccountReader.key_evidence(_oauth_key() | {field: value})
    approved = replace(PROFILE, accept_testnet_oauth_scopes=True)
    assert run_testnet_preflight(approved, provider, "BTCUSDT", NOW).status == PreflightStatus.DENIED
    with pytest.raises(ProviderUnavailable, match="testnet_trade_key_denied"):
        require_testnet_trade_key(approved, provider, NOW)


def test_order_submission_is_not_a_caller_selectable_result() -> None:
    assert "order_submission_allowed" not in signature(PreflightEvidence).parameters


def test_provider_failure_is_sanitized_and_invalid_profile_does_not_call_provider() -> None:
    provider = _provider()
    provider.error = ProviderUnavailable("secret URL and credentials")
    result = run_testnet_preflight(PROFILE, provider, "BTCUSDT", NOW)
    assert result.status is PreflightStatus.UNAVAILABLE
    assert result.reason_codes == ("provider_read_failed",)
    assert "secret" not in repr(result)

    provider = _provider()
    invalid = ProfileBinding("bad-profile", "81234567", "81230000", "mainnet", "spot", "https://api.bybit.com")
    result = run_testnet_preflight(invalid, provider, "BTCUSDT", NOW)
    assert result.status is PreflightStatus.DENIED
    assert provider.operations == []


@pytest.mark.parametrize("symbol", ["", "BTC USDT", "BTC/USDT"])
def test_symbol_is_strict_and_never_becomes_a_provider_path(symbol: str) -> None:
    provider = _provider()
    result = run_testnet_preflight(PROFILE, provider, symbol, NOW)
    assert result.status is PreflightStatus.DENIED
    assert provider.operations == []
