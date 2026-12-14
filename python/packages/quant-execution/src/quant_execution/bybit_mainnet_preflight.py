"""Inspect one Mainnet account before starting independently authorized execution."""

import re
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field
from hmac import compare_digest
from time import monotonic
from typing import Literal

from .bybit_http_provider import BybitAccountReader, BybitReconciliationReader
from .bybit_preflight import BybitRestEndpoint, PreflightStatus, ProfileBinding, ProviderUnavailable, trade_key_reasons
from .bybit_projection import AccountKeyEvidence, InstrumentEvidence, ProjectionError, WalletEvidence
from .bybit_read_transport import BybitCredential, BybitSignedReader, CredentialResolver, ReadTransport
from .bybit_report_reader import AccountReports, ReadResult, collect_account_reports
from .bybit_risk_reference import require_cross_account, verify_other_exposure

_SYMBOL = re.compile(r"[A-Z0-9]{1,24}USDT\Z")
_DEADLINE_SECONDS = 20.0
_BOOK_FRESHNESS_MS = 30_000


@dataclass(frozen=True)
class MainnetPreflight:
    status: PreflightStatus
    profile_ref: str
    reason_codes: tuple[str, ...] = ()
    checked_at_ms: int | None = None
    ip_bound: bool | None = None
    equity_usdt: str | None = None
    available_margin_usdt: str | None = None
    instrument_rules: tuple[InstrumentEvidence, ...] = ()
    open_orders: int | None = None
    positions: int | None = None
    environment: Literal["mainnet"] = field(default="mainnet", init=False)
    order_submission_allowed: Literal[False] = field(default=False, init=False)

    @property
    def verified_for_protection(self) -> bool:
        return self.status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION or (
            self.status is PreflightStatus.DENIED and self.reason_codes == ("insufficient_available_margin",)
        )


def _key_review(
    profile: ProfileBinding,
    raw_key: Mapping[str, object],
    credential: BybitCredential,
    now_ms: int,
) -> tuple[bool | None, tuple[str, ...]]:
    echo = raw_key.get("apiKey")
    if not isinstance(echo, str) or not echo.isascii() or not compare_digest(echo, credential.api_key):
        return None, ("key_identity_mismatch",)
    if type(raw_key.get("isMaster")) is not bool:
        return None, ("account_identity_unconfirmed",)
    permissions = raw_key.get("permissions")
    if not isinstance(permissions, Mapping) or any(
        not isinstance(group, list) or any(not isinstance(item, str) or not item.strip() for item in group)
        for group in permissions.values()
    ):
        return None, ("permission_evidence_invalid",)
    if not _mainnet_permission_groups(permissions):
        return None, ("permissions_unknown_or_excessive",)
    # The Unified-account API repeats its approved contract capability in a
    # separate Derivatives group. Keep that interpretation local to Mainnet
    # admission so Testnet and Demo continue to use their narrower projection.
    projected_key = dict(raw_key)
    projected_permissions = {group: values for group, values in permissions.items() if group != "Derivatives"}
    projected_key["permissions"] = projected_permissions
    account = AccountKeyEvidence.parse(BybitAccountReader.key_evidence(projected_key))
    return bool(account.ip_bindings), tuple(trade_key_reasons(profile, account, now_ms))


def _mainnet_permission_groups(permissions: Mapping[object, object]) -> bool:
    """Accept the exact Bybit Unified contract grant and no other active group."""
    required = {"Order", "Position"}
    for group, values in permissions.items():
        if not isinstance(group, str) or not isinstance(values, list):
            return False
        active = [item for item in values if item not in (None, "", [], {}) and item is not False and item != 0]
        if group == "ContractTrade":
            if set(active) != required or len(active) != len(required):
                return False
        elif group == "Derivatives":
            if active != ["DerivativesTrade"]:
                return False
        elif active:
            return False
    return True


class BybitMainnetReconciliationReader(BybitReconciliationReader):
    """Read Mainnet evidence only after the current signed key still matches its scope."""

    def __init__(
        self, resolver: CredentialResolver, transport: ReadTransport, clock_ms: Callable[[], int] | None = None
    ) -> None:
        super().__init__(BybitSignedReader(BybitRestEndpoint.MAINNET, resolver, transport, clock_ms, 5))

    def preflight(self, profile: ProfileBinding, symbols: tuple[str, ...]) -> MainnetPreflight:
        return run_mainnet_preflight(profile, self._signed, symbols)

    def _verify_identity(
        self, profile: ProfileBinding, identity: Mapping[str, object], _credential: BybitCredential
    ) -> None:
        _, reasons = _key_review(profile, identity, _credential, self._signed.now())
        if reasons:
            raise ProviderUnavailable("mainnet_key_scope_denied")

    def _collect_reports(self, read: ReadResult, expected_client_order_ids: Collection[str]) -> AccountReports:
        require_cross_account(read)
        verify_other_exposure(read)
        return super()._collect_reports(read, expected_client_order_ids)


