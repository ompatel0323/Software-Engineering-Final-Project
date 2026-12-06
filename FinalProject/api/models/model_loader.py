from ..dependencies.database import Base, engine
from . import (  # noqa: F401
    Ingredient,
    MenuCategory,
    MenuItem,
    MenuItemIngredient,
    Order,
    OrderItem,
    Payment,
    PromoCode,
    Review,
)


def index(bind_engine=None):
    Base.metadata.create_all(bind=bind_engine or engine)
