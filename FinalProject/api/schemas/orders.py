from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict

class OrderBase(BaseModel):
    customer_id: int
    promotion_id: Optional[int] = None
    tracking_number: str
    order_status: str = "Pending"
    total_price: Decimal

class OrderCreate(OrderBase):
    pass

class OrderUpdate(BaseModel):
    promotion_id: Optional[int] = None
    order_status: Optional[str] = None
    total_price: Optional[Decimal] = None

class Order(OrderBase):
    id: int
    order_date: datetime
    model_config = ConfigDict(from_attributes=True)