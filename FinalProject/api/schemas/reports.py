from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class SalesPeriod(BaseModel):
    period: str
    food_revenue: Decimal
    order_revenue: Decimal
    order_count: int


class SalesReport(BaseModel):
    start_date: date | None
    end_date: date | None
    period: Literal["day", "month", "year"]
    total_food_revenue: Decimal
    total_order_revenue: Decimal
    order_count: int
    sales: list[SalesPeriod]
