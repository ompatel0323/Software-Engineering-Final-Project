from typing import Optional
from pydantic import BaseModel, ConfigDict

class CustomerBase(BaseModel):
    name: str
    email: Optional[str] = None
    phone: str
    address: str

class CustomerCreate(CustomerBase):
    pass

class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None

class Customer(CustomerBase):
    id: int
    model_config = ConfigDict(from_attributes=True)