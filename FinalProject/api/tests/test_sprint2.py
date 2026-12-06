from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session

from ..models import model_loader
from ..models.orders import Order


def _create_menu_item(client, name="Toast", price="6.50"):
    response = client.post(
        "/menu-items/",
        json={"dish_name": name, "price": price, "food_category": "Breakfast"},
    )
    assert response.status_code == 201
    return response.json()


def _checkout(client, item, amount=1, **extra):
    return client.post(
        "/orders/guest-checkout",
        json={
            "name": "Casey Customer",
            "phone": "555-0123",
            "address": "10 Main St",
            "items": [{"menu_item_id": item["id"], "amount": amount}],
            **extra,
        },
    )


def test_promotions_crud_and_checkout_by_code(client):
    future = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    payload = {
        "promotion_code": " spring ",
        "discount_amount": "2.00",
        "expiration_date": future,
    }
    response = client.post("/promotions/", json=payload)
    assert response.status_code == 201
    promotion = response.json()
    assert promotion["promotion_code"] == "SPRING"
    assert client.get("/promotions/").json() == [promotion]
    assert client.get(f"/promotions/{promotion['id']}").json() == promotion
    assert client.get("/promotions/validate/spring").status_code == 200

    item = _create_menu_item(client)
    checkout = _checkout(client, item, promotion_code="spring")
    assert checkout.status_code == 201
    assert Decimal(checkout.json()["total_price"]) == Decimal("4.50")
    assert checkout.json()["promotion_id"] == promotion["id"]

    updated = client.patch(
        f"/promotions/{promotion['id']}",
        json={"discount_amount": "3.00"},
    )
    assert updated.status_code == 200
    assert Decimal(updated.json()["discount_amount"]) == Decimal("3.00")
    assert client.delete(f"/promotions/{promotion['id']}").status_code == 204
    assert client.get(f"/promotions/{promotion['id']}").status_code == 404


def test_promotion_code_rejects_unknown_and_expired(client):
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    response = client.post(
        "/promotions/",
        json={
            "promotion_code": "OLD",
            "discount_amount": "1.00",
            "expiration_date": expired,
        },
    )
    assert response.status_code == 201
    assert client.get("/promotions/validate/unknown").status_code == 404
    assert client.get("/promotions/validate/old").status_code == 400

    item = _create_menu_item(client)
    checkout = _checkout(client, item, promotion_code="old")
    assert checkout.status_code == 400
    assert client.get("/orders/").json() == []


def test_sales_report_and_order_date_filters(client, db_engine):
    item = _create_menu_item(client, price="5.00")
    first = _checkout(client, item, amount=2).json()
    second = _checkout(client, item).json()
    first_payment = client.post(
        "/payments/",
        json={
            "order_id": first["id"],
            "payment_type": "cash",
            "transaction_status": "Completed",
        },
    )
    second_payment = client.post(
        "/payments/",
        json={
            "order_id": second["id"],
            "payment_type": "cash",
            "transaction_status": "Pending",
        },
    )
    assert first_payment.status_code == second_payment.status_code == 201
    old_date = datetime(2024, 2, 3, 10, 0)
    recent_date = datetime(2025, 6, 8, 12, 0)
    with Session(db_engine) as session:
        session.get(Order, first["id"]).order_date = old_date
        session.get(Order, second["id"]).order_date = recent_date
        session.commit()

    response = client.get(
        "/reports/sales",
        params={"start_date": "2024-01-01", "end_date": "2024-12-31", "period": "month"},
    )
    assert response.status_code == 200
    report = response.json()
    assert report["order_count"] == 1
    assert Decimal(report["total_food_revenue"]) == Decimal("10.00")
    assert report["sales"][0]["period"] == "2024-02"
    assert client.get(
        "/reports/sales",
        params={"start_date": "2026-01-01", "end_date": "2026-01-31"},
    ).json()["sales"] == []
    assert client.get(
        "/reports/sales",
        params={"start_date": "2025-01-01", "end_date": "2025-12-31"},
    ).json()["sales"] == []

    assert {
        order["id"]
        for order in client.get(
            "/orders/", params={"start_date": "2025-01-01", "end_date": "2025-12-31"}
        ).json()
    } == {second["id"]}
    assert client.get(
        "/orders/", params={"start_date": "2025-12-31", "end_date": "2025-01-01"}
    ).status_code == 400
    assert client.get(
        "/reports/sales",
        params={"start_date": "2025-12-31", "end_date": "2025-01-01"},
    ).status_code == 400


def test_reviews_crud_and_dish_summary(client):
    item = _create_menu_item(client, name="Herb Toast")
    order = _checkout(client, item).json()
    payload = {
        "customer_id": order["customer_id"],
        "order_id": order["id"],
        "menu_item_id": item["id"],
        "score": 2,
        "review_text": "The toast was cold",
    }
    response = client.post("/reviews/", json=payload)
    assert response.status_code == 201
    review = response.json()
    assert client.get("/reviews/").json() == [review]
    assert client.get(f"/reviews/{review['id']}").json() == review

    summary = client.get("/reviews/dishes/summary").json()
    assert summary == [
        {
            "menu_item_id": item["id"],
            "dish_name": "Herb Toast",
            "order_count": 1,
            "review_count": 1,
            "average_score": 2.0,
            "low_rated_reviews": [
                {"score": 2, "review_text": "The toast was cold", "order_id": order["id"]}
            ],
        }
    ]
    assert client.post("/reviews/", json={**payload, "score": 6}).status_code == 422
    assert client.post("/reviews/", json={**payload, "menu_item_id": 999}).status_code == 404

    updated = client.put(f"/reviews/{review['id']}", json={"score": 4})
    assert updated.status_code == 200
    assert updated.json()["score"] == 4
    assert client.delete(f"/reviews/{review['id']}").status_code == 204
    assert client.get(f"/reviews/{review['id']}").status_code == 404


