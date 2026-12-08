"""Trusted launcher authorization for a finite Testnet strategy budget."""

import json
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, TypeAdapter
from quant_data.commands import fingerprint, identifier
from quant_risk.models import RiskPolicy

from .bybit_operator_frame import parse_operator_frame
from .bybit_operator_order import parse_entry_risk_policy
from .bybit_strategy_adjustment import StrategyAdjustmentRule

type PositionActions = Literal["increase_only", "rebalance", "reverse"]
_ADJUSTMENTS = TypeAdapter(Annotated[list[StrategyAdjustmentRule], Field(max_length=32)])


@dataclass(frozen=True, slots=True)
class StrategyGrant:
    grant_id: str
    symbols: tuple[str, ...]
    entry_revision: int
    expires_at_ns: int
    max_attempts: int
    risk_policy: RiskPolicy
    position_actions: PositionActions = "increase_only"
    adjustments: tuple[StrategyAdjustmentRule, ...] = ()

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
            optional=frozenset({"position_actions", "adjustments"}),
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
        adjustments = sorted(
            _ADJUSTMENTS.validate_python(data.get("adjustments", []), strict=True),
            key=lambda row: (row.symbol, row.strategy_id),
        )
        if any(rule.symbol not in symbols for rule in adjustments) or len(
            {(rule.symbol, rule.strategy_id) for rule in adjustments}
        ) != len(adjustments):
            raise ValueError("strategy_grant_adjustment_scope_invalid")
        return cls(
            identifier(grant_id, "grant_id"),
            tuple(sorted(symbols)),
            revision,
            expires,
            attempts,
            policy,
            mode,
            tuple(adjustments),
        )

    def digest(self) -> str:
        fields = asdict(self)
        if self.position_actions == "increase_only":
            del fields["position_actions"]
        if self.adjustments:
            fields["adjustments"] = [rule.model_dump(mode="json", exclude_none=True) for rule in self.adjustments]
        else:
            del fields["adjustments"]
        return fingerprint(json.dumps(fields, default=str, sort_keys=True, separators=(",", ":")))
