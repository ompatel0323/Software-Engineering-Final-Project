from sqlalchemy import Column, Integer, String, DECIMAL
from sqlalchemy.orm import relationship
from ..dependencies.database import Base


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    dish_name = Column(String(100), nullable=False)
    ingredients = Column(String(255), nullable=True)
    price = Column(DECIMAL(6, 2), nullable=False)
    calories = Column(Integer, nullable=True)
    food_category = Column(String(50), nullable=False)

    order_details = relationship("OrderDetail", back_populates="menu_item")
    recipes = relationship("Recipe", back_populates="menu_item")
    reviews = relationship("Review", back_populates="menu_item")