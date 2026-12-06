from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MenuCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None


class MenuCategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None


class MenuCategoryOut(ORMModel):
    id: int
    name: str
    description: str | None


class MenuItemCreate(BaseModel):
    category_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    is_vegetarian: bool = False
    is_available: bool = True


class MenuItemUpdate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    price: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    is_vegetarian: bool | None = None
    is_available: bool | None = None


class MenuItemOut(ORMModel):
    id: int
    category_id: int
    name: str
    description: str | None
    price: Decimal
    is_vegetarian: bool
    is_available: bool
    created_at: datetime


class PromoCodeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=50)
    discount_percent: Decimal | None = Field(
        default=None, gt=0, le=100, max_digits=5, decimal_places=2
    )
    discount_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    expires_at: datetime | None = None
    is_active: bool = True


class PromoCodeUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    discount_percent: Decimal | None = Field(
        default=None, gt=0, le=100, max_digits=5, decimal_places=2
    )
    discount_amount: Decimal | None = Field(
        default=None, gt=0, max_digits=10, decimal_places=2
    )
    expires_at: datetime | None = None
    is_active: bool | None = None


class PromoCodeOut(ORMModel):
    id: int
    code: str
    discount_percent: Decimal | None
    discount_amount: Decimal | None
    expires_at: datetime | None
    is_active: bool


class CheckoutItem(BaseModel):
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class CheckoutCreate(BaseModel):
    guest_name: str = Field(min_length=1, max_length=150)
    guest_contact: str = Field(min_length=1, max_length=255)
    order_type: Literal["takeout", "delivery"] = "takeout"
    delivery_address: str | None = Field(default=None, max_length=500)
    promo_code: str | None = Field(default=None, max_length=50)
    items: list[CheckoutItem] = Field(min_length=1)


class OrderUpdate(BaseModel):
    guest_name: str | None = Field(default=None, min_length=1, max_length=150)
    guest_contact: str | None = Field(default=None, min_length=1, max_length=255)
    order_type: Literal["takeout", "delivery"] | None = None
    delivery_address: str | None = Field(default=None, max_length=500)
    status: Literal[
        "pending", "preparing", "out_for_delivery", "completed", "cancelled"
    ] | None = None
    promo_code: str | None = Field(default=None, max_length=50)
    items: list[CheckoutItem] | None = Field(default=None, min_length=1)


class OrderItemOut(ORMModel):
    id: int
    order_id: int
    menu_item_id: int
    quantity: int
    unit_price: Decimal


class OrderOut(ORMModel):
    id: int
    tracking_number: str
    guest_name: str
    guest_contact: str
    order_type: str
    delivery_address: str | None
    status: str
    promo_code_id: int | None
    subtotal: Decimal
    discount_total: Decimal
    total_amount: Decimal
    created_at: datetime
    items: list[OrderItemOut] = Field(default_factory=list)


class OrderItemCreate(BaseModel):
    order_id: int = Field(gt=0)
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class OrderItemUpdate(BaseModel):
    order_id: int | None = Field(default=None, gt=0)
    menu_item_id: int | None = Field(default=None, gt=0)
    quantity: int | None = Field(default=None, gt=0)


class PaymentCreate(BaseModel):
    order_id: int = Field(gt=0)
    method: str = Field(min_length=1, max_length=40)
    amount: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    status: Literal["pending", "paid", "failed", "refunded"] = "pending"
    paid_at: datetime | None = None


class PaymentUpdate(BaseModel):
    order_id: int | None = Field(default=None, gt=0)
    method: str | None = Field(default=None, min_length=1, max_length=40)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=10, decimal_places=2)
    status: Literal["pending", "paid", "failed", "refunded"] | None = None
    paid_at: datetime | None = None


class PaymentOut(ORMModel):
    id: int
    order_id: int
    method: str
    amount: Decimal
    status: str
    paid_at: datetime | None


class ReviewCreate(BaseModel):
    menu_item_id: int = Field(gt=0)
    order_id: int = Field(gt=0)
    customer_name: str = Field(min_length=1, max_length=150)
    rating: int = Field(ge=1, le=5)
    comment: str | None = None
    is_complaint: bool = False


class ReviewUpdate(BaseModel):
    menu_item_id: int | None = Field(default=None, gt=0)
    order_id: int | None = Field(default=None, gt=0)
    customer_name: str | None = Field(default=None, min_length=1, max_length=150)
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = None
    is_complaint: bool | None = None


class ReviewOut(ORMModel):
    id: int
    menu_item_id: int
    order_id: int
    customer_name: str
    rating: int
    comment: str | None
    is_complaint: bool
    created_at: datetime


class IngredientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    unit: str = Field(min_length=1, max_length=30)
    stock_quantity: Decimal = Field(ge=0, max_digits=12, decimal_places=3)
    reorder_threshold: Decimal = Field(ge=0, max_digits=12, decimal_places=3)


class IngredientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    unit: str | None = Field(default=None, min_length=1, max_length=30)
    stock_quantity: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=3
    )
    reorder_threshold: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=3
    )


class IngredientOut(ORMModel):
    id: int
    name: str
    unit: str
    stock_quantity: Decimal
    reorder_threshold: Decimal
    low_stock_alert: bool
    updated_at: datetime


class MenuItemIngredientCreate(BaseModel):
    menu_item_id: int = Field(gt=0)
    ingredient_id: int = Field(gt=0)
    quantity_required: Decimal = Field(gt=0, max_digits=12, decimal_places=3)


class MenuItemIngredientUpdate(BaseModel):
    menu_item_id: int | None = Field(default=None, gt=0)
    ingredient_id: int | None = Field(default=None, gt=0)
    quantity_required: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=3
    )


class MenuItemIngredientOut(ORMModel):
    id: int
    menu_item_id: int
    ingredient_id: int
    quantity_required: Decimal
