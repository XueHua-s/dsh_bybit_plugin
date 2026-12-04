"""Named V5 evidence reads and Testnet owner reconciliation."""

from __future__ import annotations

import time
from collections.abc import Callable, Collection, Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation

from quant_data.equity_history import EquityAnchor, EquitySample
from quant_data.reconciliation_contracts import ReconciliationEnvironment
from quant_data.reconciliation_events import NativeEventEvidence

from .bybit_klines import KLINE_PATH, ClosedKlines, closed_window_query, parse_closed_klines
from .bybit_oauth_scope import matches_reviewed_oauth_scopes
from .bybit_preflight import (
    BybitRestEndpoint,
    ProfileBinding,
    ProviderUnavailable,
    ReadOnlyTestnetProvider,
    trade_key_reasons,
)
from .bybit_projection import AccountKeyEvidence, ProjectionError
from .bybit_read_transport import (
    PUBLIC_FUNDING_HISTORY_PATH,
    PUBLIC_PAPER_ORDERBOOK_PATH,
    PUBLIC_PAPER_TICKERS_PATH,
    TESTNET_ENDPOINT,
    BybitCredential,
    BybitSignedReader,
    CredentialResolver,
    ReadTransport,
    UrllibReadTransport,
    _NoRedirect,
)
from .bybit_reconciliation import BybitReconciliationBatch
from .bybit_report_reader import AccountReports, ReadResult, collect_account_reports, parse_v5_result, report_rows
from .bybit_risk_reference import (
    MARK_HISTORY_PATH,
    RISK_LIMIT_PATH,
    CrossRiskReference,
    collect_position_exit_fee,
    collect_risk_reference,
    read_settled_funding,
    require_cross_account,
)
from .bybit_transaction_log import collect_equity_flow
from .bybit_venue_history import HistoryKind, VenuePage, read_venue_page
from .bybit_wallet import wallet_amounts

__all__ = [
    "PUBLIC_FUNDING_HISTORY_PATH",
    "PUBLIC_PAPER_ORDERBOOK_PATH",
    "PUBLIC_PAPER_TICKERS_PATH",
    "TESTNET_ENDPOINT",
    "BybitAccountReader",
    "BybitCredential",
    "BybitReadOnlyProvider",
    "BybitReconciliationReader",
    "CredentialResolver",
    "ReadTransport",
    "UrllibReadTransport",
    "_NoRedirect",
    "parse_v5_result",
]

_RECONCILIATION_DEADLINE_SECONDS = 20


