from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PaymentType = Literal[
    "cash", "credit_card", "debit_card", "digital_wallet", "apple_pay", "google_pay"
]


def validate_card_information(payment_type: str, card_information: Optional[str]) -> None:
    if payment_type in ("credit_card", "debit_card") and not (
        card_information and card_information.strip()
    ):
        raise ValueError("card_information is required for credit and debit card payments")


class PaymentBase(BaseModel):
    order_id: int
    card_information: Optional[str] = Field(
        default=None, max_length=100, description="Payment provider reference or masked card label"
    )
    transaction_status: str = Field(default="Pending", max_length=50)
    payment_type: str


class PaymentCreate(PaymentBase):
    payment_type: PaymentType

    @model_validator(mode="after")
    def require_card_information(self):
        validate_card_information(self.payment_type, self.card_information)
        return self


class PaymentUpdate(BaseModel):
    card_information: Optional[str] = Field(
        default=None, max_length=100, description="Payment provider reference or masked card label"
    )
    transaction_status: Optional[str] = Field(default=None, max_length=50)
    payment_type: Optional[PaymentType] = None

    @field_validator("transaction_status", "payment_type")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("Field cannot be null")
        return value


class Payment(PaymentBase):
    id: int
    model_config = ConfigDict(from_attributes=True)
