"""Shared vocabulary for normalized signed order snapshots."""

from typing import Literal, get_args

CONDITIONAL_ORDER_STATES = frozenset({"UNTRIGGERED", "TRIGGERED"})
WORKING_ORDER_STATES = frozenset({"NEW", "ACCEPTED", "PARTIALLY_FILLED"}) | CONDITIONAL_ORDER_STATES
TERMINAL_ORDER_STATES = frozenset({"FILLED", "CANCELED", "CANCELLED", "REJECTED", "EXPIRED", "DEACTIVATED"})

StopOrderKind = Literal[
    "Stop", "TakeProfit", "StopLoss", "PartialTakeProfit", "PartialStopLoss", "TrailingStop", "MmRateClose"
]
TriggerBasis = Literal["LastPrice", "MarkPrice", "IndexPrice"]
TriggerDirection = Literal["rise", "fall"]

STOP_ORDER_KINDS = frozenset(get_args(StopOrderKind))
TRIGGER_BASES = frozenset(get_args(TriggerBasis))
TRIGGER_DIRECTIONS = frozenset(get_args(TriggerDirection))
TRIGGER_FIELDS = frozenset({"stop_order_type", "trigger_price", "trigger_basis", "trigger_direction"})