def _decimal_text(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ProviderUnavailable("numeric_field_invalid")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ProviderUnavailable("numeric_field_invalid") from None
    if not parsed.is_finite() or parsed < 0 or parsed > Decimal("1e30"):
        raise ProviderUnavailable("numeric_field_invalid")
    return format(parsed, "f")


def _positive_int(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ProviderUnavailable("integer_field_invalid")
    try:
        result = int(value)
    except ValueError:
        raise ProviderUnavailable("integer_field_invalid") from None
    if result <= 0:
        raise ProviderUnavailable("integer_field_invalid")
    return result


def _timestamp_ms(value: object) -> int:
    """Normalize the API key expiry's epoch or timezone-aware ISO 8601 form."""
    if isinstance(value, int) and not isinstance(value, bool):
        return _positive_int(value)
    if isinstance(value, str) and value.isdigit():
        return _positive_int(value)
    if not isinstance(value, str):
        raise ProviderUnavailable("timestamp_field_invalid")
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            raise ValueError
        timestamp_ms = int(parsed.timestamp() * 1_000)
    except (ValueError, OverflowError):
        raise ProviderUnavailable("timestamp_field_invalid") from None
    if timestamp_ms <= 0:
        raise ProviderUnavailable("timestamp_field_invalid")
    return timestamp_ms


def _flag(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return value == 1
    raise ProviderUnavailable("boolean_field_invalid")


class BybitAccountReader(ReadOnlyTestnetProvider):
    """Project authenticated Bybit account and instrument evidence across fixed venues."""

    def __init__(self, reader: BybitSignedReader) -> None:
        self._signed = reader

    def get_api_key_evidence(self, profile: ProfileBinding, timeout_seconds: float) -> Mapping[str, object]:
        return self.key_evidence(self._signed.read(profile, "/v5/user/query-api", {}, timeout_seconds=timeout_seconds))

    @classmethod
    def key_evidence(cls, result: Mapping[str, object]) -> Mapping[str, object]:
        bindings = cls._ips(result.get("ips"))
        expiry = result.get("expiredAt")
        # The V5 IP-bound key example uses an epoch sentinel instead of a scheduled expiry.
        never_expires = bool(bindings) and expiry in ("1970-01-01T00:00:00Z", "1970-01-01T00:00:00.000Z")
        evidence: dict[str, object] = {
            "user_id": cls._digits(result.get("userID")),
            "parent_uid": cls._optional_digits(result.get("parentUID", result.get("parentUid"))),
            "is_master": _flag(result.get("isMaster", result.get("is_master", False))),
            "read_only": _flag(result.get("readOnly")),
            "unified": _flag(result.get("uta", result.get("unified"))),
            "expires_at_ms": None if never_expires else _timestamp_ms(expiry),
            "ip_bindings": bindings,
            "permissions": cls._permissions(result.get("permissions")),
        }
        if matches_reviewed_oauth_scopes(result):
            evidence["fixed_oauth_scopes"] = True
        return evidence

    def get_wallet_evidence(
        self, profile: ProfileBinding, account_type: str, timeout_seconds: float
    ) -> Mapping[str, object]:
        if account_type != "UNIFIED":
            raise ProviderUnavailable("account_type_denied")
        result = self._signed.read(
            profile, "/v5/account/wallet-balance", {"accountType": account_type}, timeout_seconds=timeout_seconds
        )
        rows = result.get("list")
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], Mapping):
            raise ProviderUnavailable("wallet_result_invalid")
        wallet = wallet_amounts(rows[0])
        if wallet.capital_usdt is None:
            raise ProviderUnavailable("wallet_usdt_valuation_unavailable")
        equity, available = wallet.capital_usdt
        return {
            "observed_at_ms": self._signed.now(),
            "account_type": account_type,
            "total_equity_usdt": equity,
            "available_margin_usdt": available,
        }

    def get_linear_instrument_evidence(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float, *, require_active: bool = False
    ) -> Mapping[str, object]:
        if not symbol.isalnum():
            raise ProviderUnavailable("symbol_invalid")
        result = self._signed.read(
            profile,
            "/v5/market/instruments-info",
            {"category": "linear", "symbol": symbol},
            timeout_seconds=timeout_seconds,
        )
        return self.instrument_evidence(result, self._signed.now(), require_active_usdt_perpetual=require_active)

    @staticmethod
    def instrument_evidence(
        result: Mapping[str, object], observed_at_ms: int, *, require_active_usdt_perpetual: bool = False
    ) -> Mapping[str, object]:
        rows = result.get("list")
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], Mapping):
            raise ProviderUnavailable("instrument_result_invalid")
        row = rows[0]
        if require_active_usdt_perpetual and (
            result.get("category") != "linear"
            or row.get("contractType") != "LinearPerpetual"
            or row.get("settleCoin") != "USDT"
            or row.get("status") != "Trading"
        ):
            raise ProviderUnavailable("instrument_scope_unsupported")
        price_filter = row.get("priceFilter")
        lot_filter = row.get("lotSizeFilter")
        if not isinstance(price_filter, Mapping) or not isinstance(lot_filter, Mapping):
            raise ProviderUnavailable("instrument_rules_missing")
        evidence = {
            "symbol": row.get("symbol"),
            "observed_at_ms": observed_at_ms,
            "tick_size": _decimal_text(price_filter.get("tickSize")),
            "quantity_step": _decimal_text(lot_filter.get("qtyStep")),
            "minimum_quantity": _decimal_text(lot_filter.get("minOrderQty")),
            "minimum_notional_usdt": _decimal_text(lot_filter.get("minNotionalValue", "0")),
        }
        if "maxOrderQty" in lot_filter:
            evidence["maximum_limit_quantity"] = _decimal_text(lot_filter["maxOrderQty"])
        return evidence

    def get_initial_report_coverage(
        self, profile: ProfileBinding, symbol: str, timeout_seconds: float
    ) -> Mapping[str, object]:
        self._count_pages(profile, "/v5/order/realtime", {"category": "linear", "symbol": symbol})
        self._count_pages(profile, "/v5/position/list", {"category": "linear", "symbol": symbol})
        self._count_pages(profile, "/v5/execution/list", {"category": "linear", "symbol": symbol})
        return {
            "symbol": symbol,
            "observed_at_ms": self._signed.now(),
            "orders_complete": True,
            "positions_complete": True,
            "executions_complete": True,
            "pagination_complete": True,
            "skipped_symbols": [],
        }

    def _count_pages(self, profile: ProfileBinding, path: str, params: Mapping[str, str]) -> int:
        return sum(1 for _ in report_rows(lambda route, query: self._signed.read(profile, route, query), path, params))

    @staticmethod
    def _digits(value: object) -> str:
        if not isinstance(value, (str, int)) or isinstance(value, bool) or not str(value).isdigit():
            raise ProviderUnavailable("identity_field_invalid")
        return str(value)

    @staticmethod
    def _optional_digits(value: object) -> str | None:
        if value in (None, ""):
            return None
        return BybitAccountReader._digits(value)

    @staticmethod
    def _ips(value: object) -> list[str]:
        if value in (None, ""):
            return []
        candidates = value.split(",") if isinstance(value, str) else value
        if not isinstance(candidates, list) or len(candidates) > 32:
            raise ProviderUnavailable("ip_field_invalid")
        if any(not isinstance(item, str) or len(item) > 64 for item in candidates):
            raise ProviderUnavailable("ip_field_invalid")
        bindings = [item.strip() for item in candidates if item.strip()]
        if "*" in bindings:
            if bindings == ["*"]:
                return []
            raise ProviderUnavailable("ip_field_invalid")
        return bindings

    @staticmethod
    def _permissions(value: object) -> list[str]:
        if not isinstance(value, Mapping):
            return ["read"]
        normalized = {"read"}
        for raw_key, raw_value in value.items():
            if not isinstance(raw_key, str):
                raise ProviderUnavailable("permission_field_invalid")
            key = raw_key.lower()
            values = raw_value if isinstance(raw_value, list) else [raw_value]
            active = [item for item in values if item not in (None, "", [], {}) and item is not False and item != 0]
            if not active:
                continue
            labels = [raw_key.lower()]
            labels.extend(item.lower() for item in active if isinstance(item, str))
            joined = " ".join(labels)
            if "withdraw" in joined:
                normalized.add("withdraw")
            elif "transfer" in joined:
                normalized.add("transfer")
            elif key in {"contracttrade", "derivativetrade", "lineartrade"}:
                if all(isinstance(item, str) and item.lower() in {"order", "position"} for item in active):
                    if "order" in labels:
                        normalized.add("linear_trade")
                else:
                    normalized.add("unknown:" + raw_key[:48])
            elif key in {"wallet", "read"} and all(
                isinstance(item, str) and item.lower() in {"accountbalance", "accountinfo", "read"} for item in active
            ):
                continue
            else:
                normalized.add("unknown:" + raw_key[:48])
        return sorted(normalized)


