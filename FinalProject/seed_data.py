import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

if __package__:
    from .api import models
    from .api.dependencies import database
    from .api.models import model_loader
else:
    from api import models
    from api.dependencies import database
    from api.models import model_loader


def _sample_menu(created_at):
    categories = {
        name: models.MenuCategory(name=name, description=description)
        for name, description in (
            ("Appetizers", "Small plates to share"),
            ("Entrees", "Grilled and roasted main dishes"),
            ("Vegetarian Specials", "Vegetable-forward main dishes"),
            ("Desserts", "House-made sweets"),
        )
    }
    ingredients = {
        name: models.Ingredient(
            name=name,
            unit=unit,
            stock_quantity=stock,
            reorder_threshold=threshold,
            low_stock_alert=stock <= threshold,
        )
        for name, unit, stock, threshold in (
            ("Tomatoes", "kg", 12, 2),
            ("Sourdough", "slices", 48, 8),
            ("Cauliflower", "kg", 10, 2),
            ("Chicken breast", "kg", 15, 3),
            ("Salmon fillets", "kg", 10, 2),
            ("Mushrooms", "kg", 8, 2),
            ("Arborio rice", "kg", 14, 3),
            ("Dark chocolate", "kg", 1, 1),
            ("Heavy cream", "L", 6, 1),
        )
    }
    items = [
        models.MenuItem(
            name="Tomato Bruschetta",
            category=categories["Appetizers"],
            description="Toasted sourdough topped with marinated tomatoes and basil",
            price=Decimal("8.50"),
            is_vegetarian=True,
        ),
        models.MenuItem(
            name="Crispy Cauliflower",
            category=categories["Appetizers"],
            description="Roasted cauliflower with a lemon and herb dressing",
            price=Decimal("9.00"),
            is_vegetarian=True,
        ),
        models.MenuItem(
            name="Lemon Herb Chicken",
            category=categories["Entrees"],
            description="Grilled chicken breast with roasted tomatoes",
            price=Decimal("19.50"),
        ),
        models.MenuItem(
            name="Grilled Salmon",
            category=categories["Entrees"],
            description="Grilled salmon with lemon and a warm tomato relish",
            price=Decimal("23.00"),
        ),
        models.MenuItem(
            name="Mushroom Risotto",
            category=categories["Vegetarian Specials"],
            description="Creamy Arborio rice with sauteed mushrooms",
            price=Decimal("17.00"),
            is_vegetarian=True,
        ),
        models.MenuItem(
            name="Chocolate Mousse",
            category=categories["Desserts"],
            description="Chilled dark chocolate mousse with whipped cream",
            price=Decimal("7.50"),
            is_vegetarian=True,
            is_available=False,
        ),
    ]
    recipes = {
        "Tomato Bruschetta": {"Tomatoes": "0.150", "Sourdough": "2"},
        "Crispy Cauliflower": {"Cauliflower": "0.250"},
        "Lemon Herb Chicken": {"Chicken breast": "0.240", "Tomatoes": "0.120"},
        "Grilled Salmon": {"Salmon fillets": "0.220", "Tomatoes": "0.100"},
        "Mushroom Risotto": {"Mushrooms": "0.150", "Arborio rice": "0.100", "Heavy cream": "0.060"},
        "Chocolate Mousse": {"Dark chocolate": "0.080", "Heavy cream": "0.100"},
    }
    for item in items:
        item.created_at = created_at
        item.ingredients = [
            models.MenuItemIngredient(
                ingredient=ingredients[name], quantity_required=Decimal(quantity)
            )
            for name, quantity in recipes[item.name].items()
        ]
    return {item.name: item for item in items}


def _sample_order(tracking_number, name, status, created_at, lines, method, address=None):
    items = [
        models.OrderItem(menu_item=item, quantity=quantity, unit_price=item.price)
        for item, quantity in lines
    ]
    total = sum(item.unit_price * item.quantity for item in items)
    paid = status == "completed"
    return models.Order(
        tracking_number=tracking_number,
        guest_name=name,
        guest_contact=f"{name.lower().replace(' ', '.')}@example.com",
        order_type="delivery" if address else "takeout",
        delivery_address=address,
        status=status,
        subtotal=total,
        total_amount=total,
        created_at=created_at,
        items=items,
        payments=[models.Payment(
            method=method,
            amount=total,
            status="paid" if paid else "pending",
            paid_at=created_at if paid else None,
        )],
    )


def seed(bind_engine=None, *, reset=False):
    """Seed the configured database, optionally replacing its restaurant data."""
    model_loader.index(bind_engine)
    with Session(bind_engine or database.engine) as session, session.begin():
        if reset:
            for table in reversed(database.Base.metadata.sorted_tables):
                session.execute(table.delete())
        elif session.scalar(select(models.MenuCategory.id).limit(1)) is not None:
            print("Menu categories already exist. Skipping sample data.")
            return

        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        previous_month = now.replace(day=1) - timedelta(days=1)
        menu = _sample_menu(previous_month - timedelta(days=30))
        session.add_all(menu.values())
        session.add_all([
            models.PromoCode(code="SAVE10", discount_percent=Decimal("10.00")),
            models.PromoCode(code="WELCOME5", discount_amount=Decimal("5.00")),
            models.PromoCode(
                code="EXPIRED20",
                discount_percent=Decimal("20.00"),
                expires_at=now - timedelta(days=7),
            ),
        ])

        takeout = _sample_order(
            "DEMO-1001", "Maya Patel", "completed", now,
            [(menu["Tomato Bruschetta"], 2), (menu["Lemon Herb Chicken"], 1)], "card",
        )
        delivery = _sample_order(
            "DEMO-1002", "Jordan Lee", "completed", previous_month,
            [(menu["Grilled Salmon"], 1), (menu["Mushroom Risotto"], 1)],
            "digital_wallet", address="142 Maple Avenue, Charlotte, NC 28202",
        )
        preparing = _sample_order(
            "DEMO-1003", "Casey Brooks", "preparing", now - timedelta(minutes=30),
            [(menu["Mushroom Risotto"], 2)], "cash",
        )
        pending = _sample_order(
            "DEMO-1004", "Taylor Rivera", "pending", now - timedelta(minutes=10),
            [(menu["Crispy Cauliflower"], 1), (menu["Lemon Herb Chicken"], 2)],
            "card", address="75 Oak Street, Charlotte, NC 28204",
        )
        session.add_all([takeout, delivery, preparing, pending])

        for order, dish, rating, comment, complaint in (
            (takeout, "Tomato Bruschetta", 5, "The bread stayed crisp on the way home.", False),
            (takeout, "Lemon Herb Chicken", 4, "Juicy chicken and a bright lemon flavor.", False),
            (delivery, "Grilled Salmon", 5, "The salmon was tender and arrived warm.", False),
            (delivery, "Mushroom Risotto", 2, "The risotto arrived cold and the rice was undercooked.", True),
        ):
            session.add(models.Review(
                order=order,
                menu_item=menu[dish],
                customer_name=order.guest_name,
                rating=rating,
                comment=comment,
                is_complaint=complaint,
                created_at=order.created_at,
            ))

    print("Sample data loaded into all nine restaurant tables.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load the restaurant demo data.")
    parser.add_argument(
        "--reset", action="store_true", help="Replace all rows in the nine restaurant tables."
    )
    seed(reset=parser.parse_args().reset)
