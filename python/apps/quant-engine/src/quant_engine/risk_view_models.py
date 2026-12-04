"""Risk dashboard values shared by paper and exchange-owner projections."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

RiskCounter = Annotated[int, Field(ge=0, le=2**53 - 1)]
RiskNumber = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]{0,64})(\.[0-9]{1,36})?$")]


class RiskView(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ObservedRiskLimits(RiskView):
    max_position_usdt: RiskNumber
    max_leverage: RiskNumber
    max_daily_loss_fraction: RiskNumber
    max_drawdown_fraction: RiskNumber
    max_account_exposure_usdt: RiskNumber


class ObservedRiskExposure(RiskView):
    position_count: RiskCounter
    gross_position_usdt: RiskNumber
    net_position_usdt: RiskNumber
    reserved_usdt: RiskNumber | None
    equity_usdt: RiskNumber | None
    daily_loss_usdt: RiskNumber | None
    drawdown_usdt: RiskNumber | None


def risk_number(value: Decimal) -> str:
    if not value:
        return "0"
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
