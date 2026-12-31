import pytest
from fastapi.testclient import TestClient

import caliboo_api.db as db
from caliboo_api.main import app
from caliboo_api.models import User

_SEED_PASSWORDS = {
    "yuki": "caliboo-yuki",
    "sora": "caliboo-sora",
    "haruka": "caliboo-haruka",
    "sensei": "caliboo-sensei",
}


@pytest.fixture()
def user_ids(bootstrapped_db) -> dict[str, int]:
    """データ層(`data/*.py`)を直接呼ぶテストが、シード済みユーザーの
    `login_id → id`を引けるようにする。"""
    with db.session_scope() as session:
        return {user.login_id: user.id for user in session.query(User).all()}


def _login(login_id: str) -> TestClient:
    test_client = TestClient(app)
    response = test_client.post(
        "/api/auth/login",
        json={"loginId": login_id, "password": _SEED_PASSWORDS[login_id]},
    )
    assert response.status_code == 200
    return test_client


@pytest.fixture()
def login_as(app_client: TestClient):
    """`app_client`と同じengineを共有する、専用Cookie jarを持つ新規クライアントでログインする。"""

    def _factory(login_id: str) -> TestClient:
        return _login(login_id)

    return _factory


@pytest.fixture()
def client(login_as) -> TestClient:
    """member(yuki)としてログイン済みのクライアント(既存テストの大半をそのまま通す)。"""
    return login_as("yuki")


@pytest.fixture()
def admin_client(login_as) -> TestClient:
    """admin(sensei)としてログイン済みのクライアント。"""
    return login_as("sensei")


@pytest.fixture()
def other_member_client(login_as) -> TestClient:
    """`client`(yuki)とは別のmember(sora)としてログイン済みのクライアント。

    ユーザー間のデータ分離を確認するために使う。
    """
    return login_as("sora")


@pytest.fixture()
def third_member_client(login_as) -> TestClient:
    """`client`(yuki)・`other_member_client`(sora)とは別のmember(haruka)としてログイン
    済みのクライアント。日報シードを持つ新入社員として使う。"""
    return login_as("haruka")


@pytest.fixture()
def anonymous_client(app_client: TestClient) -> TestClient:
    """ログインしていないクライアント。"""
    return TestClient(app)
