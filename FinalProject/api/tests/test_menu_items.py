import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from ..controllers import menu_items as controller
from ..dependencies.database import get_db
from ..models import model_loader
from ..routers.index import load_routes
from ..schemas.menu_items import MenuItemCreate


@pytest.fixture
def client(mocker):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    def get_test_db():
        with Session(engine) as session:
            yield session

    try:
        mocker.patch.object(model_loader, "engine", engine)
        model_loader.index()
        app = FastAPI()
        load_routes(app)
        app.dependency_overrides[get_db] = get_test_db
        with TestClient(app) as test_client:
            yield test_client
    finally:
        engine.dispose()


@pytest.fixture
def menu_item_data():
    return {
        "dish_name": "Tomato Toast",
        "ingredients": "Sourdough, tomato, basil",
        "price": "6.50",
        "calories": 320,
        "food_category": "Breakfast",
    }


@pytest.fixture
def menu_item(client, menu_item_data):
    response = client.post("/menu-items/", json=menu_item_data)
    assert response.status_code == 201
    return response.json()


def test_create_menu_item(menu_item, menu_item_data):
    assert menu_item["id"] > 0
    assert menu_item == {"id": menu_item["id"], **menu_item_data}


def test_read_menu_item(client, menu_item):
    response = client.get(f"/menu-items/{menu_item['id']}")
    assert response.status_code == 200
    assert response.json() == menu_item


def test_read_all_menu_items(client, menu_item):
    response = client.get("/menu-items/")
    assert response.status_code == 200
    assert response.json() == [menu_item]


@pytest.mark.parametrize(
    ("params", "expected_names"),
    [
        ({"food_category": "bReAkFaSt"}, {"Tomato Toast", "Berry Bowl"}),
        ({"food_category": "break"}, set()),
        ({"search": "TOMATO"}, {"Tomato Toast", "Garden Salad"}),
        ({"food_category": "BREAKFAST", "search": "tomato"}, {"Tomato Toast"}),
        ({"search": "%"}, {"Berry Bowl"}),
    ],
)
def test_filter_menu_items(client, menu_item, menu_item_data, params, expected_names):
    additional_items = [
        {"dish_name": "Berry Bowl", "ingredients": "100% blueberries"},
        {
            "dish_name": "Garden Salad",
            "ingredients": "Lettuce and tomato",
            "food_category": "Lunch",
        },
        {"dish_name": "Black Coffee", "ingredients": None, "food_category": "Drinks"},
    ]
    for item in additional_items:
        response = client.post("/menu-items/", json={**menu_item_data, **item})
        assert response.status_code == 201

    response = client.get("/menu-items/", params=params)
    assert response.status_code == 200
    assert {item["dish_name"] for item in response.json()} == expected_names


def test_update_menu_item(client, menu_item):
    path = f"/menu-items/{menu_item['id']}"
    changes = {"price": "7.25", "food_category": "Lunch", "ingredients": None}
    response = client.put(path, json=changes)
    assert response.status_code == 200
    assert response.json() == {**menu_item, **changes}
    assert client.get(path).json() == response.json()


def test_delete_menu_item(client, menu_item):
    path = f"/menu-items/{menu_item['id']}"
    response = client.delete(path)
    assert response.status_code == 204
    assert response.content == b""
    assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    ("method", "kwargs"),
    [("GET", {}), ("PUT", {"json": {}}), ("DELETE", {})],
)
def test_missing_menu_item_returns_404(client, method, kwargs):
    response = client.request(method, "/menu-items/123", **kwargs)
    assert response.status_code == 404


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (SQLAlchemyError("session error"), "session error"),
        (IntegrityError(None, None, ValueError("constraint failed")), "constraint failed"),
    ],
)
def test_create_menu_item_rolls_back_database_errors(mocker, menu_item_data, error, detail):
    db = mocker.Mock(spec=Session)
    db.commit.side_effect = error
    request = MenuItemCreate(**menu_item_data)

    with pytest.raises(HTTPException) as exc_info:
        controller.create(db, request)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == detail
    db.rollback.assert_called_once_with()
