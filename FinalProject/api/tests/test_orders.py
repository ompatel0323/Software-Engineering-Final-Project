from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models.promotions import Promotion


@pytest.fixture
def contact():
    return {"name": "Jamie Guest", "phone": "555-0100", "address": "1 Main St"}


@pytest.fixture
def customer(client, contact):
    response = client.post("/customers/", json=contact)
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def menu_items(client):
    items = []
    for name, price in (("Tomato Toast", "6.50"), ("Tea", "2.25")):
        response = client.post(
            "/menu-items/", json={"dish_name": name, "price": price, "food_category": "Breakfast"}
        )
        assert response.status_code == 201
        items.append(response.json())
    return items


@pytest.fixture
def checkout_request(contact, menu_items):
    return {
        **contact,
        "items": [
            {"menu_item_id": menu_items[0]["id"], "amount": 2},
            {"menu_item_id": menu_items[1]["id"], "amount": 3},
        ],
    }


@pytest.fixture
def guest_order(client, checkout_request):
    response = client.post("/orders/guest-checkout", json=checkout_request)
    assert response.status_code == 201
    return response.json()


def test_customer_crud(client, contact, customer):
    path = f"/customers/{customer['id']}"
    assert customer == {"id": customer["id"], "email": None, **contact}
    assert client.get("/customers/").json() == [customer]
    assert client.get(path).json() == customer

    update = {"email": "guest@example.test", "address": "2 Main St"}
    response = client.put(path, json=update)
    assert response.status_code == 200
    assert response.json() == {**customer, **update}

    response = client.delete(path)
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("provided_tracking_number", [None, "OROS-EXPLICIT"])
def test_order_crud(client, customer, provided_tracking_number):
    payload = {"customer_id": customer["id"], "total_price": "6.50"}
    if provided_tracking_number is not None:
        payload["tracking_number"] = provided_tracking_number
    response = client.post("/orders/", json=payload)
    assert response.status_code == 200
    order = response.json()
    assert order["customer_id"] == customer["id"]
    assert order["promotion_id"] is None
    assert order["order_status"] == "Pending"
    assert Decimal(order["total_price"]) == Decimal("6.50")
    assert order["order_details"] == []
    assert order["tracking_number"].startswith("OROS-")
    if provided_tracking_number is not None:
        assert order["tracking_number"] == provided_tracking_number

    path = f"/orders/{order['id']}"
    assert client.get(path).json() == order
    assert client.get("/orders/").json() == [order]

    response = client.put(path, json={"total_price": "8.25"})
    assert response.status_code == 200
    assert Decimal(response.json()["total_price"]) == Decimal("8.25")
    assert response.json()["tracking_number"] == order["tracking_number"]

    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_order_detail_crud(client, customer, menu_items):
    response = client.post("/orders/", json={"customer_id": customer["id"], "total_price": "6.50"})
    assert response.status_code == 200
    order = response.json()
    fields = {
        "order_id": order["id"],
        "menu_item_id": menu_items[0]["id"],
        "amount": 1,
        "item_price": "6.50",
    }
    response = client.post("/orderdetails/", json=fields)
    assert response.status_code == 200
    detail = response.json()
    assert detail == {"id": detail["id"], **fields}
    path = f"/orderdetails/{detail['id']}"
    assert client.get("/orderdetails/").json() == [detail]
    assert client.get(path).json() == detail

    update = {"menu_item_id": menu_items[1]["id"], "amount": 2, "item_price": "2.25"}
    response = client.put(path, json=update)
    assert response.status_code == 200
    assert response.json() == {**detail, **update}
    assert client.get(f"/orders/{order['id']}").json()["order_details"] == [response.json()]

    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404


def test_guest_checkout(client, checkout_request, guest_order, menu_items, contact):
    assert guest_order["order_status"] == "Pending"
    assert guest_order["tracking_number"].startswith("OROS-")
    assert Decimal(guest_order["total_price"]) == Decimal("19.75")
    details = {line["menu_item_id"]: line for line in guest_order["order_details"]}
    assert set(details) == {item["id"] for item in menu_items}
    for item, amount in zip(menu_items, (2, 3)):
        line = details[item["id"]]
        assert line["order_id"] == guest_order["id"]
        assert line["amount"] == amount
        assert Decimal(line["item_price"]) == Decimal(item["price"])
    customer = client.get(f"/customers/{guest_order['customer_id']}").json()
    assert customer == {"id": guest_order["customer_id"], "email": None, **contact}

    response = client.post("/orders/guest-checkout", json=checkout_request)
    assert response.status_code == 201
    second_order = response.json()
    assert second_order["tracking_number"] != guest_order["tracking_number"]
    assert second_order["customer_id"] != guest_order["customer_id"]


