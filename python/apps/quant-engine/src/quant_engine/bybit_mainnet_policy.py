"""Bind an independently authorized Mainnet policy to one owner startup."""

import re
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
        roster_raw = data.get("strategy_roster", [])
        if set(data) - (scope.keys() | fields | {"strategy_roster"}) or any(
            data[key] != value for key, value in scope.items()
        ):
            raise ValueError("mainnet_launcher_scope_invalid")
        expires = counter(counter(data["expires_at_ms"]) * NS_PER_MS)
        if expires <= time_ns():
            raise ValueError("mainnet_launcher_policy_expired")
        policy = parse_entry_risk_policy(data["risk_policy"], account_ref, environment="mainnet")
        roster: list[tuple[str, str, str, str]] = []
        if not isinstance(roster_raw, list) or len(roster_raw) > 128:
            raise ValueError("mainnet_strategy_roster_invalid")
        for item in roster_raw:
            if not isinstance(item, dict) or set(item) != {"symbol", "strategy_id", "version", "evidence_digest"}:
                raise ValueError("mainnet_strategy_roster_invalid")
            symbol = item.get("symbol")
            strategy_id = item.get("strategy_id")
            version = item.get("version")
            evidence_digest = item.get("evidence_digest")
            if not all(isinstance(value, str) for value in (symbol, strategy_id, version, evidence_digest)):
                raise ValueError("mainnet_strategy_roster_invalid")
            assert isinstance(symbol, str)
            assert isinstance(strategy_id, str)
            assert isinstance(version, str)
            assert isinstance(evidence_digest, str)
            if (
                symbol not in symbols
                or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,63}", strategy_id)
                or not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?", version)
                or len(version) > 64
                or len(evidence_digest) != 64
            ):
                raise ValueError("mainnet_strategy_roster_invalid")
            if any(char not in "0123456789abcdef" for char in evidence_digest):
                raise ValueError("mainnet_strategy_roster_invalid")
            roster.append((symbol, strategy_id, version, evidence_digest))
        if len(set(roster)) != len(roster):
            raise ValueError("mainnet_strategy_roster_invalid")
        limits = MainnetActivationLimits(
            symbols,
            _fingerprint_policy(policy),
            decimal_string(data["minimum_available_margin_usdt"]),
            decimal_string(data["max_order_notional_usdt"]),
            decimal_string(data["max_total_notional_usdt"]),
            counter(data["max_duration_seconds"]),
            tuple(sorted(roster)),
        )
        if (
            limits.max_order_notional_usdt > policy.max_order_notional
            or limits.max_total_notional_usdt > policy.max_account_exposure
        ):
            raise ValueError("mainnet_launcher_limits_exceed_risk_policy")
        return cls(policy, limits, expires)
