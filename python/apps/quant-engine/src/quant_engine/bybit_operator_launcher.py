"""Prepare private Bybit owner credentials and launch a Demo or Testnet owner."""

from __future__ import annotations

import argparse
import fcntl
import getpass
import json
import os
import stat
import sys
import tempfile
import time
import warnings
from collections.abc import Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Never, cast

from quant_execution.bybit_http_provider import (
    BybitDemoReconciliationReader,
    BybitReadOnlyProvider,
    UrllibReadTransport,
)
from quant_execution.bybit_preflight import (
    BybitRestEndpoint,
    PreflightStatus,
    ProfileBinding,
    run_demo_preflight,
    run_testnet_preflight,
)

from .bybit_private_frame import parse_private_object, parse_profile_credential

type Environment = Literal["demo", "testnet"]
_OWNER_MODULES = {"demo": "quant_engine.bybit_demo_owner", "testnet": "quant_engine.bybit_owner_bootstrap"}
_ENDPOINTS = {"demo": BybitRestEndpoint.DEMO, "testnet": BybitRestEndpoint.TESTNET}
_RECORD_BYTES = 4096


@dataclass(frozen=True, repr=False)
class _CredentialRecord:
    environment: Environment
    profile_ref: str
    expected_uid: str
    expected_parent_uid: str | None
    api_key: str
    api_secret: str

    def __post_init__(self) -> None:
        self.profile()
        if any(len(uid) > 32 for uid in (self.expected_uid, self.expected_parent_uid) if uid is not None):
            raise ValueError("invalid account identity")
        parse_profile_credential(self.frame(), self.profile_ref, environment=self.environment)

    def profile(self) -> ProfileBinding:
        return ProfileBinding(
            self.profile_ref,
            self.expected_uid,
            self.expected_parent_uid,
            self.environment,
            "linear",
            _ENDPOINTS[self.environment].value,
        )

    def frame(self) -> bytes:
        payload = {"api_key": self.api_key, "api_secret": self.api_secret}
        if self.environment == "demo":
            payload.update(environment=self.environment, profile_ref=self.profile_ref)
        return json.dumps(payload, separators=(",", ":")).encode()

    def persist(self, path: Path) -> None:
        payload = self.__dict__
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        parent = path.parent.stat()
        if parent.st_uid != os.getuid() or parent.st_mode & 0o022:
            raise ValueError("credential directory must be operator-controlled")
        fd, temporary = tempfile.mkstemp(prefix=".bybit-owner-", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(payload, file, separators=(",", ":"))
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.link(temporary, path)
        finally:
            Path(temporary).unlink()


def _read_private_file(path: Path, maximum: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode) or status.st_uid != os.getuid() or status.st_mode & 0o077:
            raise ValueError("owner-only regular file required")
        with os.fdopen(fd, "rb", closefd=False) as file:
            payload = file.read(maximum + 1)
        if not payload or len(payload) > maximum:
            raise ValueError("invalid private file size")
        return payload
    finally:
        os.close(fd)


def _read_credentials(path: Path, environment: Environment, profile_ref: str) -> _CredentialRecord:
    record = parse_private_object(_read_private_file(path, _RECORD_BYTES))
    values = (record.get("expected_uid"), record.get("api_key"), record.get("api_secret"))
    parent = record.get("expected_parent_uid")
    if (
        set(record) != {"environment", "profile_ref", "expected_uid", "expected_parent_uid", "api_key", "api_secret"}
        or record["environment"] != environment
        or record["profile_ref"] != profile_ref
        or not all(isinstance(value, str) for value in values)
        or (parent is not None and not isinstance(parent, str))
    ):
        raise ValueError("credential record does not match the requested profile")
    uid, key, secret = cast("tuple[str, str, str]", values)
    return _CredentialRecord(environment, profile_ref, uid, parent, key, secret)


def _pipe(payload: bytes, stack: ExitStack) -> int:
    reader, writer = os.pipe()
    stack.callback(os.close, reader)
    try:
        if reader < 3:
            reader = fcntl.fcntl(reader, fcntl.F_DUPFD_CLOEXEC, 3)
            stack.callback(os.close, reader)
        os.set_blocking(writer, False)
        remaining = memoryview(payload)
        while remaining:
            remaining = remaining[os.write(writer, remaining) :]
    finally:
        os.close(writer)
    return reader


def _preflight(environment: Environment, path: Path, profile_ref: str, symbol: str) -> None:
    record = _read_credentials(path, environment, profile_ref)
    resolver = parse_profile_credential(record.frame(), profile_ref, environment=environment)
    transport = UrllibReadTransport(endpoint=_ENDPOINTS[environment])
    now = time.time_ns() // 1_000_000
    if environment == "demo":
        result = run_demo_preflight(record.profile(), BybitDemoReconciliationReader(resolver, transport), symbol, now)
    else:
        result = run_testnet_preflight(record.profile(), BybitReadOnlyProvider(resolver, transport), symbol, now)
    print(
        json.dumps(
            {
                "environment": environment,
                "status": result.status.value,
                "reason_codes": result.reason_codes,
                "funds_observed_positive": result.funds_observed_positive,
                "order_submission_allowed": result.order_submission_allowed,
            }
        )
    )
    if result.status != PreflightStatus.ELIGIBLE_FOR_RECONCILIATION or result.funds_observed_positive is not True:
        raise SystemExit(1)


def _launch(args: argparse.Namespace, environment: Environment, path: Path) -> Never:
    action, grant = next(
        (
            (flag, file)
            for flag, file in (
                ("--approved-order-fd", args.approved_order_file),
                ("--approved-cancel-fd", args.approved_cancel_file),
                ("--approved-exit-fd", args.approved_exit_file),
            )
            if file is not None
        ),
        (None, None),
    )
    if action is not None and not args.native_symbol:
        raise ValueError("native symbol required for an approved action")
    if environment == "demo" and (
        args.entry_control_socket is not None or len(args.native_symbol) != int(action is not None)
    ):
        raise ValueError("invalid Demo owner scope")

    record = _read_credentials(path, environment, args.profile_ref)
    command = [sys.executable, "-I", "-m", _OWNER_MODULES[environment]]
    for flag, value in (
        ("--database", args.database),
        ("--postgres-service", args.postgres_service),
        ("--session", args.session),
        ("--account-ref", args.account_ref),
        ("--profile-ref", record.profile_ref),
        ("--expected-uid", record.expected_uid),
        ("--expected-parent-uid", record.expected_parent_uid),
        ("--status-capability-socket", args.status_capability_socket),
        ("--status-port", args.status_port),
        ("--entry-control-socket", args.entry_control_socket),
        ("--reconcile-interval", args.reconcile_interval),
        ("--telemetry-port", args.telemetry_port),
    ):
        if value is not None:
            command.append(f"{flag}={value}")
    for symbol in args.native_symbol:
        command.append(f"--native-symbol={symbol}")

    # Keep the owner's service-manager PID and pass only the explicit operator frames.
    with ExitStack() as descriptors:
        credentials_fd = _pipe(record.frame(), descriptors)
        command.extend(["--credentials-fd", str(credentials_fd)])
        os.set_inheritable(credentials_fd, True)
        if action is not None and grant is not None:
            limit = 16384 if environment == "demo" and action == "--approved-order-fd" else 4096
            grant_fd = _pipe(_read_private_file(grant, limit), descriptors)
            command.extend([action, str(grant_fd)])
            os.set_inheritable(grant_fd, True)
        owner_env = {
            name: value
            for name, value in os.environ.items()
            if not (name.startswith("BYBIT_") and name.endswith(("_KEY", "_SECRET")))
        }
        os.execve(sys.executable, command, owner_env)


class _PrivateArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.exit(2, "Invalid Bybit owner arguments. Use --help.\n")


def main(argv: Sequence[str] | None = None) -> None:
    parser = _PrivateArgumentParser(description=__doc__, allow_abbrev=False)
    subcommands = parser.add_subparsers(dest="command", required=True)
    configure = subcommands.add_parser("configure", help="create a local credential record", allow_abbrev=False)
    preflight = subcommands.add_parser(
        "preflight", help="verify signed account and instrument evidence", allow_abbrev=False
    )
    start = subcommands.add_parser("start", help="launch a protected native owner", allow_abbrev=False)
    for command in (configure, preflight, start):
        command.add_argument("--environment", choices=("demo", "testnet"), required=True)
        command.add_argument("--profile-ref", required=True)
        command.add_argument("--credentials-file", type=Path, help="owner-only local record outside the checkout")
    configure.add_argument("--expected-uid", required=True)
    configure.add_argument("--expected-parent-uid")
    preflight.add_argument("--symbol", required=True)
    database = start.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service")
    start.add_argument("--session", required=True)
    start.add_argument("--account-ref", required=True)
    start.add_argument("--status-capability-socket", type=Path, required=True)
    start.add_argument("--status-port", type=int)
    start.add_argument("--entry-control-socket", type=Path, help="optional Testnet entry control capability")
    start.add_argument("--native-symbol", action="append", default=[])
    start.add_argument("--reconcile-interval", type=float)
    start.add_argument("--telemetry-port", type=int)
    actions = start.add_mutually_exclusive_group()
    actions.add_argument("--approved-order-file", type=Path)
    actions.add_argument("--approved-cancel-file", type=Path)
    actions.add_argument(
        "--approved-exit-file", type=Path, help="one Demo or Testnet reduction, close, or conditional exit"
    )
    args = parser.parse_args(argv)
    environment = cast("Environment", args.environment)
    try:
        ref = args.profile_ref
        if not ref or Path(ref).name != ref or ref in (".", ".."):
            raise ValueError("invalid profile reference")
        path = (
            args.credentials_file or Path.home() / ".local/state/bybit-quant/bybit-owners" / environment / f"{ref}.json"
        )
        path = path.expanduser()
        if args.command == "configure":
            ProfileBinding(
                ref, args.expected_uid, args.expected_parent_uid, environment, "linear", _ENDPOINTS[environment].value
            )
            if path.exists() or path.is_symlink():
                raise FileExistsError
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("Bybit API Key: ")
                secret = getpass.getpass("Bybit API Secret: ")
            _CredentialRecord(environment, ref, args.expected_uid, args.expected_parent_uid, key, secret).persist(path)
            print("Bybit owner credential record created.")
        elif args.command == "preflight":
            _preflight(environment, path, ref, args.symbol)
        else:
            _launch(args, environment, path)
    except FileExistsError:
        parser.exit(2, "A Bybit owner credential record already exists. Choose a new file or profile reference.\n")
    except (OSError, TypeError, ValueError, EOFError, RecursionError, getpass.GetPassWarning, KeyboardInterrupt):
        parser.exit(2, "Bybit owner setup failed. Check local files, account binding, and launch arguments.\n")


if __name__ == "__main__":
    main()
