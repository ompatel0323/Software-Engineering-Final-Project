from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

class ReviewCreate(BaseModel):
    customer_id: int
    order_id: int
    menu_item_id: int
    review_text: Optional[str] = None
    score: int = Field(ge=1, le=5)

class ReviewUpdate(BaseModel):
    review_text: Optional[str] = None
    score: Optional[int] = Field(default=None, ge=1, le=5)

class Review(BaseModel):
    id: int
    customer_id: int
    order_id: int
    menu_item_id: Optional[int] = None
    review_text: Optional[str] = None
    score: int
    model_config = ConfigDict(from_attributes=True)