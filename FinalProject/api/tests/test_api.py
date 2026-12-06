from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from ...seed_data import seed
from ..dependencies.database import Base
from ..models.orders import Order


def _category(client, name="Main"):
    response = client.post("/menu-categories/", json={"name": name})
    assert response.status_code == 201
    return response.json()


def _menu_item(client, category_id, name="Soup", price="8.50"):
    response = client.post(
        "/menu-items/",
        json={
            "category_id": category_id,
            "name": name,
            "price": price,
            "is_vegetarian": True,
            "is_available": True,
        },
    )
    assert response.status_code == 201
    return response.json()


def _checkout(client, item_id, **kwargs):
    payload = {
        "guest_name": "Avery Customer",
        "guest_contact": "555-0123",
        "order_type": "takeout",
        "items": [{"menu_item_id": item_id, "quantity": 1}],
    }
    payload.update(kwargs)
    return client.post("/orders/guest-checkout", json=payload)


def test_menu_and_category_crud_and_filtering(client):
    category = _category(client)
    item = _menu_item(client, category["id"])
    assert client.get("/menu-categories/").json() == [category]
    assert client.get(f"/menu-categories/{category['id']}").json() == category
    assert client.get("/menu-items/", params={"is_vegetarian": "true"}).json() == [item]
    assert client.get("/menu-items/", params={"category_id": category["id"]}).json() == [item]
    assert client.get("/menu-items/999").status_code == 404
    assert client.post(
        "/menu-items/", json={"category_id": 999, "name": "Bad", "price": "1.00"}
    ).status_code == 404

    updated = client.put(f"/menu-items/{item['id']}", json={"price": "9.00"})
    assert updated.status_code == 200
    assert Decimal(updated.json()["price"]) == Decimal("9.00")
    assert client.put(
        f"/menu-categories/{category['id']}", json={"name": "Updated"}
    ).json()["name"] == "Updated"
    assert client.delete(f"/menu-items/{item['id']}").status_code == 204
    assert client.delete(f"/menu-categories/{category['id']}").status_code == 204
    assert client.delete("/menu-items/999").status_code == 404


def test_created_tables_match_the_supplied_nine_table_schema(db_engine):
    expected = {
        "menu_categories": {"id", "name", "description"},
        "menu_items": {
            "id", "category_id", "name", "description", "price",
            "is_vegetarian", "is_available", "created_at",
        },
        "promo_codes": {
            "id", "code", "discount_percent", "discount_amount", "expires_at", "is_active",
        },
        "orders": {
            "id", "tracking_number", "guest_name", "guest_contact", "order_type",
            "delivery_address", "status", "promo_code_id", "subtotal", "discount_total",
            "total_amount", "created_at",
        },
        "order_items": {"id", "order_id", "menu_item_id", "quantity", "unit_price"},
        "payments": {"id", "order_id", "method", "amount", "status", "paid_at"},
        "reviews": {
            "id", "menu_item_id", "order_id", "customer_name", "rating", "comment",
            "is_complaint", "created_at",
        },
        "ingredients": {
            "id", "name", "unit", "stock_quantity", "reorder_threshold", "low_stock_alert",
            "updated_at",
        },
        "menu_item_ingredients": {
            "id", "menu_item_id", "ingredient_id", "quantity_required",
        },
    }
    inspector = inspect(db_engine)
    assert set(inspector.get_table_names()) == set(expected)
    assert {
        table: {column["name"] for column in inspector.get_columns(table)}
        for table in expected
    } == expected


