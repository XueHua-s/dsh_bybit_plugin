"""Prepare private Bybit owner credentials and launch a Demo or Testnet owner."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import warnings
from collections.abc import Sequence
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

from .bybit_owner_handoff import receive_bybit_owner_grant
from .bybit_private_frame import (
    exec_with_private_frames,
    parse_private_object,
    parse_profile_credential,
    read_private_file,
)
from .credential_encryption import is_protected, open_document, seal_document
from .credential_files import publish_document, read_document, record_lock

type Environment = Literal["demo", "testnet"]
_OWNER_MODULES = {"demo": "quant_engine.bybit_demo_owner", "testnet": "quant_engine.bybit_owner_bootstrap"}
_ENDPOINTS = {"demo": BybitRestEndpoint.DEMO, "testnet": BybitRestEndpoint.TESTNET}
_OAUTH_ORIGIN = "testnet_oauth"


@dataclass(frozen=True, repr=False)
class _CredentialRecord:
    environment: Environment
    profile_ref: str
    expected_uid: str
    expected_parent_uid: str | None
    api_key: str
    api_secret: str
    credential_origin: str | None = None

    def __post_init__(self) -> None:
        self.profile()
        if self.credential_origin is not None and (
            self.environment != "testnet" or self.credential_origin != _OAUTH_ORIGIN
        ):
            raise ValueError("invalid credential origin")
        if any(len(uid) > 32 for uid in (self.expected_uid, self.expected_parent_uid) if uid is not None):
            raise ValueError("invalid account identity")
        parse_profile_credential(self.frame(), self.profile_ref, environment=self.environment)

    def profile(self, *, accept_testnet_oauth_scopes: bool = False) -> ProfileBinding:
        if accept_testnet_oauth_scopes and self.credential_origin != _OAUTH_ORIGIN:
            raise ValueError("scope approval requires Testnet OAuth credentials")
        return ProfileBinding(
            self.profile_ref,
            self.expected_uid,
            self.expected_parent_uid,
            self.environment,
            "linear",
            _ENDPOINTS[self.environment].value,
            accept_testnet_oauth_scopes=accept_testnet_oauth_scopes,
        )

    def frame(self, *, accept_testnet_oauth_scopes: bool = False) -> bytes:
        payload = {"api_key": self.api_key, "api_secret": self.api_secret}
        if self.environment == "demo" or accept_testnet_oauth_scopes:
            payload.update(environment=self.environment, profile_ref=self.profile_ref)
        if accept_testnet_oauth_scopes:
            self.profile(accept_testnet_oauth_scopes=True)
            payload["approved_oauth_uid"] = self.expected_uid
        return json.dumps(payload, separators=(",", ":")).encode()

    def persist(self, path: Path) -> None:
        payload: dict[str, object] = self.__dict__.copy()
        if self.credential_origin is None:
            payload.pop("credential_origin")
        with record_lock(path):
            if os.path.lexists(path):
                raise FileExistsError
            protected = seal_document(
                payload,
                purpose="native-owner",
                environment=self.environment,
                context=self.profile_ref,
                storage_path=path,
            )
            if (
                open_document(
                    protected,
                    purpose="native-owner",
                    environment=self.environment,
                    context=self.profile_ref,
                    storage_path=path,
                )
                != payload
            ):
                raise ValueError("Credential protection verification failed")
            publish_document(path, protected)


def _read_credentials(path: Path, environment: Environment, profile_ref: str) -> _CredentialRecord:
    record = open_document(
        read_document(path).payload,
        purpose="native-owner",
        environment=environment,
        context=profile_ref,
        storage_path=path,
    )
    return _record_from_document(record, environment, profile_ref)


def _record_from_document(document: dict[str, object], environment: Environment, profile_ref: str) -> _CredentialRecord:
    record = document.copy()
    origin = record.pop("credential_origin", None)
    values = (record.get("expected_uid"), record.get("api_key"), record.get("api_secret"))
    parent = record.get("expected_parent_uid")
    if (
        set(record) != {"environment", "profile_ref", "expected_uid", "expected_parent_uid", "api_key", "api_secret"}
        or record["environment"] != environment
        or record["profile_ref"] != profile_ref
        or not all(isinstance(value, str) for value in values)
        or (parent is not None and not isinstance(parent, str))
        or (origin is not None and not isinstance(origin, str))
    ):
        raise ValueError("credential record does not match the requested profile")
    uid, key, secret = cast("tuple[str, str, str]", values)
    return _CredentialRecord(environment, profile_ref, uid, parent, key, secret, origin)


def _protect_credentials(path: Path, environment: Environment, profile_ref: str) -> None:
    """An explicit, fenced migration; normal reads never rewrite legacy plaintext."""
    with record_lock(path):
        original = read_document(path)
        document = open_document(
            original.payload, purpose="native-owner", environment=environment, context=profile_ref, storage_path=path
        )
        _record_from_document(document, environment, profile_ref)
        if is_protected(parse_private_object(original.payload)):
            return
        protected = seal_document(
            document, purpose="native-owner", environment=environment, context=profile_ref, storage_path=path
        )
        if (
            open_document(
                protected, purpose="native-owner", environment=environment, context=profile_ref, storage_path=path
            )
            != document
        ):
            raise ValueError("Credential protection verification failed")
        publish_document(path, protected, expected=original)


def _operator_credentials(args: argparse.Namespace, environment: Environment, path: Path) -> _CredentialRecord:
    if args.oauth_credentials_file is None:
        if args.expected_uid is not None or args.expected_parent_uid is not None:
            raise ValueError("stored owner records already bind the account")
        return _read_credentials(path, environment, args.profile_ref)
    if environment != "testnet" or args.expected_uid is None:
        raise ValueError("OAuth source requires Testnet and the selected account UID")
    source_path = args.oauth_credentials_file.expanduser()
    source = open_document(
        read_document(source_path).payload, purpose="bybit-credentials", environment="testnet", storage_path=source_path
    )
    key, secret = source.get("apiKey"), source.get("apiSecret")
    if source.get("env") != "testnet" or not isinstance(key, str) or not isinstance(secret, str):
        raise ValueError("OAuth credentials do not match the Testnet source")
    if "sub_member_id" in source and source["sub_member_id"] != args.expected_uid:
        raise ValueError("OAuth selected account does not match the expected Testnet UID")
    return _CredentialRecord(
        environment, args.profile_ref, args.expected_uid, args.expected_parent_uid, key, secret, _OAUTH_ORIGIN
    )


def _preflight(record: _CredentialRecord, symbol: str, *, accept_testnet_oauth_scopes: bool = False) -> None:
    profile = record.profile(accept_testnet_oauth_scopes=accept_testnet_oauth_scopes)
    environment = record.environment
    resolver = parse_profile_credential(record.frame(), record.profile_ref, environment=environment)
    transport = UrllibReadTransport(endpoint=_ENDPOINTS[environment])

    def now() -> int:
        return time.time_ns() // 1_000_000

    if environment == "demo":
        result = run_demo_preflight(profile, BybitDemoReconciliationReader(resolver, transport), symbol, now)
    else:
        result = run_testnet_preflight(profile, BybitReadOnlyProvider(resolver, transport), symbol, now)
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
    if environment == "demo" and len(args.native_symbol) != int(action is not None):
        raise ValueError("invalid Demo owner scope")
    if args.stop_symbol and (environment != "demo" or args.entry_control_socket is None):
        raise ValueError("Demo stop symbols require separate protective control")

    record = _operator_credentials(args, environment, path)
    command: list[str] = []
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
    for symbol in args.stop_symbol:
        command.append(f"--stop-symbol={symbol}")

    frames = [("--credentials-fd", record.frame(accept_testnet_oauth_scopes=args.accept_testnet_oauth_scopes))]
    if action is not None and grant is not None:
        limit = 16384 if environment == "demo" and action == "--approved-order-fd" else 4096
        frames.append((action, read_private_file(grant, limit)))
    exec_with_private_frames(_OWNER_MODULES[environment], command, frames)


class _PrivateArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.exit(2, "Invalid Bybit owner arguments. Use --help.\n")


def main(argv: Sequence[str] | None = None) -> None:
    parser = _PrivateArgumentParser(description=__doc__, allow_abbrev=False)
    subcommands = parser.add_subparsers(dest="command", required=True)
    configure = subcommands.add_parser("configure", help="create a local credential record", allow_abbrev=False)
    link = subcommands.add_parser("link-dsh", help="link an already connected DSH Testnet account", allow_abbrev=False)
    preflight = subcommands.add_parser(
        "preflight", help="verify signed account and instrument evidence", allow_abbrev=False
    )
    start = subcommands.add_parser("start", help="launch a protected native owner", allow_abbrev=False)
    protect = subcommands.add_parser(
        "protect", help="explicitly encrypt a validated existing owner record", allow_abbrev=False
    )
    for command in (configure, protect, preflight, start):
        command.add_argument("--environment", choices=("demo", "testnet"), required=True)
        command.add_argument("--profile-ref", required=True)
    configure.add_argument("--credentials-file", type=Path, help="owner-only local record outside the checkout")
    protect.add_argument("--credentials-file", type=Path, help="existing owner-only record to protect atomically")
    configure.add_argument("--expected-uid", required=True)
    configure.add_argument("--expected-parent-uid")
    link.add_argument("--environment", choices=("testnet",), default="testnet")
    link.add_argument("--profile-ref", required=True)
    link.add_argument("--expected-uid", required=True, help="the connected Bybit Testnet AI sub-account UID")
    link.add_argument("--expected-parent-uid")
    link.set_defaults(credentials_file=None)
    for command in (preflight, start):
        sources = command.add_mutually_exclusive_group()
        sources.add_argument("--credentials-file", type=Path, help="owner-only local record outside the checkout")
        sources.add_argument("--oauth-credentials-file", type=Path, help="existing selected Testnet OAuth credentials")
        command.add_argument("--expected-uid", help="independently selected Testnet UID for the OAuth source")
        command.add_argument("--expected-parent-uid", help="expected parent UID for the OAuth source, if required")
        command.add_argument(
            "--accept-testnet-oauth-scopes",
            action="store_true",
            help="operator approval to use reviewed Bybit OAuth scopes for this Testnet validation launch",
        )
    preflight.add_argument("--symbol", required=True)
    database = start.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service")
    start.add_argument("--session", required=True)
    start.add_argument("--account-ref", required=True)
    start.add_argument("--status-capability-socket", type=Path, required=True)
    start.add_argument("--status-port", type=int)
    start.add_argument("--entry-control-socket", type=Path, help="optional separate Testnet or Demo protective control")
    start.add_argument("--stop-symbol", action="append", default=[], help="Demo managed-order cancellation scope only")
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
        if args.command in {"configure", "link-dsh"}:
            ProfileBinding(
                ref, args.expected_uid, args.expected_parent_uid, environment, "linear", _ENDPOINTS[environment].value
            )
            if path.exists() or path.is_symlink():
                raise FileExistsError

            def persist(key: str, secret: str) -> None:
                origin = _OAUTH_ORIGIN if args.command == "link-dsh" else None
                _CredentialRecord(
                    environment, ref, args.expected_uid, args.expected_parent_uid, key, secret, origin
                ).persist(path)

            if args.command == "link-dsh":
                if not sys.stdin.isatty() or not sys.stdout.isatty():
                    raise ValueError("An interactive terminal is required")
                receive_bybit_owner_grant(
                    args.expected_uid,
                    lambda code: print(f"DSH Settings link code: {code}", flush=True),
                    persist,
                    environment="testnet",
                )
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    persist(getpass.getpass("Bybit API Key: "), getpass.getpass("Bybit API Secret: "))
            print("Bybit owner credential record created.")
        elif args.command == "protect":
            _protect_credentials(path, environment, ref)
            print("Bybit owner credential record protected.")
        elif args.command == "preflight":
            _preflight(
                _operator_credentials(args, environment, path),
                args.symbol,
                accept_testnet_oauth_scopes=args.accept_testnet_oauth_scopes,
            )
        else:
            _launch(args, environment, path)
    except FileExistsError:
        parser.exit(2, "A Bybit owner credential record already exists. Choose a new file or profile reference.\n")
    except (OSError, TypeError, ValueError, EOFError, RecursionError, getpass.GetPassWarning, KeyboardInterrupt):
        parser.exit(2, "Bybit owner setup failed. Check local files, account binding, and launch arguments.\n")


if __name__ == "__main__":
    main()
