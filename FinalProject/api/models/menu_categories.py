from sqlalchemy import Column, Integer, String, Text
from sqlalchemy.orm import relationship

from ..dependencies.database import Base


class MenuCategory(Base):
    __tablename__ = "menu_categories"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)

    menu_items = relationship("MenuItem", back_populates="category")
