from typing import Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict

class OrderDetailBase(BaseModel):
    order_id: int
    menu_item_id: int
    amount: int
    item_price: Decimal

class OrderDetailCreate(OrderDetailBase):
    pass

class OrderDetailUpdate(BaseModel):
    menu_item_id: Optional[int] = None
    amount: Optional[int] = None
    item_price: Optional[Decimal] = None

class OrderDetail(OrderDetailBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
