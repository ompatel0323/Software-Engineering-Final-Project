from typing import Optional
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class PromotionBase(BaseModel):
    promotion_code: str = Field(min_length=1, max_length=50)
    discount_amount: Decimal = Field(ge=0)
    expiration_date: datetime

    @field_validator("promotion_code")
    @classmethod
    def normalize_promotion_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("promotion_code cannot be blank")
        return normalized

class PromotionCreate(PromotionBase):
    pass

class PromotionUpdate(BaseModel):
    promotion_code: Optional[str] = Field(default=None, min_length=1, max_length=50)
    discount_amount: Optional[Decimal] = Field(default=None, ge=0)
    expiration_date: Optional[datetime] = None

    @field_validator("promotion_code")
    @classmethod
    def normalize_updated_promotion_code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("promotion_code cannot be blank")
        return normalized

class Promotion(PromotionBase):
    id: int
    model_config = ConfigDict(from_attributes=True)