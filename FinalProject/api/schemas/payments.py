from typing import Optional
from pydantic import BaseModel, ConfigDict

class PaymentBase(BaseModel):
    order_id: int
    card_information: Optional[str] = None
    transaction_status: str
    payment_type: str

class PaymentCreate(PaymentBase):
    pass

class PaymentUpdate(BaseModel):
    card_information: Optional[str] = None
    transaction_status: Optional[str] = None
    payment_type: Optional[str] = None

class Payment(PaymentBase):
    id: int
    model_config = ConfigDict(from_attributes=True)