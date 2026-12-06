from typing import Optional
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field

class MenuItemBase(BaseModel):
    dish_name: str
    ingredients: Optional[str] = None
    price: Decimal = Field(ge=0)
    calories: Optional[int] = None
    food_category: str

class MenuItemCreate(MenuItemBase):
    pass

class MenuItemUpdate(BaseModel):
    dish_name: Optional[str] = None
    ingredients: Optional[str] = None
    price: Optional[Decimal] = Field(default=None, ge=0)
    calories: Optional[int] = None
    food_category: Optional[str] = None

class MenuItem(MenuItemBase):
    id: int
    model_config = ConfigDict(from_attributes=True)