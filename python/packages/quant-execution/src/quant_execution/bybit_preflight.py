"""Fail-closed read-only Testnet evidence collection; never order readiness."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from .bybit_projection import AccountKeyEvidence, InstrumentEvidence, ProjectionError, ReportCoverage, WalletEvidence


class PreflightStatus(StrEnum):
    DENIED = "denied"
    UNAVAILABLE = "unavailable"
    ELIGIBLE_FOR_RECONCILIATION = "eligible_for_reconciliation"


class ProviderUnavailable(RuntimeError):
    """Trusted read provider reports a fixed timeout/transport failure."""


class BybitRestEndpoint(StrEnum):
    DEMO = "https://api-demo.bybit.com"
    TESTNET = "https://api-testnet.bybit.com"
    MAINNET = "https://api.bybit.com"

    def matches(self, profile: ProfileBinding) -> bool:
        return (
            profile.environment == self.name.lower() and profile.category == "linear" and profile.endpoint == self.value
        )


@dataclass(frozen=True)
class ProfileBinding:
    """Minimal trusted profile projection; secret and credential objects are excluded."""

    profile_ref: str
    expected_uid: str
    expected_parent_uid: str | None
    environment: str
    category: str
    endpoint: str
    accept_testnet_oauth_scopes: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.profile_ref, str) or _PROFILE_REF.fullmatch(self.profile_ref) is None:
            raise ValueError("invalid profile reference")
        if not isinstance(self.expected_uid, str) or not self.expected_uid.isdigit():
            raise ValueError("invalid expected uid")
        if self.expected_parent_uid is not None and (
            not isinstance(self.expected_parent_uid, str) or not self.expected_parent_uid.isdigit()
        ):
            raise ValueError("invalid expected parent uid")
        if type(self.accept_testnet_oauth_scopes) is not bool or (
            self.accept_testnet_oauth_scopes and not BybitRestEndpoint.TESTNET.matches(self)
        ):
            raise ValueError("invalid Testnet OAuth scope approval")


class ReadOnlyTestnetProvider(Protocol):
    """Provider exposes named GET-only reads rather than a generic request/client."""

    def get_api_key_evidence(self, profile: ProfileBinding, timeout_seconds: float) -> Mapping[str, object]: ...

    def get_wallet_evidence(
        self, profile: ProfileBinding, account_type: str, timeout_seconds: float
    ) -> Mapping[str, object]: ...

    def get_linear_instrument_evidence(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> Mapping[str, object]: ...

    def get_initial_report_coverage(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> Mapping[str, object]: ...


@dataclass(frozen=True)
class PreflightEvidence:
    status: PreflightStatus
    reason_codes: tuple[str, ...]
    profile_ref: str
    environment: str
    category: str
    total_equity_usdt: str | None = None
    available_margin_usdt: str | None = None
    funds_observed_positive: bool | None = None
    instrument: InstrumentEvidence | None = None
    order_submission_allowed: bool = field(default=False, init=False)


_ALLOWED_PERMISSIONS = frozenset({"read", "linear_trade"})
_PROFILE_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}\Z")
_MAX_AGE_MS = 30_000
_FUTURE_SKEW_MS = 5_000
_TIMEOUT_SECONDS = 5.0


def run_testnet_preflight(
    profile: ProfileBinding,
    provider: ReadOnlyTestnetProvider,
    symbol: str,
    now_ms: int | Callable[[], int],
) -> PreflightEvidence:
    """Gather fixed Testnet reads with a live clock or a fixed replay timestamp."""
    return _run_entry_preflight(BybitRestEndpoint.TESTNET, profile, provider, symbol, now_ms)


def run_demo_preflight(
    profile: ProfileBinding, provider: ReadOnlyTestnetProvider, symbol: str, now_ms: int | Callable[[], int]
) -> PreflightEvidence:
    """Check one independently matched Demo account and instrument."""
    return _run_entry_preflight(BybitRestEndpoint.DEMO, profile, provider, symbol, now_ms)


def _run_entry_preflight(
    endpoint: BybitRestEndpoint,
    profile: ProfileBinding,
    provider: ReadOnlyTestnetProvider,
    symbol: str,
    now_ms: int | Callable[[], int],
) -> PreflightEvidence:
    environment = endpoint.name.lower()

    if (
        not endpoint.matches(profile)
        or not isinstance(profile.profile_ref, str)
        or _PROFILE_REF.fullmatch(profile.profile_ref) is None
        or not isinstance(profile.expected_uid, str)
        or not profile.expected_uid.isdigit()
        or not isinstance(symbol, str)
        or not symbol.isalnum()
    ):
        return _result(profile, PreflightStatus.DENIED, "profile_or_request_invalid", environment)

    try:
        started_ms = now_ms() if callable(now_ms) else now_ms
        if type(started_ms) is not int or started_ms <= 0:
            return _result(profile, PreflightStatus.DENIED, "profile_or_request_invalid", environment)
        account = AccountKeyEvidence.parse(provider.get_api_key_evidence(profile, _TIMEOUT_SECONDS))
        wallet = WalletEvidence.parse(provider.get_wallet_evidence(profile, "UNIFIED", _TIMEOUT_SECONDS))
        instrument = InstrumentEvidence.parse(
            provider.get_linear_instrument_evidence(profile, symbol, _TIMEOUT_SECONDS), symbol
        )
        reports = ReportCoverage.parse(provider.get_initial_report_coverage(profile, symbol, _TIMEOUT_SECONDS), symbol)
        completed_ms = now_ms() if callable(now_ms) else now_ms
    except ProjectionError as error:
        return _result(profile, PreflightStatus.DENIED, error.code, environment)
    except Exception:  # noqa: BLE001 -- sanitize all untrusted transport/provider failures.
        # Do not leak provider exception text, request URLs, or payloads.
        return _result(profile, PreflightStatus.UNAVAILABLE, "provider_read_failed", environment)

    if type(completed_ms) is not int or completed_ms < started_ms:
        return _result(profile, PreflightStatus.DENIED, "source_stale_or_future", environment)
    reasons = trade_key_reasons(profile, account, completed_ms)
    if completed_ms - started_ms > _MAX_AGE_MS or any(
        not -_FUTURE_SKEW_MS <= completed_ms - observed_at <= _MAX_AGE_MS
        for observed_at in (wallet.observed_at_ms, instrument.observed_at_ms, reports.observed_at_ms)
    ):
        reasons.append("source_stale_or_future")
    if (
        not all(
            (
                reports.orders_complete,
                reports.positions_complete,
                reports.executions_complete,
                reports.pagination_complete,
            )
        )
        or reports.skipped_symbols
    ):
        reasons.append("reports_incomplete")

    if reasons:
        return PreflightEvidence(
            PreflightStatus.DENIED,
            tuple(sorted(set(reasons))),
            profile.profile_ref,
            environment,
            "linear",
            str(wallet.total_equity_usdt),
            str(wallet.available_margin_usdt),
            wallet.total_equity_usdt > 0 and wallet.available_margin_usdt > 0,
            instrument,
        )

    return PreflightEvidence(
        PreflightStatus.ELIGIBLE_FOR_RECONCILIATION,
        (),
        profile.profile_ref,
        environment,
        "linear",
        str(wallet.total_equity_usdt),
        str(wallet.available_margin_usdt),
        wallet.total_equity_usdt > 0 and wallet.available_margin_usdt > 0,
        instrument,
    )


def _result(profile: ProfileBinding, status: PreflightStatus, reason: str, environment: str) -> PreflightEvidence:
    profile_ref = (
        profile.profile_ref
        if isinstance(profile.profile_ref, str) and _PROFILE_REF.fullmatch(profile.profile_ref)
        else "invalid"
    )
    return PreflightEvidence(status, (reason,), profile_ref, environment, "linear")


def require_testnet_trade_key(profile: ProfileBinding, provider: ReadOnlyTestnetProvider, now_ms: int) -> None:
    """Require the scoped key permissions shared by Testnet submit and cancel."""
    if not BybitRestEndpoint.TESTNET.matches(profile):
        raise ProviderUnavailable("testnet_trade_profile_denied")
    try:
        account = AccountKeyEvidence.parse(provider.get_api_key_evidence(profile, _TIMEOUT_SECONDS))
    except ProjectionError:
        raise ProviderUnavailable("testnet_trade_key_evidence_invalid") from None
    if trade_key_reasons(profile, account, now_ms):
        raise ProviderUnavailable("testnet_trade_key_denied")


def trade_key_reasons(profile: ProfileBinding, account: AccountKeyEvidence, now_ms: int) -> list[str]:
    reasons: list[str] = []
    if account.user_id != profile.expected_uid or (
        profile.expected_parent_uid is not None and account.parent_uid != profile.expected_parent_uid
    ):
        reasons.append("identity_mismatch")
    if (account.is_master and profile.environment != "demo") or not account.unified:
        reasons.append("account_type_unsupported")
    if account.read_only:
        reasons.append("trading_permission_missing")
    oauth_scopes_accepted = (
        profile.accept_testnet_oauth_scopes
        and BybitRestEndpoint.TESTNET.matches(profile)
        and account.fixed_oauth_scopes
        and account.parent_uid is not None
        and bool(account.parent_uid.strip("0"))
        and account.parent_uid != account.user_id
        and _ALLOWED_PERMISSIONS <= account.permissions
        and "withdraw" not in account.permissions
    )
    if account.permissions != _ALLOWED_PERMISSIONS and not oauth_scopes_accepted:
        reasons.append("permissions_unknown_or_excessive")
    if account.expires_at_ms is not None and account.expires_at_ms <= now_ms:
        reasons.append("key_expired")
    return reasons
