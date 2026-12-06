from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Integer, Numeric, String
from sqlalchemy.orm import relationship

from ..dependencies.database import Base


class Ingredient(Base):
    __tablename__ = "ingredients"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(120), nullable=False, unique=True)
    unit = Column(String(30), nullable=False)
    stock_quantity = Column(Numeric(12, 3), nullable=False, default=0)
    reorder_threshold = Column(Numeric(12, 3), nullable=False, default=0)
    low_stock_alert = Column(Boolean, nullable=False, default=False)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    menu_items = relationship(
        "MenuItemIngredient", back_populates="ingredient", cascade="all, delete-orphan"
    )