def test_promo_crud_checkout_tracking_and_validation(client):
    category = _category(client)
    item = _menu_item(client, category["id"], price="10.00")
    expiry = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    promo_response = client.post(
        "/promo-codes/",
        json={"code": " save10 ", "discount_percent": "10", "expires_at": expiry},
    )
    assert promo_response.status_code == 201
    promo = promo_response.json()
    assert promo["code"] == "SAVE10"
    assert client.get("/promo-codes/validate/save10").status_code == 200

    order_response = _checkout(client, item["id"], promo_code="save10")
    assert order_response.status_code == 201
    order = order_response.json()
    assert order["tracking_number"]
    assert Decimal(order["subtotal"]) == Decimal("10.00")
    assert Decimal(order["discount_total"]) == Decimal("1.00")
    assert Decimal(order["total_amount"]) == Decimal("9.00")
    assert client.get(f"/orders/track/{order['tracking_number']}").json()["id"] == order["id"]

    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    expired_response = client.post(
        "/promo-codes/",
        json={"code": "OLD", "discount_amount": "2.00", "expires_at": expired},
    )
    assert expired_response.status_code == 201
    assert client.get("/promo-codes/validate/OLD").status_code == 400
    assert _checkout(client, item["id"], promo_code="OLD").status_code == 400
    inactive = client.post(
        "/promo-codes/", json={"code": "OFF", "discount_amount": "1.00", "is_active": False}
    ).json()
    assert _checkout(client, item["id"], promo_code="OFF").status_code == 400
    assert _checkout(client, item["id"], promo_code="MISSING").status_code == 400
    assert client.get("/orders/", params={"status": "pending"}).status_code == 200

    updated = client.put(
        f"/promo-codes/{promo['id']}", json={"discount_percent": None, "discount_amount": "3.00"}
    )
    assert updated.status_code == 200
    assert Decimal(updated.json()["discount_amount"]) == Decimal("3.00")
    assert client.get("/promo-codes/").status_code == 200
    assert client.get(f"/promo-codes/{inactive['id']}").status_code == 200
    assert client.delete(f"/promo-codes/{inactive['id']}").status_code == 204

    order_update = client.put(f"/orders/{order['id']}", json={"status": "preparing"})
    assert order_update.status_code == 200
    assert order_update.json()["status"] == "preparing"
    assert client.put(f"/orders/{order['id']}", json={"status": "completed"}).status_code == 200
    assert client.delete(f"/orders/{order['id']}").status_code == 204
    assert client.get(f"/orders/{order['id']}").status_code == 404


def test_delivery_order_and_inventory_reservations_and_crud(client):
    category = _category(client)
    item = _menu_item(client, category["id"], price="7.00")
    ingredient_response = client.post(
        "/ingredients/",
        json={
            "name": "Bread",
            "unit": "slice",
            "stock_quantity": "10.000",
            "reorder_threshold": "3.000",
        },
    )
    assert ingredient_response.status_code == 201
    ingredient = ingredient_response.json()
    recipe_response = client.post(
        "/menu-item-ingredients/",
        json={
            "menu_item_id": item["id"],
            "ingredient_id": ingredient["id"],
            "quantity_required": "2.000",
        },
    )
    assert recipe_response.status_code == 201
    recipe = recipe_response.json()

    assert _checkout(
        client,
        item["id"],
        order_type="delivery",
        delivery_address="10 Main St",
        items=[{"menu_item_id": item["id"], "quantity": 2}],
    ).status_code == 201
    assert Decimal(client.get(f"/ingredients/{ingredient['id']}").json()["stock_quantity"]) == 6
    assert client.get("/ingredients/alerts").json() == []
    failed = _checkout(
        client,
        item["id"],
        items=[{"menu_item_id": item["id"], "quantity": 4}],
    )
    assert failed.status_code == 400
    assert failed.json()["detail"]["shortages"][0]["ingredient_id"] == ingredient["id"]
    assert client.get("/ingredients/alerts").json()[0]["id"] == ingredient["id"]
    assert len(client.get("/orders/").json()) == 1
    assert client.post(
        "/orders/",
        json={
            "guest_name": "Test",
            "guest_contact": "contact",
            "order_type": "delivery",
            "items": [{"menu_item_id": item["id"], "quantity": 1}],
        },
    ).status_code == 422

    order = client.get("/orders/").json()[0]
    order_item = order["items"][0]
    assert client.get(f"/order-items/{order_item['id']}").status_code == 200
    added = client.post(
        "/order-items/",
        json={"order_id": order["id"], "menu_item_id": item["id"], "quantity": 1},
    )
    assert added.status_code == 201
    assert Decimal(client.get(f"/orders/{order['id']}").json()["subtotal"]) == Decimal("21.00")
    failed_update = client.put(
        f"/order-items/{added.json()['id']}", json={"quantity": 4}
    )
    assert failed_update.status_code == 400
    assert client.get(f"/order-items/{added.json()['id']}").json()["quantity"] == 1
    assert Decimal(client.get(f"/ingredients/{ingredient['id']}").json()["stock_quantity"]) == 4
    assert client.put(
        f"/order-items/{added.json()['id']}", json={"quantity": 2}
    ).status_code == 200
    assert client.get("/order-items/", params={"order_id": order["id"]}).status_code == 200
    assert client.delete(f"/order-items/{added.json()['id']}").status_code == 204
    assert Decimal(client.get(f"/ingredients/{ingredient['id']}").json()["stock_quantity"]) == 6

    assert client.get("/menu-item-ingredients/").json() == [recipe]
    assert client.get(f"/menu-item-ingredients/{recipe['id']}").status_code == 200
    assert client.put(
        f"/menu-item-ingredients/{recipe['id']}", json={"quantity_required": "1.000"}
    ).status_code == 200
    assert client.delete(f"/menu-item-ingredients/{recipe['id']}").status_code == 204
    assert client.put(
        f"/ingredients/{ingredient['id']}", json={"stock_quantity": "10.000"}
    ).json()["low_stock_alert"] is False
    assert client.delete(f"/ingredients/{ingredient['id']}").status_code == 204