class BybitReconciliationReader(BybitAccountReader):
    """Read reports under one environment and stamp their reconciliation provenance."""

    def _collect_reports(self, read: ReadResult, expected_client_order_ids: Collection[str]) -> AccountReports:
        return collect_account_reports(read, expected_client_order_ids, self._signed.now)

    def venue_history(
        self, profile: ProfileBinding, kind: HistoryKind, start_ms: int, end_ms: int, cursor: str | None
    ) -> VenuePage:
        """Use one credential to verify the account and read one history page."""
        credential = self._signed.resolve(profile)
        deadline = time.monotonic() + 4

        def read(path: str, params: Mapping[str, str]) -> Mapping[str, object]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderUnavailable("venue_history_deadline")
            result = self._signed.read(profile, path, params, credential=credential, timeout_seconds=remaining)
            if time.monotonic() >= deadline:
                raise ProviderUnavailable("venue_history_deadline")
            return result

        self._verify_identity(profile, read("/v5/user/query-api", {}), credential)
        return read_venue_page(read, kind, start_ms, end_ms, cursor)

    def reconciliation_batch(
        self,
        profile: ProfileBinding,
        *,
        session_id: str,
        generation: int,
        revision: int,
        expected_client_order_ids: Collection[str],
        private_stream_healthy: bool,
        private_events: tuple[NativeEventEvidence, ...] = (),
        performance_anchor: EquityAnchor | None = None,
    ) -> BybitReconciliationBatch:
        """Collect authenticated reports without treating REST as private-stream evidence."""
        credential = self._signed.resolve(profile)
        deadline = time.monotonic() + _RECONCILIATION_DEADLINE_SECONDS

        def read(path: str, params: Mapping[str, str]) -> Mapping[str, object]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderUnavailable("reconciliation_deadline")
            result = self._signed.read(profile, path, params, credential=credential, timeout_seconds=remaining)
            if time.monotonic() >= deadline:
                raise ProviderUnavailable("reconciliation_deadline")
            category = params.get("category")
            if category is not None and result.get("category") != category:
                raise ProviderUnavailable("report_category_mismatch")
            return result

        self._verify_identity(profile, read("/v5/user/query-api", {}), credential)
        reports = self._collect_reports(read, expected_client_order_ids)
        if performance_anchor is not None and "performance_sample" in reports.wallet:
            sample = EquitySample.parse(reports.wallet["performance_sample"])
            try:
                reports.wallet["performance_flow"] = collect_equity_flow(read, performance_anchor, sample).fields()
            except ProviderUnavailable:
                # A partial monetary window cannot authorize risk. Order recovery remains usable.
                pass
        return BybitReconciliationBatch(
            session_id=session_id,
            generation=generation,
            revision=revision,
            observed_at_ns=self._signed.now() * 1_000_000,
            wallet=reports.wallet,
            positions=reports.positions,
            orders=reports.orders,
            executions=reports.executions,
            orders_complete=reports.orders_complete,
            private_stream_healthy=private_stream_healthy,
            expected_client_order_ids=expected_client_order_ids,
            private_events=private_events,
            environment=ReconciliationEnvironment(profile.environment),
        )

    def verified_stream_credential(self, profile: ProfileBinding) -> BybitCredential:
        """Resolve and verify the identity before a trusted private-stream owner signs in."""
        credential = self._signed.resolve(profile)
        identity = self._signed.read(profile, "/v5/user/query-api", {}, credential=credential)
        self._verify_identity(profile, identity, credential)
        return credential

    def _verify_identity(
        self, profile: ProfileBinding, identity: Mapping[str, object], _credential: BybitCredential
    ) -> None:
        if self._digits(identity.get("userID")) != profile.expected_uid or (
            profile.expected_parent_uid is not None
            and self._optional_digits(identity.get("parentUID", identity.get("parentUid")))
            != profile.expected_parent_uid
        ):
            raise ProviderUnavailable("report_account_identity_mismatch")

    def cross_risk_reference(self, profile: ProfileBinding, symbols: tuple[str, ...]) -> CrossRiskReference:
        """Read account and market controls away from the order event loop."""
        observed_at_ms = self._signed.now()
        return collect_risk_reference(profile, self._verified_risk_reader(profile), symbols, observed_at_ms)

    def position_exit_fee(self, profile: ProfileBinding, symbol: str) -> Decimal:
        """Read the signed account-bound cross-margin mode and taker fee."""
        return collect_position_exit_fee(self._verified_risk_reader(profile), symbol)

    def _verified_risk_reader(self, profile: ProfileBinding) -> ReadResult:
        credential = self._signed.resolve(profile)
        deadline = time.monotonic() + _RECONCILIATION_DEADLINE_SECONDS

        def read(path: str, params: Mapping[str, str]) -> Mapping[str, object]:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ProviderUnavailable("risk_reference_deadline")
            result = self._signed.read(profile, path, params, credential=credential, timeout_seconds=remaining)
            if time.monotonic() >= deadline:
                raise ProviderUnavailable("risk_reference_deadline")
            if path in (RISK_LIMIT_PATH, MARK_HISTORY_PATH) and result.get("category") != "linear":
                raise ProviderUnavailable("risk_reference_category_mismatch")
            if path in ("/v5/position/list", "/v5/order/realtime") and result.get("category") != params.get("category"):
                raise ProviderUnavailable("risk_reference_category_mismatch")
            return result

        self._verify_identity(profile, read("/v5/user/query-api", {}), credential)
        return read


