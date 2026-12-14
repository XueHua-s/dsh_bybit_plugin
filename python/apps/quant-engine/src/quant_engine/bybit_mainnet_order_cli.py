"""Submit a reviewed Mainnet IOC limit or look up its receipt through the local owner."""

import argparse
import sys
from contextlib import closing
from decimal import Decimal
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from pydantic import TypeAdapter, ValidationError

from .bybit_mainnet_control_api import MainnetOrderOutcome, MainnetSubmitRequest
from .local_capability import read_local_capability
from .paper_api_models import Opaque

_ORDERS = "/api/v1/mainnet/orders"
_MAX_RECEIPT_BYTES = 16_384
_IDENTITY = TypeAdapter(Opaque)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("submit", "receipt"))
    parser.add_argument("--origin", default="http://127.0.0.1:8768")
    parser.add_argument("--order-socket", type=Path, required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--symbol")
    parser.add_argument("--side", choices=("buy", "sell"))
    parser.add_argument("--quantity")
    parser.add_argument("--limit-price")
    args = parser.parse_args()

    terms = (args.symbol, args.side, args.quantity, args.limit_price)
    submitting = args.action == "submit"
    if submitting and (not sys.stdin.isatty() or None in terms):
        parser.error("submit requires an interactive terminal and all four order terms")
    if not submitting and any(term is not None for term in terms):
        parser.error("receipt accepts the original request ID without order terms")

    try:
        session = _IDENTITY.validate_python(args.session)
        request_id = _IDENTITY.validate_python(args.request_id)
        order = (
            MainnetSubmitRequest.model_validate(
                {
                    "environment": "mainnet",
                    "session_id": session,
                    "request_id": request_id,
                    "symbol": args.symbol,
                    "side": args.side,
                    "quantity": args.quantity,
                    "limit_price": args.limit_price,
                }
            )
            if submitting
            else None
        )
    except ValidationError:
        parser.error("invalid Mainnet session, request ID or order terms")

    if order is not None:
        if Decimal(order.quantity) <= 0 or Decimal(order.limit_price) <= 0:
            parser.error("quantity and limit price must be positive decimals")
        print(f"BYBIT MAINNET IOC limit | session {session} | request {request_id}")
        print(f"{order.side.upper()} {order.quantity} {order.symbol} at {order.limit_price} USDT")
        try:
            confirmed = input(f"Type SUBMIT {request_id} to send this order: ") == f"SUBMIT {request_id}"
        except (EOFError, KeyboardInterrupt):
            confirmed = False
        print()
        if not confirmed:
            parser.exit(1, "Order cancelled locally.\n")

    try:
        capability = read_local_capability(args.order_socket, args.origin, session, "mainnet")
        origin = urlsplit(args.origin)
        if origin.hostname is None:
            raise ValueError("invalid_origin")
        headers = {"Authorization": f"Bearer {capability}"}
        with closing(HTTPConnection(origin.hostname, origin.port, timeout=5)) as client:
            if order is None:
                query = urlencode({"request_id": request_id})
                client.request("GET", f"{_ORDERS}/by-request?{query}", headers=headers)
            else:
                client.request(
                    "POST", _ORDERS, order.model_dump_json(), {**headers, "Content-Type": "application/json"}
                )
            response = client.getresponse()
            if order is None and response.status == 404:
                parser.exit(1, f"No committed receipt for {request_id}.\n")
            if response.status != 200:
                parser.exit(1, f"Owner returned HTTP {response.status} for {request_id}. Query the original receipt.\n")
            body = response.read(_MAX_RECEIPT_BYTES + 1)
        if len(body) > _MAX_RECEIPT_BYTES:
            raise ValueError("invalid_receipt")
        receipt = MainnetOrderOutcome.model_validate_json(body)
        payload = receipt.model_dump_json()
        if receipt.session_id != session or receipt.request_id != request_id or capability in payload:
            raise ValueError("invalid_receipt_scope")
    except (HTTPException, OSError, ValueError, KeyboardInterrupt):
        parser.exit(1, f"Owner receipt unavailable for {request_id}. Query the original request before retrying.\n")

    print(payload)
    if receipt.outcome in {"refused", "uncertain"}:
        parser.exit(1)


if __name__ == "__main__":
    main()
