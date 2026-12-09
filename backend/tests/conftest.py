from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./test_proxymanager.db"
os.environ["ENCRYPTION_KEY"] = "test-encryption-key"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef"

from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app.db import session as session_module
    from app.db.base import Base

    Base.metadata.drop_all(bind=session_module.engine)
    Base.metadata.create_all(bind=session_module.engine)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_token(client):
    response = client.post("/api/v1/auth/login", json={"email": "admin@proxymanager.com", "password": "Admin@123456"})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture()
def auth_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}

