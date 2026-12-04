"""Bind an independently authorized Mainnet policy to one owner startup."""

from dataclasses import dataclass
from time import time_ns

from quant_data.mainnet_authorization_contracts import MainnetActivationLimits, counter
from quant_risk.models import RiskPolicy

from .admission import _fingerprint_policy
from .bybit_operator_frame import decimal_string, parse_json_object
from .bybit_operator_order import parse_entry_risk_policy

NS_PER_MS = 1_000_000


@dataclass(frozen=True)
class MainnetControlPolicy:
    risk: RiskPolicy
    limits: MainnetActivationLimits
    expires_at_ns: int

    @classmethod
    def parse(
        cls,
        frame: bytes,
        *,
        session_id: str,
        account_ref: str,
        profile_ref: str,
        symbols: tuple[str, ...],
    ) -> "MainnetControlPolicy":
        scope = {
            "environment": "mainnet",
            "session_id": session_id,
            "account_ref": account_ref,
            "profile_ref": profile_ref,
            "symbols": list(symbols),
        }
        data = parse_json_object(frame)
        fields = {
            "risk_policy",
            "expires_at_ms",
            "max_duration_seconds",
            "minimum_available_margin_usdt",
            "max_order_notional_usdt",
            "max_total_notional_usdt",
        }
        if set(data) != scope.keys() | fields or any(data[key] != value for key, value in scope.items()):
            raise ValueError("mainnet_launcher_scope_invalid")
        expires = counter(counter(data["expires_at_ms"]) * NS_PER_MS)
        if expires <= time_ns():
            raise ValueError("mainnet_launcher_policy_expired")
        policy = parse_entry_risk_policy(data["risk_policy"], account_ref, environment="mainnet")
        limits = MainnetActivationLimits(
            symbols,
            _fingerprint_policy(policy),
            decimal_string(data["minimum_available_margin_usdt"]),
            decimal_string(data["max_order_notional_usdt"]),
            decimal_string(data["max_total_notional_usdt"]),
            counter(data["max_duration_seconds"]),
        )
        if (
            limits.max_order_notional_usdt > policy.max_order_notional
            or limits.max_total_notional_usdt > policy.max_account_exposure
        ):
            raise ValueError("mainnet_launcher_limits_exceed_risk_policy")
        return cls(policy, limits, expires)
