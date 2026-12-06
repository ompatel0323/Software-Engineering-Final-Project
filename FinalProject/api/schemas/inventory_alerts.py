from datetime import datetime

from pydantic import BaseModel, ConfigDict


class InventoryShortageAlertUpdate(BaseModel):
    acknowledged: bool


class InventoryShortageAlertResponse(BaseModel):
    id: int
    ingredient: str
    required_amount: int
    available_amount: int
    unit: str
    created_at: datetime
    acknowledged: bool

    model_config = ConfigDict(from_attributes=True)
