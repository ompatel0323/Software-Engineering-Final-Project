from typing import Optional
from pydantic import BaseModel, ConfigDict, Field

class RecipeBase(BaseModel):
    menu_item_id: int
    resource_id: int
    amount_required: int = Field(gt=0)

class RecipeCreate(RecipeBase):
    pass

class RecipeUpdate(BaseModel):
    menu_item_id: Optional[int] = None
    resource_id: Optional[int] = None
    amount_required: Optional[int] = Field(default=None, gt=0)

class Recipe(RecipeBase):
    id: int
    model_config = ConfigDict(from_attributes=True)