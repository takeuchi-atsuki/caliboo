"""単体・統合テスト共通のPostgreSQL隔離。各テストは実際のcommitを使える。"""

from collections.abc import Iterator
import sys

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL

from caliboo_api import db
from caliboo_api.main import app
from caliboo_api.migrate import migration_config, migration_transaction
from caliboo_api.testing import isolated_postgres, test_database_url


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    # !NOTE: Windows の asyncio は socketpair() を IPv4 ループバックで実装する。
    # pytest-socket の許可先をそのアドレスに限定し、外部への connect は禁止したままにする。
    if sys.platform == "win32":
        for item in items:
            if item.get_closest_marker("allow_hosts") is None:
                item.add_marker(pytest.mark.allow_hosts(["127.0.0.1"]))


def pytest_sessionstart() -> None:
    # pytest-socketの遮断前に、許可したComposeのDBサービス名だけを解決する。
    test_database_url()


@pytest.fixture()
def empty_postgres() -> Iterator[URL]:
    """移行そのものを検証するための空スキーマ。"""
    with isolated_postgres(migrate=False) as url:
        yield url


@pytest.fixture()
def postgres_db(monkeypatch) -> Iterator[URL]:
    """DDL適用済み、データ未投入。lifespanやCLIも同じスキーマへ接続する。"""
    with isolated_postgres() as url:
        monkeypatch.setenv("CALIBOO_DATABASE_URL", url.render_as_string(hide_password=False))
        monkeypatch.setenv("CALIBOO_DEMO_SEED", "true")
        yield url


@pytest.fixture()
def bootstrapped_db(postgres_db: URL) -> URL:
    db.init_engine(postgres_db)
    db.bootstrap_db()
    return postgres_db


@pytest.fixture()
def app_client(postgres_db: URL) -> Iterator[TestClient]:
    """同一テストのユーザー別クライアントはこのlifespanを共有する。"""
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def upgrade_existing(postgres_db: URL):
    """一時スキーマだけを旧版に戻し、開発環境と同じ履歴で更新する。"""
    def run(previous: str) -> None:
        with migration_transaction(postgres_db) as connection:
            command.downgrade(migration_config(connection), previous)
        with migration_transaction(postgres_db) as connection:
            command.upgrade(migration_config(connection), "head")
        db.bootstrap_db()

    return run
