import hashlib
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import caliboo_api.db as db
from caliboo_api.main import app
from caliboo_api.models import User, UserSession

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
    済みのクライアント。3人目の対象外新入社員が必要なテスト(課題案・個人宛て課題の
    可視性)で使う。"""
    return login_as("haruka")


@pytest.fixture()
def anonymous_client(app_client: TestClient) -> TestClient:
    """ログインしていないクライアント。"""
    return TestClient(app)


@pytest.fixture()
def expire_session():
    """ログイン済みクライアントの現在のセッションを、DB行を直接書き換えて期限切れにする。

    実際に12時間待つ・時計を進める手段が無いため、`auth/session.py`が参照する
    `expires_at`をテストから直接過去日時へ書き換える(セッション期限切れの内部実装への
    直接アクセス)。呼び出し元へは掃除確認用に`token_hash`を返す。
    """

    def _factory(target_client: TestClient) -> str:
        token = target_client.cookies.get("caliboo_session")
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
        with db.session_scope() as session:
            row = session.get(UserSession, token_hash)
            assert row is not None
            row.expires_at = past
            session.commit()
        return token_hash

    return _factory
