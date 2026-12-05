import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..controllers import payments as controller


@pytest.fixture
def order(client):
    menu_response = client.post(
        "/menu-items/",
        json={"dish_name": "Toast", "price": "6.50", "food_category": "Breakfast"},
    )
    assert menu_response.status_code == 201
    response = client.post(
        "/orders/guest-checkout",
        json={
            "name": "Jamie Guest",
            "phone": "555-0100",
            "address": "1 Main St",
            "items": [{"menu_item_id": menu_response.json()["id"], "amount": 1}],
        },
    )
    assert response.status_code == 201
    return response.json()


def test_cash_payment_without_card_information(client, order):
    response = client.post(
        "/payments/",
        json={"order_id": order["id"], "payment_type": "cash", "card_information": None},
    )
    assert response.status_code == 201
    payment = response.json()
    assert payment == {
        "id": payment["id"],
        "order_id": order["id"],
        "payment_type": "cash",
        "card_information": None,
        "transaction_status": "Pending",
    }
    tracked = client.get(f"/orders/track/{order['tracking_number']}")
    assert tracked.json()["order_status"] == "Pending"


@pytest.mark.parametrize("payment_type", ["credit_card", "debit_card"])
@pytest.mark.parametrize("card_fields", [{}, {"card_information": None}, {"card_information": "  "}])
def test_card_payment_requires_nonempty_card_information(client, order, payment_type, card_fields):
    response = client.post(
        "/payments/", json={"order_id": order["id"], "payment_type": payment_type, **card_fields}
    )
    assert response.status_code == 422
    assert "card_information is required" in response.json()["detail"][0]["msg"]
    assert client.get("/payments/").json() == []


@pytest.mark.parametrize("payment_type", ["credit_card", "debit_card"])
def test_completed_card_payment_confirms_pending_order(client, order, payment_type):
    response = client.post(
        "/payments/",
        json={
            "order_id": order["id"],
            "payment_type": payment_type,
            "card_information": "provider-token-42",
            "transaction_status": "cOmPlEtEd",
        },
    )
    assert response.status_code == 201
    assert response.json()["card_information"] == "provider-token-42"
    tracked = client.get(f"/orders/track/{order['tracking_number']}")
    assert tracked.json()["order_status"] == "Confirmed"


@pytest.mark.parametrize("payment_type", ["digital_wallet", "apple_pay", "google_pay"])
def test_digital_wallet_payment(client, order, payment_type):
    response = client.post(
        "/payments/", json={"order_id": order["id"], "payment_type": payment_type}
    )
    assert response.status_code == 201
    assert response.json()["payment_type"] == payment_type
    assert response.json()["card_information"] is None


def test_unsupported_payment_type(client, order):
    response = client.post(
        "/payments/", json={"order_id": order["id"], "payment_type": "cheque"}
    )
    assert response.status_code == 422


def test_duplicate_payment_for_order_returns_conflict(client, order):
    payload = {"order_id": order["id"], "payment_type": "cash"}
    first = client.post("/payments/", json=payload)
    assert first.status_code == 201
    duplicate = client.post("/payments/", json=payload)
    assert duplicate.status_code == 409
    assert client.get("/payments/").json() == [first.json()]


def test_duplicate_payment_conflicts_if_unique_constraint_catches_it(client, order, mocker):
    payload = {"order_id": order["id"], "payment_type": "cash"}
    first = client.post("/payments/", json=payload)
    assert first.status_code == 201

    find_payment = controller._find_by_order_id
    lookup = mocker.patch.object(controller, "_find_by_order_id", wraps=find_payment)
    lookup.side_effect = [None, mocker.DEFAULT]
    response = client.post("/payments/", json=payload)
    assert response.status_code == 409
    assert lookup.call_count == 2


def test_payment_for_missing_order_returns_404(client):
    response = client.post("/payments/", json={"order_id": 999, "payment_type": "cash"})
    assert response.status_code == 404
    assert client.get("/payments/").json() == []


def test_payment_crud_and_status_update(client, order):
    response = client.post(
        "/payments/", json={"order_id": order["id"], "payment_type": "cash"}
    )
    assert response.status_code == 201
    payment = response.json()
    path = f"/payments/{payment['id']}"
    by_order = f"/payments/order/{order['id']}"
    assert client.get("/payments/").json() == [payment]
    assert client.get(path).json() == payment
    assert client.get(by_order).json() == payment

    response = client.put(path, json={"transaction_status": "Paid"})
    assert response.status_code == 200
    assert response.json() == {**payment, "transaction_status": "Paid"}
    assert client.get(f"/orders/{order['id']}").json()["order_status"] == "Confirmed"

    deleted = client.delete(path)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert client.get(path).status_code == 404
    assert client.get(by_order).status_code == 404
    assert client.put(path, json={"transaction_status": "Paid"}).status_code == 404
    assert client.delete(path).status_code == 404


def test_payment_update_validates_combined_payment_type_and_card_information(client, order):
    response = client.post(
        "/payments/", json={"order_id": order["id"], "payment_type": "cash"}
    )
    assert response.status_code == 201
    path = f"/payments/{response.json()['id']}"

    assert client.put(path, json={"payment_type": "credit_card"}).status_code == 422
    assert client.get(path).json()["payment_type"] == "cash"
    response = client.put(
        path, json={"payment_type": "credit_card", "card_information": "provider-token-42"}
    )
    assert response.status_code == 200
    assert response.json()["payment_type"] == "credit_card"
    assert response.json()["card_information"] == "provider-token-42"

    assert client.put(path, json={"card_information": None}).status_code == 422
    assert client.put(path, json={"transaction_status": None}).status_code == 422
    response = client.put(path, json={"payment_type": "digital_wallet", "card_information": None})
    assert response.status_code == 200
    assert response.json()["card_information"] is None


def test_completed_payment_preserves_nonpending_order_status(client, order):
    response = client.patch(f"/orders/{order['id']}/status", json={"order_status": "Preparing"})
    assert response.status_code == 200
    response = client.post(
        "/payments/",
        json={"order_id": order["id"], "payment_type": "cash", "transaction_status": "Completed"},
    )
    assert response.status_code == 201
    assert client.get(f"/orders/{order['id']}").json()["order_status"] == "Preparing"


def test_payment_and_order_status_roll_back_together(client, order, mocker):
    mocker.patch.object(Session, "commit", side_effect=SQLAlchemyError("commit failed"))
    response = client.post(
        "/payments/",
        json={"order_id": order["id"], "payment_type": "cash", "transaction_status": "Completed"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "commit failed"
    assert client.get("/payments/").json() == []
    assert client.get(f"/orders/{order['id']}").json()["order_status"] == "Pending"
