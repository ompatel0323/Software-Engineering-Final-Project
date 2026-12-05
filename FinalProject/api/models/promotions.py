from sqlalchemy import Column, Integer, String, DateTime, DECIMAL
from sqlalchemy.orm import relationship
from ..dependencies.database import Base


class Promotion(Base):
    __tablename__ = "promotions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    promotion_code = Column(String(50), unique=True, nullable=False)
    discount_amount = Column(DECIMAL(5, 2), nullable=False)
    expiration_date = Column(DateTime, nullable=False)

    orders = relationship("Order", back_populates="promotion")