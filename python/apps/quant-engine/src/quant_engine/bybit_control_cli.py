"""Emergency control for a trusted Testnet operator without using venue credentials."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from time import time_ns

from quant_data.migrations import revision_is_at_least
from quant_data.native_entry_control import NativeEntryControl
from sqlalchemy.orm import sessionmaker

from .bybit_database import POSTGRES_TESTNET_REVISION, open_bybit_database
from .bybit_entry_gate import BybitEntryGate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "freeze", "stop", "resume"))
    database = parser.add_mutually_exclusive_group(required=True)
    database.add_argument("--database", type=Path)
    database.add_argument("--postgres-service", help="libpq service for the migrated Testnet ledger")
    parser.add_argument("--session", required=True)
    parser.add_argument("--account-ref", required=True)
    parser.add_argument("--request-id")
    parser.add_argument("--expected-revision", type=int)
    args = parser.parse_args()
    request_id: str | None = args.request_id
    if args.action == "status" and (request_id is not None or args.expected_revision is not None):
        parser.error("status does not take a request ID or revision")
    if args.action != "status" and request_id is None:
        parser.error("an explicit request ID is required")
    try:
        target = args.postgres_service if args.postgres_service is not None else args.database
        with open_bybit_database(target) as storage:
            revision = "0007_native_execution_state" if isinstance(target, Path) else POSTGRES_TESTNET_REVISION
            with storage.engine.connect() as connection:
                if not revision_is_at_least(connection, revision):
                    raise ValueError("native Testnet schema required")
            control = NativeEntryControl(sessionmaker(storage.engine), args.session, args.account_ref)
            gate = BybitEntryGate(storage.gate, control)
            with gate.serialized(wait_seconds=5) as window:
                if args.action == "status":
                    state = window.control.state()
                    detail: dict[str, object] = {
                        "state": asdict(state),
                        "managed_pending": len(window.control.pending(state)),
                    }
                else:
                    assert request_id is not None
                    mode = "open" if args.action == "resume" else args.action
                    receipt = window.control.change(
                        mode, request_id, time_ns(), expected_revision=args.expected_revision
                    )
                    detail = asdict(receipt)
            print(json.dumps({"environment": "testnet", **detail}, separators=(",", ":")), flush=True)
    except Exception:  # noqa: BLE001 - operator status never returns raw database paths or contents
        print("Testnet entry control command refused", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
