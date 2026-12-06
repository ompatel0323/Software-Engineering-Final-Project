from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Integer, String

from ..dependencies.database import Base


class InventoryShortageAlert(Base):
    __tablename__ = "inventory_shortage_alerts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ingredient = Column(String(100), nullable=False)
    required_amount = Column(Integer, nullable=False)
    available_amount = Column(Integer, nullable=False)
    unit = Column(String(30), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    acknowledged = Column(Boolean, nullable=False, default=False)
