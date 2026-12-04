"""Decode optional economics from signed executions without changing order validity."""

import re
from decimal import Decimal

from quant_data.commands import decimal_text

_AMOUNT = re.compile(r"-?[0-9]{1,31}(?:\.[0-9]{1,18})?\Z")
_ASSET = re.compile(r"[A-Z0-9]{1,16}\Z")


def reported_execution_fee(amount: object, currency: object) -> tuple[str, str | None] | None:
    if not isinstance(amount, str) or _AMOUNT.fullmatch(amount) is None:
        return None
    value = Decimal(amount)
    try:
        text = decimal_text(value.copy_abs())
    except ValueError:
        return None
    asset = currency if isinstance(currency, str) and _ASSET.fullmatch(currency) else None
    return ("-" + text if value < 0 else text), asset
