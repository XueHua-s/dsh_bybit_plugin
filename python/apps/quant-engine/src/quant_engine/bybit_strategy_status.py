"""Shared evidence predicates for the Testnet strategy gate and its observer."""

from __future__ import annotations

from time import time_ns
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from quant_data.reconciliation_store import ReconciliationRecord

    from .bybit_private_stream import PrivateStreamHealth

_MAX_RECONCILIATION_AGE_NS = 30_000_000_000

STRATEGY_READINESS = (
    "starting",
    "disabled",
    "observe_only",
    "entry_blocked",
    "grant_unavailable",
    "waiting_for_health",
    "managed_orders_pending",
    "ready",
    "recovering",
    "stopped",
    "failed",
)


def fresh_reconciliation(snapshot: ReconciliationRecord | None, generation: int) -> bool:
    return (
        snapshot is not None
        and snapshot.generation == generation
        and snapshot.complete
        and 0 <= time_ns() - snapshot.observed_at_ns <= _MAX_RECONCILIATION_AGE_NS
    )


def current_private_stream(health: PrivateStreamHealth, generation: int) -> bool:
    return health.healthy and health.generation == generation and health.queued_events == 0