class BybitDemoReconciliationReader(BybitReconciliationReader):
    """Collect signed Unified-account evidence from the isolated Demo origin."""

    def __init__(
        self,
        resolver: CredentialResolver,
        transport: ReadTransport,
        clock_ms: Callable[[], int] | None = None,
        *,
        demo_fee_ceiling: Decimal | None = None,
    ) -> None:
        super().__init__(BybitSignedReader(BybitRestEndpoint.DEMO, resolver, transport, clock_ms, 5.0))
        self._demo_fee_ceiling = demo_fee_ceiling

    def _verify_identity(
        self, profile: ProfileBinding, identity: Mapping[str, object], credential: BybitCredential
    ) -> None:
        super()._verify_identity(profile, identity, credential)
        if not _flag(identity.get("uta", identity.get("unified"))):
            raise ProviderUnavailable("demo_unified_account_required")

    def cross_risk_reference(self, profile: ProfileBinding, symbols: tuple[str, ...]) -> CrossRiskReference:
        if self._demo_fee_ceiling is None:
            raise ProviderUnavailable("demo_fee_ceiling_required")
        observed_at_ms = self._signed.now()
        return collect_risk_reference(
            profile,
            self._verified_risk_reader(profile),
            symbols,
            observed_at_ms,
            demo_fee_ceiling=self._demo_fee_ceiling,
        )

    def position_exit_fee(
        self, profile: ProfileBinding, symbol: str, *, taker_fee_ceiling: Decimal | None = None
    ) -> Decimal:
        if not symbol.isalnum() or taker_fee_ceiling is None or not 0 < taker_fee_ceiling < 1:
            raise ProviderUnavailable("demo_fee_ceiling_invalid")
        require_cross_account(self._verified_risk_reader(profile))
        return taker_fee_ceiling

    def verified_trade_credential(self, profile: ProfileBinding) -> BybitCredential:
        credential = self._signed.resolve(profile)
        identity = self._signed.read(profile, "/v5/user/query-api", {}, credential=credential)
        self._verify_identity(profile, identity, credential)
        try:
            key = AccountKeyEvidence.parse(self.key_evidence(identity))
        except ProjectionError:
            raise ProviderUnavailable("demo_trade_key_evidence_invalid") from None
        if trade_key_reasons(profile, key, self._signed.now()):
            raise ProviderUnavailable("demo_trade_key_denied")
        return credential


class BybitReadOnlyProvider(BybitReconciliationReader):
    """Testnet-only account reconciliation and native risk evidence."""

    def __init__(
        self,
        resolver: CredentialResolver,
        transport: ReadTransport,
        clock_ms: Callable[[], int] | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        super().__init__(BybitSignedReader(BybitRestEndpoint.TESTNET, resolver, transport, clock_ms, timeout_seconds))

    def closed_linear_klines(self, symbol: str, end_ms: int) -> ClosedKlines:
        """Fetch strategy evidence without accessing the credential resolver."""
        result = self._signed.public(KLINE_PATH, closed_window_query(symbol, end_ms))
        return parse_closed_klines(result, symbol, end_ms)

    def settled_linear_funding(self, symbol: str, settled_at_ms: int) -> Decimal:
        return read_settled_funding(self._signed.public, symbol, settled_at_ms)
