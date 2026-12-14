"""Keep one native ownership scope across cleanly retired Testnet attempts."""

import asyncio
import signal
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from typing import Literal

DEFAULT_NATIVE_RESTARTS = 2
MAX_NATIVE_RESTARTS = 3


class RecoverableNativeFailure(RuntimeError):
    """Raised after a known native fault and successful protected teardown."""


class OwnerLifecycle:
    def __init__(self, executor: ThreadPoolExecutor | None) -> None:
        self._executor = executor
        self._loop = asyncio.get_running_loop()
        self._signals = (signal.SIGINT, signal.SIGTERM)
        if executor is not None:
            self._signals += (signal.SIGABRT,)
        self._wake = asyncio.Event()
        self._shutdown_requested = False

    def restore_loop(self) -> None:
        if self._executor is not None:
            self._loop.set_default_executor(self._executor)
        for signum in self._signals:
            self._loop.add_signal_handler(signum, self._stop)

    def release_signals(self) -> None:
        for signum in self._signals:
            self._loop.remove_signal_handler(signum)

    def _stop(self) -> None:
        self._shutdown_requested = True
        self.interrupt_attempt()

    def stopping(self) -> bool:
        return self._wake.is_set()

    def interrupt_attempt(self) -> None:
        self._wake.set()

    async def wait(self, seconds: float) -> None:
        try:
            async with asyncio.timeout(seconds):
                await self._wake.wait()
        except TimeoutError:
            pass

    def prepare_retry(self) -> None:
        if not self._shutdown_requested:
            self._wake.clear()


async def supervise_owner(
    attempt: Callable[[OwnerLifecycle, int], Awaitable[None]],
    publish: Callable[[dict[str, object]], None],
    *,
    native: bool,
    restart_limit: int,
    environment: Literal["demo", "testnet"] = "testnet",
) -> None:
    with ThreadPoolExecutor(thread_name_prefix="bybit-owner") if native else nullcontext() as executor:
        lifecycle = OwnerLifecycle(executor)
        try:
            lifecycle.restore_loop()
            for restarts in range(restart_limit + 1):
                try:
                    await attempt(lifecycle, restarts)
                except RecoverableNativeFailure as error:
                    lifecycle.prepare_retry()
                    if lifecycle.stopping():
                        break
                    if restarts == restart_limit:
                        raise
                    delay = 2**restarts
                    publish(
                        {
                            "environment": environment,
                            "state": "native_recovering",
                            "protected": True,
                            "native_node_reason": str(error),
                            "native_restart_count": restarts,
                            "retry_in_seconds": delay,
                        }
                    )
                    await lifecycle.wait(delay)
                    if lifecycle.stopping():
                        break
                else:
                    break
            publish({"environment": environment, "state": "stopped", "protected": True})
        finally:
            lifecycle.release_signals()
