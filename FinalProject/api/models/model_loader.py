from . import (
    customers,
    menu_items,
    resources,
    recipes,
    promotions,
    orders,
    order_details,
    payments,
    reviews,
    inventory_alerts,
)
from ..dependencies.database import engine
from sqlalchemy import inspect, text


def index():
    customers.Base.metadata.create_all(engine)
    menu_items.Base.metadata.create_all(engine)
    resources.Base.metadata.create_all(engine)
    recipes.Base.metadata.create_all(engine)
    promotions.Base.metadata.create_all(engine)
    orders.Base.metadata.create_all(engine)
    order_details.Base.metadata.create_all(engine)
    payments.Base.metadata.create_all(engine)
    reviews.Base.metadata.create_all(engine)
    inventory_alerts.Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns():
    inspector = inspect(engine)
    if "resources" in inspector.get_table_names():
        resource_columns = {column["name"] for column in inspector.get_columns("resources")}
        if "low_stock_threshold" not in resource_columns:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "ALTER TABLE resources ADD COLUMN "
                        "low_stock_threshold INTEGER NOT NULL DEFAULT 0"
                    )
                )
    if "reviews" in inspector.get_table_names():
        review_columns = {column["name"] for column in inspector.get_columns("reviews")}
        if "menu_item_id" not in review_columns:
            with engine.begin() as connection:
                connection.execute(
                    text("ALTER TABLE reviews ADD COLUMN menu_item_id INTEGER")
                )