def test_guest_checkout_with_email_uses_menu_price(client, checkout_request):
    email = "guest@example.test"
    checkout_request["items"][0]["item_price"] = "0.01"
    response = client.post("/orders/guest-checkout", json={**checkout_request, "email": email})
    assert response.status_code == 201
    order = response.json()
    assert Decimal(order["total_price"]) == Decimal("19.75")
    assert client.get(f"/customers/{order['customer_id']}").json()["email"] == email


@pytest.mark.parametrize(
    ("discount", "days_until_expiry", "expected_status", "expected_total"),
    [("4.50", 1, 201, "15.25"), ("25.00", 1, 201, "0.00"), ("4.50", -1, 400, None)],
)
def test_guest_checkout_with_promotion(
    client, db_engine, checkout_request, discount, days_until_expiry, expected_status, expected_total
):
    with Session(db_engine) as session:
        promotion = Promotion(
            promotion_code="WELCOME",
            discount_amount=Decimal(discount),
            expiration_date=datetime.now(timezone.utc).replace(tzinfo=None)
            + timedelta(days=days_until_expiry),
        )
        session.add(promotion)
        session.flush()
        promotion_id = promotion.id
        session.commit()

    response = client.post(
        "/orders/guest-checkout", json={**checkout_request, "promotion_id": promotion_id}
    )
    assert response.status_code == expected_status
    if expected_total is not None:
        assert Decimal(response.json()["total_price"]) == Decimal(expected_total)
        assert response.json()["promotion_id"] == promotion_id
    else:
        assert client.get("/customers/").json() == []
        assert client.get("/orders/").json() == []


@pytest.mark.parametrize(
    ("changes", "expected_status"),
    [
        ({"items": []}, 422),
        ({"items": [{"menu_item_id": 999, "amount": 0}]}, 422),
        ({"promotion_id": 999}, 404),
    ],
)
def test_guest_checkout_rejects_invalid_input(client, checkout_request, changes, expected_status):
    response = client.post("/orders/guest-checkout", json={**checkout_request, **changes})
    assert response.status_code == expected_status
    assert client.get("/customers/").json() == []
    assert client.get("/orders/").json() == []


def test_guest_checkout_rejects_missing_menu_item(client, checkout_request):
    checkout_request["items"].append({"menu_item_id": 999, "amount": 1})
    response = client.post("/orders/guest-checkout", json=checkout_request)
    assert response.status_code == 404
    assert "999" in response.json()["detail"]
    assert client.get("/customers/").json() == []
    assert client.get("/orders/").json() == []
    assert client.get("/orderdetails/").json() == []


def test_guest_checkout_rolls_back_on_database_error(client, checkout_request, mocker):
    mocker.patch.object(Session, "commit", side_effect=SQLAlchemyError("commit failed"))
    response = client.post("/orders/guest-checkout", json=checkout_request)
    assert response.status_code == 400
    assert response.json()["detail"] == "commit failed"
    assert client.get("/customers/").json() == []
    assert client.get("/orders/").json() == []
    assert client.get("/orderdetails/").json() == []


def test_track_by_number(client, guest_order):
    response = client.get(f"/orders/track/{guest_order['tracking_number']}")
    assert response.status_code == 200
    public_fields = (
        "id", "tracking_number", "order_status", "order_date", "total_price", "order_details"
    )
    assert response.json() == {field: guest_order[field] for field in public_fields}


def test_track_by_number_missing(client):
    assert client.get("/orders/track/OROS-MISSING").status_code == 404


def test_update_status(client, guest_order):
    response = client.patch(f"/orders/{guest_order['id']}/status", json={"order_status": "Preparing"})
    assert response.status_code == 200
    assert response.json() == {**guest_order, "order_status": "Preparing"}
    tracked = client.get(f"/orders/track/{guest_order['tracking_number']}").json()
    assert tracked["order_status"] == "Preparing"


def test_update_status_missing(client):
    assert client.patch("/orders/999/status", json={"order_status": "Ready"}).status_code == 404
