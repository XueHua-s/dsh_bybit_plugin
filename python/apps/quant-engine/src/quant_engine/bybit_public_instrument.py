"""Decode the narrow instrument fields from Bybit's credential-free Testnet feed."""

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Annotated, Literal, Self
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field, model_validator
from quant_execution.bybit_preflight import ProviderUnavailable
from quant_execution.bybit_read_transport import TESTNET_ENDPOINT, ReadTransport, UrllibReadTransport
from quant_execution.bybit_report_reader import parse_v5_result

type InstrumentCategory = Literal["linear", "spot"]
_Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9]{2,32}$")]
_Asset = Annotated[str, Field(pattern=r"^[A-Z0-9]{1,24}$")]
_Size = Annotated[str, Field(pattern=r"^(?:[1-9][0-9]*(?:\.[0-9]*[1-9])?|0\.[0-9]*[1-9])$", max_length=40)]
_DECIMAL_WIRE = re.compile(r"[0-9]{1,18}(?:\.[0-9]{1,18})?\Z")
_URL = TESTNET_ENDPOINT + "/v5/market/instruments-info"


class PublicInstrument(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")

    category: InstrumentCategory
    symbol: _Symbol
    status: Literal["PreLaunch", "PendingOpen", "Trading", "Delivering", "Closed"]
    base_asset: _Asset
    quote_asset: _Asset
    tick_size: _Size
    quantity_step: _Size
    quote_step: _Size | None
    minimum_quantity: _Size | None
    minimum_notional: _Size
    maximum_limit_quantity: _Size
    maximum_market_quantity: _Size
    funding_interval_minutes: int | None = Field(ge=1, le=1440)

    @model_validator(mode="after")
    def scope_and_precision(self) -> Self:
        if self.symbol != self.base_asset + self.quote_asset:
            raise ValueError("instrument_identity_invalid")
        if self.category == "spot":
            if (
                self.quote_step is None
                or self.minimum_quantity is not None
                or self.funding_interval_minutes is not None
            ):
                raise ValueError("instrument_spot_rules_invalid")
            return self
        if (
            self.quote_asset != "USDT"
            or self.quote_step is not None
            or self.minimum_quantity is None
            or self.funding_interval_minutes is None
        ):
            raise ValueError("instrument_perpetual_rules_invalid")
        step = Decimal(self.quantity_step)
        minimum, limit, market = map(
            Decimal, (self.minimum_quantity, self.maximum_limit_quantity, self.maximum_market_quantity)
        )
        if minimum > min(limit, market) or any(amount % step for amount in (minimum, limit, market)):
            raise ValueError("instrument_quantity_grid_invalid")
        return self


def _number(raw: object) -> str:
    if not isinstance(raw, str) or _DECIMAL_WIRE.fullmatch(raw) is None or Decimal(raw) <= 0:
        raise ProviderUnavailable("instrument_numeric_field_invalid")
    plain = format(Decimal(raw), "f")
    return plain.rstrip("0").rstrip(".") if "." in plain else plain


def _decode(result: Mapping[str, object], category: InstrumentCategory, symbol: str) -> PublicInstrument:
    rows = result.get("list")
    if result.get("category") != category or not isinstance(rows, list) or len(rows) != 1:
        raise ProviderUnavailable("instrument_result_invalid")
    row = rows[0]
    if not isinstance(row, Mapping) or row.get("symbol") != symbol:
        raise ProviderUnavailable("instrument_symbol_invalid")
    price, lots = row.get("priceFilter"), row.get("lotSizeFilter")
    if not isinstance(price, Mapping) or not isinstance(lots, Mapping):
        raise ProviderUnavailable("instrument_rules_unavailable")
    spot = category == "spot"
    if not spot and (row.get("contractType") != "LinearPerpetual" or row.get("settleCoin") != "USDT"):
        raise ProviderUnavailable("instrument_perpetual_required")
    return PublicInstrument.model_validate(
        {
            "category": category,
            "symbol": symbol,
            "status": row.get("status"),
            "base_asset": row.get("baseCoin"),
            "quote_asset": row.get("quoteCoin"),
            "tick_size": _number(price.get("tickSize")),
            "quantity_step": _number(lots.get("basePrecision" if spot else "qtyStep")),
            "quote_step": _number(lots.get("quotePrecision")) if spot else None,
            "minimum_quantity": None if spot else _number(lots.get("minOrderQty")),
            "minimum_notional": _number(lots.get("minOrderAmt" if spot else "minNotionalValue")),
            "maximum_limit_quantity": _number(lots.get("maxLimitOrderQty" if spot else "maxOrderQty")),
            "maximum_market_quantity": _number(lots.get("maxMarketOrderQty" if spot else "maxMktOrderQty")),
            "funding_interval_minutes": None if spot else row.get("fundingInterval"),
        }
    )


class BybitPublicInstrumentReader:
    def __init__(self, transport: ReadTransport | None = None) -> None:
        self._transport = UrllibReadTransport(max_response_bytes=32_768) if transport is None else transport

    def read(self, category: InstrumentCategory, symbol: str) -> PublicInstrument:
        if category not in {"spot", "linear"} or re.fullmatch(r"[A-Z0-9]{2,32}", symbol) is None:
            raise ValueError("instrument_scope_invalid")
        raw = self._transport.get(_URL, urlencode({"category": category, "symbol": symbol}), {}, 2.5)
        return _decode(parse_v5_result(raw), category, symbol)
