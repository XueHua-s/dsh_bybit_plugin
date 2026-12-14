"""Drain native events and advance the owner-controlled synthetic quote."""

import asyncio
import time
from typing import TYPE_CHECKING

from .paper_risk_mark import native_running

if TYPE_CHECKING:
    from .paper_admission import PaperAdmission


async def ingest_loop(admission: "PaperAdmission") -> None:
    try:
        while True:
            await asyncio.sleep(0.01)
            await asyncio.to_thread(ingest, admission)
    except asyncio.CancelledError:
        return


def ingest(admission: "PaperAdmission") -> None:
    from .paper_admission import PaperUnavailable

    with admission._lock:
        runtime = admission._runtime
        if runtime is None or admission._state not in {"running", "stopping"}:
            return
        try:
            admission._require_owner(periodic=True)
            admission._drain()
            native = runtime.snapshot()
            if admission._telemetry is not None:
                admission._telemetry.observe_paper(native, admission._pending)
            if not native_running(native):
                admission._protect("native_worker_stopped")
                return
            if admission._state != "running":
                return
            market = admission._market
            if market is not None:
                bundle = market.for_time(time.time_ns())
                if bundle is not market.only_bundle:
                    admission._require_owner()
                    depth = bundle.fixtures[0].initial_depth
                    assert depth.symbol is not None
                    admission._observations.advance_depth(depth.symbol)
                    runtime.feed(depth)
                    admission._drain()
                    native = runtime.snapshot()
                    if not native_running(native):
                        admission._protect("native_market_advance_failed")
                        return
                    market.publish(bundle, native)
            admission._record_risk_mark(native)
        except PaperUnavailable:
            return
        except Exception:  # noqa: BLE001 - fail closed at native/persistence boundary
            admission._protect("native_event_persistence_failed")
