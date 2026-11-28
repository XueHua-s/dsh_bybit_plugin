"""Trusted launcher authorization for a finite Testnet strategy budget."""

import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Literal

from quant_data.commands import fingerprint, identifier
from quant_risk.models import RiskPolicy

from .bybit_operator_frame import parse_operator_frame
from .bybit_operator_order import parse_entry_risk_policy

type PositionActions = Literal["increase_only", "rebalance", "reverse"]


@dataclass(frozen=True, slots=True)
class StrategyGrant:
    grant_id: str
    symbols: tuple[str, ...]
    entry_revision: int
    expires_at_ns: int
    max_attempts: int
    risk_policy: RiskPolicy
    position_actions: PositionActions = "increase_only"

    @classmethod
    def parse(
        cls, frame: bytes, *, session_id: str, account_ref: str, profile_ref: str, roster: tuple[str, ...]
    ) -> "StrategyGrant":
        data, expires = parse_operator_frame(
            frame,
            {"grant_id", "symbols", "entry_revision", "max_attempts", "risk_policy"},
            session_id=session_id,
            account_ref=account_ref,
            profile_ref=profile_ref,
            optional=frozenset({"position_actions"}),
        )
        grant_id, symbols, revision, attempts = (
            data["grant_id"],
            data["symbols"],
            data["entry_revision"],
            data["max_attempts"],
        )
        if (
            not isinstance(grant_id, str)
            or not isinstance(symbols, list)
            or not 1 <= len(symbols) <= 32
            or any(not isinstance(symbol, str) or symbol not in roster for symbol in symbols)
            or len(set(symbols)) != len(symbols)
            or type(revision) is not int
            or not 0 <= revision <= 2**53 - 1
            or type(attempts) is not int
            or not 1 <= attempts <= 4
        ):
            raise ValueError("strategy_grant_scope_invalid")
        policy = parse_entry_risk_policy(data["risk_policy"], account_ref)
        mode = data.get("position_actions", "increase_only")
        if mode not in ("increase_only", "rebalance", "reverse"):
            raise ValueError("strategy_grant_position_actions")
        if policy.max_order_notional * attempts * (2 if mode == "reverse" else 1) > Decimal(24):
            raise ValueError("strategy_grant_budget_exceeded")
        return cls(identifier(grant_id, "grant_id"), tuple(sorted(symbols)), revision, expires, attempts, policy, mode)

    def digest(self) -> str:
        fields = asdict(self)
        if self.position_actions == "increase_only":
            del fields["position_actions"]
        return fingerprint(json.dumps(fields, default=str, sort_keys=True, separators=(",", ":")))
