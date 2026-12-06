from typing import Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class OrderDetailBase(BaseModel):
    order_id: int
    menu_item_id: int
    amount: int = Field(gt=0)
    item_price: Decimal = Field(ge=0)

class OrderDetailCreate(OrderDetailBase):
    pass

class OrderDetailUpdate(BaseModel):
    menu_item_id: Optional[int] = None
    amount: Optional[int] = Field(default=None, gt=0)
    item_price: Optional[Decimal] = Field(default=None, ge=0)

    @field_validator("menu_item_id", "amount", "item_price")
    @classmethod
    def reject_null_updates(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value

class OrderDetail(OrderDetailBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
