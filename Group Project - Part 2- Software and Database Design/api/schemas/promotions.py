from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict

class PromotionBase(BaseModel):
    promotion_code: str
    discount_amount: Decimal
    expiration_date: datetime

class PromotionCreate(PromotionBase):
    pass

class PromotionUpdate(BaseModel):
    promotion_code: Optional[str] = None
    discount_amount: Optional[Decimal] = None
    expiration_date: Optional[datetime] = None

class Promotion(PromotionBase):
    id: int
    model_config = ConfigDict(from_attributes=True)