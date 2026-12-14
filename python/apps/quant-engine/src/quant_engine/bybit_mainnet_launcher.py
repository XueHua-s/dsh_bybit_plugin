"""Link a local Mainnet credential or launch signed preflight and the protected owner."""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from hmac import compare_digest
from pathlib import Path

from quant_execution.bybit_preflight import BybitRestEndpoint, ProfileBinding

from .bybit_mainnet_bootstrap import _OperatorArguments, add_mainnet_binding_arguments, add_mainnet_owner_arguments
from .bybit_owner_handoff import receive_bybit_owner_grant
from .bybit_private_frame import (
    exec_with_private_frames,
    parse_profile_credential,
    read_private_file,
)
from .credential_encryption import open_document, seal_document
from .credential_files import publish_document, read_document, record_lock


class _RetiredSigningKey(ValueError):
    """The replacement selection still contains the retired API key."""


def _mainnet_frame(profile_ref: str, api_key: object, api_secret: object) -> bytes:
    frame = json.dumps(
        {"environment": "mainnet", "profile_ref": profile_ref, "api_key": api_key, "api_secret": api_secret},
        separators=(",", ":"),
    ).encode()
    parse_profile_credential(frame, profile_ref, environment="mainnet")
    return frame


def _read_mainnet_credential(path: Path, expected_uid: str, profile_ref: str) -> tuple[str, bytes]:
    path = path.expanduser()
    source = open_document(
        read_document(path).payload, purpose="bybit-credentials", environment="live", storage_path=path
    )
    if source.get("env") != "live":
        raise ValueError("Mainnet credential source required")
    if "sub_member_id" in source and str(source["sub_member_id"]) != expected_uid:
        raise ValueError("credential source does not match the bound subaccount")
    api_key = source.get("apiKey")
    if not isinstance(api_key, str):
        raise TypeError("Mainnet signing key required")
    return api_key, _mainnet_frame(profile_ref, api_key, source.get("apiSecret"))


def _credential_frame(args: argparse.Namespace, *, retired_path: Path | None = None) -> bytes:
    api_key, frame = _read_mainnet_credential(args.credentials_file, args.expected_uid, args.profile_ref)
    if retired_path is not None:
        retired_key = _read_mainnet_credential(retired_path, args.expected_uid, args.profile_ref)[0]
        if compare_digest(api_key.encode(), retired_key.encode()):
            raise _RetiredSigningKey
    return frame


def _link_dsh(args: argparse.Namespace) -> None:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError("An interactive terminal is required")
    path = args.credentials_file.expanduser()
    profile = ProfileBinding(
        args.profile_ref, args.expected_uid, None, "mainnet", "linear", BybitRestEndpoint.MAINNET.value
    )
    if os.path.lexists(path):
        raise FileExistsError

    def persist(api_key: str, api_secret: str) -> None:
        _mainnet_frame(profile.profile_ref, api_key, api_secret)
        selection: dict[str, object] = {
            "env": "live",
            "sub_member_id": profile.expected_uid,
            "apiKey": api_key,
            "apiSecret": api_secret,
        }
        with record_lock(path):
            if os.path.lexists(path):
                raise FileExistsError
            protected = seal_document(selection, purpose="bybit-credentials", environment="live", storage_path=path)
            if (
                open_document(protected, purpose="bybit-credentials", environment="live", storage_path=path)
                != selection
            ):
                raise ValueError("Credential protection verification failed")
            publish_document(path, protected)

    receive_bybit_owner_grant(
        profile.expected_uid,
        lambda code: print(f"DSH Settings link code: {code}", flush=True),
        persist,
        environment="live",
    )
    print("Mainnet owner credential record created.")


def main(argv: Sequence[str] | None = None) -> None:
    parser = _OperatorArguments(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser("preflight", help="verify signed account evidence", allow_abbrev=False)
    start = commands.add_parser("start", help="launch the protected native owner", allow_abbrev=False)
    link = commands.add_parser(
        "link-dsh", help="link an already connected local DSH Mainnet account", allow_abbrev=False
    )
    link.add_argument("--expected-uid", required=True, help="independently verified Bybit AI subaccount UID")
    link.add_argument("--profile-ref", required=True)
    for command in (preflight, start, link):
        command.add_argument("--credentials-file", type=Path, required=True, help="owner-only live credential source")
    for command in (preflight, start):
        add_mainnet_binding_arguments(command)
        command.add_argument(
            "--replaces-credentials-file", type=Path, help="owner-only retired Mainnet credential record for comparison"
        )
    add_mainnet_owner_arguments(start)
    start.add_argument("--control-policy-file", type=Path, help="owner-only operator policy")
    args = parser.parse_args(argv)

    try:
        if args.command == "link-dsh":
            _link_dsh(args)
            return
        frame = _credential_frame(args, retired_path=args.replaces_credentials_file)
        frames = [("--credentials-fd", frame)]
        module = "quant_engine.bybit_mainnet_bootstrap"
        if args.command == "start":
            module = "quant_engine.bybit_mainnet_owner"
            if args.manual_approval_symbol is not None:
                if len(args.manual_approval_symbol) != 1:
                    raise ValueError("one manual approval symbol required")
                args.manual_approval_symbol = args.manual_approval_symbol[0]
            if args.control_policy_file is not None:
                frames.append(("--control-policy-fd", read_private_file(args.control_policy_file.expanduser(), 16_384)))

        launcher_fields = {"command", "credentials_file", "replaces_credentials_file", "control_policy_file", "symbol"}
        arguments = [
            f"--{name.replace('_', '-')}={value}"
            for name, value in vars(args).items()
            if name not in launcher_fields and value is not None
        ]
        arguments.extend(f"--symbol={symbol}" for symbol in args.symbol)
        exec_with_private_frames(module, arguments, frames)
    except _RetiredSigningKey:
        parser.exit(2, "Mainnet launcher refused the retired Bybit signing key.\n")
    except (OSError, TypeError, ValueError, RecursionError, KeyboardInterrupt):
        parser.exit(2, "Mainnet launcher rejected the local credential source or launch arguments.\n")


if __name__ == "__main__":
    main()