def test_payments_revenue_reports_and_order_date_filter(client, db_engine):
    category = _category(client)
    item = _menu_item(client, category["id"], price="5.00")
    order_one = _checkout(
        client, item["id"], items=[{"menu_item_id": item["id"], "quantity": 2}]
    ).json()
    order_two = _checkout(client, item["id"]).json()
    paid = client.post(
        "/payments/",
        json={"order_id": order_one["id"], "method": "cash", "amount": "10.00", "status": "paid"},
    )
    pending = client.post(
        "/payments/",
        json={"order_id": order_two["id"], "method": "card", "amount": "5.00"},
    )
    assert paid.status_code == pending.status_code == 201
    assert paid.json()["paid_at"] is not None
    assert client.get("/payments/").status_code == 200
    assert client.get(f"/payments/{paid.json()['id']}").status_code == 200
    assert client.put(f"/payments/{pending.json()['id']}", json={"status": "paid"}).status_code == 200
    assert client.delete(f"/payments/{pending.json()['id']}").status_code == 204

    historical = datetime(2024, 2, 3, 10, 0)
    with Session(db_engine) as session:
        session.get(Order, order_one["id"]).created_at = historical
        session.commit()
    response = client.get(
        "/reports/revenue",
        params={"start_date": "2024-01-01", "end_date": "2024-12-31"},
    )
    assert Decimal(response.json()["revenue"]) == Decimal("10.00")
    assert client.get("/reports/revenue/daily", params={"date": "2024-02-03"}).json() == {
        "date": "2024-02-03",
        "revenue": "10.00",
    }
    assert client.get(
        "/reports/revenue",
        params={"start_date": "2024-12-31", "end_date": "2024-01-01"},
    ).status_code == 400
    assert client.get(
        "/reports/orders",
        params={"start_date": "2024-01-01", "end_date": "2024-12-31"},
    ).json()[0]["id"] == order_one["id"]
    assert client.get("/reports/orders", params={"order_id": order_two["id"]}).json()[0]["id"] == order_two["id"]
    assert client.get("/reports/revenue/monthly/2024").json()["monthly_revenue"]["2"] == "10.00"
    assert client.get("/reports/revenue/yearly").json()["yearly_revenue"]["2024"] == "10.00"


def test_reviews_require_ordered_item_and_provide_dish_summary(client):
    category = _category(client)
    item = _menu_item(client, category["id"], name="Herb Soup")
    order = _checkout(client, item["id"]).json()
    payload = {
        "menu_item_id": item["id"],
        "order_id": order["id"],
        "customer_name": "Jordan",
        "rating": 2,
        "comment": "Arrived cold",
        "is_complaint": True,
    }
    created = client.post("/reviews/", json=payload)
    assert created.status_code == 201
    review = created.json()
    assert client.get("/reviews/").json() == [review]
    assert client.get("/reviews/", params={"menu_item_id": item["id"]}).json() == [review]
    assert client.get(f"/reviews/{review['id']}").status_code == 200
    assert client.get("/reviews/dishes/summary").json()[0] == {
        "menu_item_id": item["id"],
        "name": "Herb Soup",
        "review_count": 1,
        "average_rating": 2.0,
        "complaint_count": 1,
        "low_rated": True,
    }
    assert client.post("/reviews/", json={**payload, "rating": 6}).status_code == 422
    assert client.post("/reviews/", json={**payload, "menu_item_id": 999}).status_code == 404
    assert client.put(f"/reviews/{review['id']}", json={"rating": 5}).json()["rating"] == 5
    assert client.delete(f"/reviews/{review['id']}").status_code == 204
    assert client.delete(f"/reviews/{review['id']}").status_code == 404


