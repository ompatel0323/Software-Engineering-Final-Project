from typing import Optional
from pydantic import BaseModel, ConfigDict

class ReviewBase(BaseModel):
    customer_id: int
    order_id: int
    review_text: Optional[str] = None
    score: int

class ReviewCreate(ReviewBase):
    pass

class ReviewUpdate(BaseModel):
    review_text: Optional[str] = None
    score: Optional[int] = None

class Review(ReviewBase):
    id: int
    model_config = ConfigDict(from_attributes=True)