def run_mainnet_preflight(
    profile: ProfileBinding, reader: BybitSignedReader, symbols: tuple[str, ...]
) -> MainnetPreflight:
    """Verify data needed for owner reconciliation through one credential and bounded read session."""
    denied = PreflightStatus.DENIED
    if (
        not BybitRestEndpoint.MAINNET.matches(profile)
        or not 1 <= len(symbols) <= 32
        or any(not isinstance(item, str) or _SYMBOL.fullmatch(item) is None for item in symbols)
        or len(set(symbols)) != len(symbols)
    ):
        return MainnetPreflight(denied, profile.profile_ref, ("profile_or_instrument_scope_invalid",))

    deadline = monotonic() + _DEADLINE_SECONDS
    stage = "account_identity_unavailable"
    try:
        credential = reader.resolve(profile)

        def read(path: str, query: Mapping[str, str]) -> Mapping[str, object]:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise ProviderUnavailable("preflight_read_deadline")
            result = reader.read(profile, path, query, credential=credential, timeout_seconds=remaining)
            if monotonic() >= deadline:
                raise ProviderUnavailable("preflight_read_deadline")
            category = query.get("category")
            if category is not None and result.get("category") != category:
                raise ProviderUnavailable("preflight_report_category_mismatch")
            return result

        ip_bound, key_reasons = _key_review(profile, read("/v5/user/query-api", {}), credential, reader.now())
        if key_reasons:
            return MainnetPreflight(denied, profile.profile_ref, key_reasons, ip_bound=ip_bound)

        stage = "account_scope_unavailable"
        require_cross_account(read)
        verify_other_exposure(read)
        stage = "account_reports_unavailable"
        reports = collect_account_reports(read, (), reader.now)
        snapshot_ms = int(str(reports.wallet["observed_at_ns"])) // 1_000_000
        wallet = WalletEvidence.parse(
            {
                "observed_at_ms": snapshot_ms,
                "account_type": reports.wallet["account_type"],
                "total_equity_usdt": reports.wallet.get("risk_equity_usdt"),
                "available_margin_usdt": reports.wallet.get("risk_available_margin_usdt"),
            }
        )
        reasons = []
        if wallet.total_equity_usdt <= 0 or wallet.available_margin_usdt <= 0:
            reasons.append("insufficient_available_margin")
        if any(row["symbol"] not in symbols for row in (*reports.positions, *reports.orders)):
            reasons.append("exposure_outside_instrument_scope")
        if len({row["venue_order_id"] for row in reports.orders}) != len(reports.orders):
            reasons.append("duplicate_open_order")

        stage = "instrument_rules_unavailable"
        rules = tuple(
            InstrumentEvidence.parse(
                BybitAccountReader.instrument_evidence(
                    read("/v5/market/instruments-info", {"category": "linear", "symbol": symbol}),
                    reader.now(),
                    require_active_usdt_perpetual=True,
                ),
                symbol,
            )
            for symbol in symbols
        )
        if any(
            rule.minimum_notional_usdt <= 0
            or rule.maximum_limit_quantity is None
            or rule.maximum_limit_quantity < rule.minimum_quantity
            for rule in rules
        ):
            reasons.append("instrument_rules_incomplete")
        observed_at = reader.now()
        timestamps = (wallet.observed_at_ms, *(rule.observed_at_ms for rule in rules))
        if any(not 0 <= observed_at - timestamp <= _BOOK_FRESHNESS_MS for timestamp in timestamps):
            reasons.append("preflight_evidence_stale")

        return MainnetPreflight(
            denied if reasons else PreflightStatus.ELIGIBLE_FOR_RECONCILIATION,
            profile.profile_ref,
            tuple(reasons),
            checked_at_ms=observed_at,
            ip_bound=ip_bound,
            equity_usdt=str(wallet.total_equity_usdt),
            available_margin_usdt=str(wallet.available_margin_usdt),
            instrument_rules=rules,
            open_orders=len(reports.orders),
            positions=len(reports.positions),
        )
    except ProjectionError:
        return MainnetPreflight(denied, profile.profile_ref, ("venue_evidence_invalid",))
    except Exception:  # noqa: BLE001 - signed provider diagnostics and credentials stay inside this boundary
        return MainnetPreflight(PreflightStatus.UNAVAILABLE, profile.profile_ref, (stage,))