def test_put_updates_all_nine_tables(client):
    category = _category(client)
    item = _menu_item(client, category["id"])
    ingredient = client.post(
        "/ingredients/",
        json={
            "name": "Flour",
            "unit": "kg",
            "stock_quantity": "20.000",
            "reorder_threshold": "2.000",
        },
    ).json()
    recipe = client.post(
        "/menu-item-ingredients/",
        json={
            "menu_item_id": item["id"],
            "ingredient_id": ingredient["id"],
            "quantity_required": "1.000",
        },
    ).json()
    order = _checkout(client, item["id"]).json()
    order_item = order["items"][0]
    promo = client.post(
        "/promo-codes/",
        json={"code": "PATCH", "discount_amount": "1.00"},
    ).json()
    payment = client.post(
        "/payments/",
        json={"order_id": order["id"], "method": "cash", "amount": "1.00"},
    ).json()
    review = client.post(
        "/reviews/",
        json={
            "menu_item_id": item["id"],
            "order_id": order["id"],
            "customer_name": "Taylor",
            "rating": 3,
        },
    ).json()

    put_requests = [
        client.put(f"/menu-categories/{category['id']}", json={"description": "Updated"}),
        client.put(f"/menu-items/{item['id']}", json={"description": "Updated"}),
        client.put(f"/promo-codes/{promo['id']}", json={"is_active": False}),
        client.put(f"/orders/{order['id']}", json={"status": "preparing"}),
        client.put(f"/order-items/{order_item['id']}", json={"quantity": 2}),
        client.put(f"/payments/{payment['id']}", json={"method": "card"}),
        client.put(f"/reviews/{review['id']}", json={"rating": 4}),
        client.put(
            f"/ingredients/{ingredient['id']}",
            json={"stock_quantity": "10.000"},
        ),
        client.put(
            f"/menu-item-ingredients/{recipe['id']}",
            json={"quantity_required": "1.500"},
        ),
    ]
    assert [response.status_code for response in put_requests] == [200] * 9


def test_update_menu_item_can_clear_description(client):
    category = _category(client)
    item = _menu_item(client, category["id"])
    url = f"/menu-items/{item['id']}"
    described = client.put(url, json={"description": "Served with sourdough"})
    assert described.status_code == 200
    assert described.json()["description"] == "Served with sourdough"

    cleared = client.put(url, json={"description": None})
    assert cleared.status_code == 200
    assert cleared.json()["description"] is None
    assert client.get(url).json()["description"] is None


def test_list_reviews_can_filter_complaints_and_menu_item(client):
    category = _category(client)
    soup = _menu_item(client, category["id"])
    salad = _menu_item(client, category["id"], name="Salad")
    checkout = _checkout(client, soup["id"], items=[
        {"menu_item_id": soup["id"], "quantity": 1},
        {"menu_item_id": salad["id"], "quantity": 1},
    ])
    assert checkout.status_code == 201
    order_id = checkout.json()["id"]
    reviews = []
    for item, rating, is_complaint in ((soup, 2, True), (soup, 5, False), (salad, 2, True)):
        response = client.post("/reviews/", json={
            "menu_item_id": item["id"],
            "order_id": order_id,
            "customer_name": "Avery Customer",
            "rating": rating,
            "is_complaint": is_complaint,
        })
        assert response.status_code == 201
        reviews.append(response.json())

    complaints = client.get("/reviews/", params={"is_complaint": "true"})
    assert complaints.status_code == 200
    assert complaints.json() == [reviews[0], reviews[2]]
    non_complaints = client.get("/reviews/", params={"is_complaint": "false"})
    assert non_complaints.status_code == 200
    assert non_complaints.json() == [reviews[1]]
    soup_complaints = client.get("/reviews/", params={
        "menu_item_id": soup["id"], "is_complaint": "true",
    })
    assert soup_complaints.status_code == 200
    assert soup_complaints.json() == [reviews[0]]


def test_seed_populates_all_nine_tables_and_is_idempotent(db_engine):
    Base.metadata.drop_all(bind=db_engine)
    seed(db_engine)

    with Session(db_engine) as session:
        seeded_rows = {
            table.name: session.execute(select(table).order_by(*table.primary_key)).all()
            for table in Base.metadata.sorted_tables
        }
    assert len(seeded_rows) == 9
    assert all(seeded_rows.values())

    seed(db_engine)
    with Session(db_engine) as session:
        assert {
            table.name: session.execute(select(table).order_by(*table.primary_key)).all()
            for table in Base.metadata.sorted_tables
        } == seeded_rows
