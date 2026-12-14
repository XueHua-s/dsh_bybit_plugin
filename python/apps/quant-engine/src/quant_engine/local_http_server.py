"""Run an owner-scoped HTTP listener and publish its same-user capabilities."""

import asyncio
import socket
from collections.abc import Iterator
from contextlib import contextmanager

import uvicorn
from fastapi import FastAPI

from .local_capability import LocalCapabilityBroker

LOOPBACK_HOST = "127.0.0.1"


class _OwnerLoopServer(uvicorn.Server):
    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        # The native worker already owns process signals and resource order.
        yield


class LoopbackCapabilityServer:
    """Bind the listener before publishing its private capabilities; retire them on shutdown."""

    def __init__(self, app: FastAPI, port: int, brokers: tuple[LocalCapabilityBroker, ...], *, label: str) -> None:
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("invalid local HTTP port")
        self._port = port
        self._brokers = brokers
        self._label = label
        self._server = _OwnerLoopServer(
            uvicorn.Config(
                app,
                access_log=False,
                log_config=None,
                log_level="critical",
                proxy_headers=False,
                limit_concurrency=16,
                timeout_keep_alive=2,
                timeout_graceful_shutdown=2,
            )
        )
        self._task: asyncio.Task[None] | None = None
        self._listener: socket.socket | None = None

    async def open(self) -> None:
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind((LOOPBACK_HOST, self._port))
        self._listener.listen(16)
        self._listener.setblocking(False)
        task = asyncio.create_task(self._server.serve(sockets=[self._listener]), name=f"{self._label}-http")
        self._task = task
        async with asyncio.timeout(3):
            while not self._server.started:
                if task.done():
                    await task
                    raise RuntimeError(f"{self._label}_start_failed")
                await asyncio.sleep(0.01)
            for broker in self._brokers:
                await broker.open()

    def require_running(self) -> None:
        if self._task is None or self._task.done():
            raise RuntimeError(f"{self._label}_server_exited")

    async def close(self) -> None:
        try:
            try:
                await asyncio.gather(*(broker.close() for broker in self._brokers))
            finally:
                self._server.should_exit = True
                if self._task is not None:
                    async with asyncio.timeout(4):
                        await self._task
        finally:
            if self._listener is not None:
                self._listener.close()
