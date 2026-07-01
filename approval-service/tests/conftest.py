from __future__ import annotations

import base64
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import events
from app.database import Base, get_db
from app.main import app

_TEST_DB_URL = "sqlite:///./test_approval.db"

_engine = create_engine(_TEST_DB_URL, connect_args={"check_same_thread": False})
_Session = sessionmaker(autocommit=False, autoflush=False, bind=_engine)


@pytest.fixture(autouse=True)
def _reset_db():
    Base.metadata.create_all(bind=_engine)
    yield
    Base.metadata.drop_all(bind=_engine)


@pytest.fixture()
def db():
    session = _Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    def _override():
        yield db

    app.dependency_overrides[get_db] = _override
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def event_pub():
    pub = events.InMemoryEventPublisher()
    events.set_publisher(pub)
    yield pub
    events.set_publisher(events.LoggingEventPublisher())


# --- helpers ---

def make_token(workspace_id: str, user_id: str, actions: list[str]) -> str:
    payload = json.dumps({"workspace_id": workspace_id, "user_id": user_id, "actions": actions})
    return base64.b64encode(payload.encode()).decode()


ALL_ACTIONS = ["approval:read", "approval:create", "approval:decide", "approval:cancel"]


def auth(workspace_id: str, user_id: str = "usr_1", actions: list[str] | None = None) -> dict:
    return {"Authorization": f"Bearer {make_token(workspace_id, user_id, actions or ALL_ACTIONS)}"}


VALID_BODY = {
    "sourceType": "publication",
    "sourceId": "pub_123",
    "title": "Instagram reel draft",
    "description": "Needs final approval",
    "reviewerUserIds": ["usr_1", "usr_2"],
}