def test_inventory_crud_alerts_and_checkout_reservation(client):
    item = _create_menu_item(client, name="Stocked Toast", price="7.00")
    resource_response = client.post(
        "/resources/",
        json={"item": "Bread", "amount": 7, "low_stock_threshold": 1, "unit": "slice"},
    )
    assert resource_response.status_code == 201
    resource = resource_response.json()
    assert client.get("/resources/").json() == [resource]
    assert client.get(f"/resources/{resource['id']}").json() == resource

    recipe_response = client.post(
        "/recipes/",
        json={"menu_item_id": item["id"], "resource_id": resource["id"], "amount_required": 2},
    )
    assert recipe_response.status_code == 201
    recipe = recipe_response.json()
    assert client.get("/recipes/").json() == [recipe]
    assert client.get(f"/recipes/{recipe['id']}").json() == recipe
    assert client.get("/resources/alerts").json() == []

    customer = client.post(
        "/customers/",
        json={"name": "Worker Test", "phone": "555-0101", "address": "1 Main St"},
    ).json()
    order = client.post(
        "/orders/", json={"customer_id": customer["id"], "total_price": "14.00"}
    ).json()
    insufficient_detail = client.post(
        "/orderdetails/",
        json={
            "order_id": order["id"],
            "menu_item_id": item["id"],
            "amount": 4,
            "item_price": "7.00",
        },
    )
    assert insufficient_detail.status_code == 400
    assert client.get("/orderdetails/").json() == []
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 7
    failed_checkout = _checkout(client, item, amount=4)
    assert failed_checkout.status_code == 400
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 7

    detail = client.post(
        "/orderdetails/",
        json={
            "order_id": order["id"],
            "menu_item_id": item["id"],
            "amount": 2,
            "item_price": "0.01",
        },
    )
    assert detail.status_code == 200
    detail_id = detail.json()["id"]
    assert Decimal(detail.json()["item_price"]) == Decimal("7.00")
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 3

    response = client.put(f"/orderdetails/{detail_id}", json={"amount": 3})
    assert response.status_code == 200
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 1
    rejected_update = client.put(f"/orderdetails/{detail_id}", json={"amount": 5})
    assert rejected_update.status_code == 400
    assert client.get(f"/orderdetails/{detail_id}").json()["amount"] == 3
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 1

    alerts = client.get("/resources/shortage-alerts", params={"unacknowledged_only": True})
    assert alerts.status_code == 200
    assert len(alerts.json()) == 3
    alert_id = alerts.json()[0]["id"]
    acknowledged = client.patch(
        f"/resources/shortage-alerts/{alert_id}", json={"acknowledged": True}
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["acknowledged"] is True
    assert len(
        client.get(
            "/resources/shortage-alerts", params={"unacknowledged_only": True}
        ).json()
    ) == 2

    assert client.delete(f"/orderdetails/{detail_id}").status_code == 204
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 7

    checkout = _checkout(client, item, amount=3)
    assert checkout.status_code == 201
    assert client.get(f"/resources/{resource['id']}").json()["amount"] == 1
    assert len(client.get("/resources/alerts").json()) == 1

    assert client.put(
        f"/recipes/{recipe['id']}", json={"amount_required": 1}
    ).status_code == 200
    assert client.delete(f"/recipes/{recipe['id']}").status_code == 204
    assert client.get(f"/recipes/{recipe['id']}").status_code == 404
    assert client.delete(f"/resources/{resource['id']}").status_code == 204
    assert client.get(f"/resources/{resource['id']}").status_code == 404


def test_model_loader_adds_sprint2_columns_to_existing_tables(mocker):
    legacy_engine = create_engine("sqlite://")
    try:
        with legacy_engine.begin() as connection:
            connection.execute(
                text("CREATE TABLE resources (id INTEGER PRIMARY KEY, item VARCHAR(100), amount INTEGER, unit VARCHAR(30))")
            )
            connection.execute(
                text(
                    "CREATE TABLE reviews (id INTEGER PRIMARY KEY, customer_id INTEGER, "
                    "order_id INTEGER, review_text VARCHAR(500), score INTEGER)"
                )
            )
        mocker.patch.object(model_loader, "engine", legacy_engine)
        model_loader._add_missing_columns()
        assert "low_stock_threshold" in {
            column["name"] for column in inspect(legacy_engine).get_columns("resources")
        }
        assert "menu_item_id" in {
            column["name"] for column in inspect(legacy_engine).get_columns("reviews")
        }
    finally:
        legacy_engine.dispose()
