"""DDLだけを適用した一時PostgreSQLで、lifespanによるシードと認証を検証する。"""

from fastapi.testclient import TestClient
from sqlalchemy import select

from caliboo_api.main import app
from caliboo_api.migrate import migration_transaction
from caliboo_api.models import User


def test_lifespan_initializes_db_and_serves_home_summary(postgres_db):
    with TestClient(app) as client:
        login_response = client.post(
            "/api/auth/login", json={"loginId": "yuki", "password": "caliboo-yuki"}
        )
        assert login_response.status_code == 200

        response = client.get("/api/home/summary")

    assert response.status_code == 200
    body = response.json()
    assert body["user"]["name"] == "ユウキ"
    with migration_transaction(postgres_db) as connection:
        assert connection.scalar(select(User.id).where(User.login_id == "yuki")) is not None


def test_unauthenticated_request_returns_401_before_login(postgres_db):
    """lifespan直後、未ログインで保護APIを呼ぶと401になる(認証がmain.pyで強制されている)。"""
    with TestClient(app) as client:
        response = client.get("/api/home/summary")

    assert response.status_code == 401
