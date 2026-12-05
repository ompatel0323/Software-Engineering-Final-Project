import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from ..dependencies.database import get_db
from ..models import model_loader
from ..routers.index import load_routes


@pytest.fixture
def db_engine(mocker):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    try:
        mocker.patch.object(model_loader, "engine", engine)
        model_loader.index()
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(db_engine):
    def get_test_db():
        with Session(db_engine) as session:
            yield session

    app = FastAPI()
    load_routes(app)
    app.dependency_overrides[get_db] = get_test_db
    with TestClient(app) as test_client:
        yield test_client
