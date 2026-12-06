from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from .order_details import OrderDetail


class OrderBase(BaseModel):
    customer_id: int
    promotion_id: Optional[int] = None
    tracking_number: str
    order_status: str = "Pending"
    total_price: Decimal


class OrderCreate(OrderBase):
    tracking_number: Optional[str] = None


class OrderUpdate(BaseModel):
    promotion_id: Optional[int] = None
    order_status: Optional[str] = None
    total_price: Optional[Decimal] = None


class Order(OrderBase):
    id: int
    order_date: datetime
    order_details: list[OrderDetail] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class GuestOrderItemCreate(BaseModel):
    menu_item_id: int
    amount: int = Field(gt=0)


class GuestCheckoutCreate(BaseModel):
    name: str
    phone: str
    address: str
    email: Optional[str] = None
    promotion_id: Optional[int] = None
    promotion_code: Optional[str] = None
    items: list[GuestOrderItemCreate] = Field(min_length=1)


class OrderTrackingResponse(BaseModel):
    id: int
    tracking_number: str
    order_status: str
    order_date: datetime
    total_price: Decimal
    order_details: list[OrderDetail] = Field(default_factory=list)
    model_config = ConfigDict(from_attributes=True)


class OrderStatusUpdate(BaseModel):
    order_status: str
