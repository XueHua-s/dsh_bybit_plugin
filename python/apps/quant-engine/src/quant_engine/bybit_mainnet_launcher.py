"""Launch signed Mainnet preflight or the protected owner from a private local credential source."""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from .bybit_mainnet_bootstrap import _OperatorArguments, add_mainnet_binding_arguments, add_mainnet_owner_arguments
from .bybit_private_frame import (
    exec_with_private_frames,
    parse_profile_credential,
    read_private_file,
)
from .credential_encryption import open_document
from .credential_files import read_document


def _credential_frame(args: argparse.Namespace) -> bytes:
    path = args.credentials_file.expanduser()
    source = open_document(
        read_document(path).payload, purpose="bybit-credentials", environment="live", storage_path=path
    )
    if source.get("env") != "live":
        raise ValueError("Mainnet credential source required")
    if "sub_member_id" in source and str(source["sub_member_id"]) != args.expected_uid:
        raise ValueError("credential source does not match the bound subaccount")
    frame = json.dumps(
        {
            "environment": "mainnet",
            "profile_ref": args.profile_ref,
            "api_key": source.get("apiKey"),
            "api_secret": source.get("apiSecret"),
        },
        separators=(",", ":"),
    ).encode()
    parse_profile_credential(frame, args.profile_ref, environment="mainnet")
    return frame


def main(argv: Sequence[str] | None = None) -> None:
    parser = _OperatorArguments(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser("preflight", help="verify signed account evidence", allow_abbrev=False)
    start = commands.add_parser("start", help="launch the protected native owner", allow_abbrev=False)
    for command in (preflight, start):
        add_mainnet_binding_arguments(command)
        command.add_argument("--credentials-file", type=Path, required=True, help="owner-only live credential source")
    add_mainnet_owner_arguments(start)
    start.add_argument("--control-policy-file", type=Path, help="owner-only operator policy")
    args = parser.parse_args(argv)

    try:
        frame = _credential_frame(args)
        frames = [("--credentials-fd", frame)]
        module = "quant_engine.bybit_mainnet_bootstrap"
        if args.command == "start":
            module = "quant_engine.bybit_mainnet_owner"
            if args.control_policy_file is not None:
                frames.append(("--control-policy-fd", read_private_file(args.control_policy_file.expanduser(), 16_384)))

        launcher_fields = {"command", "credentials_file", "control_policy_file", "symbol"}
        arguments = [
            f"--{name.replace('_', '-')}={value}"
            for name, value in vars(args).items()
            if name not in launcher_fields and value is not None
        ]
        arguments.extend(f"--symbol={symbol}" for symbol in args.symbol)
        exec_with_private_frames(module, arguments, frames)
    except (OSError, TypeError, ValueError, RecursionError):
        parser.exit(2, "Mainnet launcher rejected the local credential source or launch arguments.\n")


if __name__ == "__main__":
    main()
