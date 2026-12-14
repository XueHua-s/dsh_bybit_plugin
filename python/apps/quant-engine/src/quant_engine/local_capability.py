"""Service-owned, same-user capability delivery; no credential discovery or persistence."""

import asyncio
import ipaddress
import json
import socket
import sys
from pathlib import Path
from time import monotonic
from typing import Literal
from urllib.parse import urlsplit

from .local_socket_publication import LocalSocketPublication, socket_identity, socket_path
from .paper_config import Capability

FRAME_LIMIT = 1024
HANDSHAKE_SECONDS = 0.5
ACTIVE_LIMIT = 4


type CapabilityEnvironment = Literal["market", "internal_paper", "demo", "testnet", "mainnet"]
MARKET_CAPABILITY_SESSION = "market-observation"


def _frame(environment: CapabilityEnvironment, session_id: str, origin: str, capability: str | None = None) -> bytes:
    fields: dict[str, str | int] = {
        "version": 1,
        "environment": environment,
        "session_id": session_id,
        "origin": origin,
    }
    if capability is not None:
        fields["capability"] = capability
    return (json.dumps(fields, ensure_ascii=True, separators=(",", ":")) + "\n").encode("ascii")


def _origin(value: str) -> str:
    try:
        parsed = urlsplit(value)
        address = ipaddress.ip_address(parsed.hostname or "")
        port = parsed.port
    except ValueError:
        raise ValueError("private_capability_unavailable") from None
    host = f"[{address}]" if address.version == 6 else str(address)
    if not address.is_loopback or port is None or not 1 <= port <= 65535 or value != f"http://{host}:{port}":
        raise ValueError("private_capability_unavailable")
    return value


def read_local_capability(path: Path, origin: str, session: str, environment: CapabilityEnvironment) -> str:
    """Read one bounded broker frame for a trusted local command."""
    path = socket_path(path)
    before = socket_identity(path)
    request = _frame(environment, session, _origin(origin))
    deadline = monotonic() + HANDSHAKE_SECONDS
    data = bytearray()
    with socket.socket(socket.AF_UNIX) as peer:
        peer.settimeout(HANDSHAKE_SECONDS)
        peer.connect(str(path))
        if socket_identity(path) != before:
            raise ValueError("private_capability_unavailable")
        peer.sendall(request)
        peer.shutdown(socket.SHUT_WR)
        while len(data) <= FRAME_LIMIT:
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("private_capability_unavailable")
            peer.settimeout(remaining)
            chunk = peer.recv(FRAME_LIMIT + 1 - len(data))
            if not chunk:
                break
            data.extend(chunk)
    fields = json.loads(data)
    token = fields.get("capability") if isinstance(fields, dict) else None
    if len(data) > FRAME_LIMIT or not isinstance(token, str) or socket_identity(path) != before:
        raise ValueError("private_capability_unavailable")
    Capability(token.encode("ascii"), session, frozenset({"observe"}))
    if data != _frame(environment, session, origin, token):
        raise ValueError("private_capability_unavailable")
    return token


class LocalCapabilityBroker:
    """Publish one process-private principal after admission and HTTP ownership exist.

    The protocol, private path policy, connection budget and inode-aware cleanup
    are hidden here. Callers own only explicit startup and final shutdown.
    """

    def __init__(
        self,
        path: str | Path,
        capability: Capability,
        origin: str,
        *,
        environment: CapabilityEnvironment = "internal_paper",
    ) -> None:
        self._path = socket_path(path)
        self._request = _frame(environment, capability.session_id, _origin(origin))
        self._response = _frame(environment, capability.session_id, origin, capability.token.decode("ascii"))
        if len(self._response) > FRAME_LIMIT:
            raise ValueError("private_capability_unavailable")
        self._server: asyncio.Server | None = None
        self._publication: LocalSocketPublication | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._writers: set[asyncio.StreamWriter] = set()
        self._closing = False
        self._rejected = self._deadlines = self._closed = 0

    @property
    def diagnostics(self) -> dict[str, int]:
        """Nonsecret resource counters for bounded-lifecycle verification."""
        return {
            "active": len(self._tasks),
            "rejected": self._rejected,
            "deadlines": self._deadlines,
            "closed": self._closed,
        }

    async def open(self) -> None:
        if self._closing or self._server is not None:
            raise ValueError("private_capability_unavailable")
        publication = LocalSocketPublication(self._path)
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            publication.bind(listener)
            listener.listen(ACTIVE_LIMIT)
            listener.setblocking(False)
            # Keep publication ownership through shutdown on Python 3.13 and newer.
            cleanup = {"cleanup_socket": False} if sys.version_info >= (3, 13) else {}
            self._server = await asyncio.start_unix_server(self._accept, sock=listener, limit=FRAME_LIMIT, **cleanup)
            publication.publish()
            self._publication = publication
        except BaseException:
            if self._server is not None:
                self._server.close()
            listener.close()
            publication.close()
            raise

    def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        # Refuse before task creation: a semaphore would permit an unbounded queue.
        if self._closing or len(self._tasks) >= ACTIVE_LIMIT:
            self._rejected += 1
            writer.close()
            return
        deadline = asyncio.get_running_loop().time() + HANDSHAKE_SECONDS
        self._writers.add(writer)
        task = asyncio.create_task(self._serve(reader, writer, deadline))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, deadline: float) -> None:
        try:
            async with asyncio.timeout_at(deadline):
                request = bytearray()
                while chunk := await reader.read(FRAME_LIMIT + 1 - len(request)):
                    request.extend(chunk)
                    if len(request) > FRAME_LIMIT:
                        raise ValueError("private_capability_unavailable")
                # Exact canonical bytes also reject duplicate keys, extras and trailing frames.
                if bytes(request) != self._request:
                    raise ValueError("private_capability_unavailable")
                publication = self._publication
                if publication is None:
                    raise ValueError("private_capability_unavailable")
                publication.verify()
                writer.write(self._response)
                await writer.drain()
        except TimeoutError:
            self._deadlines += 1
        except (OSError, ValueError):
            self._rejected += 1
        finally:
            writer.close()
            try:
                async with asyncio.timeout(HANDSHAKE_SECONDS):
                    await writer.wait_closed()
            except (TimeoutError, OSError):
                pass
            self._writers.discard(writer)
            self._closed += 1

    async def close(self) -> None:
        """Refuse new handshakes, cancel owned work, and remove only our socket inode."""
        self._closing = True
        try:
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()
            tasks = tuple(self._tasks)
            for task in tasks:
                task.cancel()
            for writer in tuple(self._writers):
                writer.close()
            if tasks:
                async with asyncio.timeout(HANDSHAKE_SECONDS * 2):
                    await asyncio.gather(*tasks, return_exceptions=True)
                # Some event loops defer done callbacks beyond gather completion.
                self._tasks.difference_update(tasks)
        finally:
            if self._publication is not None:
                self._publication.close()
                self._publication = None
