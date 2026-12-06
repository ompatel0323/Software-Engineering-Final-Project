from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import relationship

from ..dependencies.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    tracking_number = Column(String(64), nullable=False, unique=True, index=True)
    guest_name = Column(String(150), nullable=False)
    guest_contact = Column(String(255), nullable=False)
    order_type = Column(String(20), nullable=False)
    delivery_address = Column(String(500), nullable=True)
    status = Column(String(30), nullable=False, default="pending")
    promo_code_id = Column(Integer, ForeignKey("promo_codes.id"), nullable=True)
    subtotal = Column(Numeric(10, 2), nullable=False)
    discount_total = Column(Numeric(10, 2), nullable=False, default=0)
    total_amount = Column(Numeric(10, 2), nullable=False)
    created_at = Column(
        DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )

    promo_code = relationship("PromoCode", back_populates="orders")
    items = relationship(
        "OrderItem", back_populates="order", cascade="all, delete-orphan"
    )
    payments = relationship("Payment", back_populates="order", cascade="all, delete-orphan")
    reviews = relationship("Review", back_populates="order", cascade="all, delete-orphan")