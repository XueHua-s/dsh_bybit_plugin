"""Common conservative USDT valuation for native risk reservations."""

from decimal import ROUND_CEILING, Context, Decimal, localcontext

from .commands import decimal_text

_NOTIONAL_PRECISION = Decimal("0.000000000000000001")


def reservation_notional(quantity: Decimal, price: Decimal) -> str:
    with localcontext(Context(prec=100)):
        # Two exact venue amounts can have more fractional digits than the ledger.
        amount = (quantity * price).quantize(_NOTIONAL_PRECISION, rounding=ROUND_CEILING)
    return decimal_text(amount)
