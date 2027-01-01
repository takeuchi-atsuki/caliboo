"""テストと合成サンプル専用。アプリの接続URLは参照しない。"""

import os
import socket
from contextlib import contextmanager
from functools import cache
from typing import Iterator
from uuid import uuid4

from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool
from sqlalchemy.schema import CreateSchema, DropSchema

from caliboo_api.config import postgres_url
from caliboo_api.db import dispose_engine
from caliboo_api.migrate import migration_config, migration_transaction

DEFAULT_TEST_URL = "postgresql+psycopg://caliboo_test@127.0.0.1:55432/caliboo_test"


@cache
def _docker_host() -> str:
    return socket.gethostbyname("db")


def test_database_url() -> URL:
    url = postgres_url(os.environ.get("CALIBOO_TEST_DATABASE_URL", DEFAULT_TEST_URL))
    if (url.database != "caliboo_test" or url.host not in {"localhost", "127.0.0.1", "::1", "db"}
            or url.query):
        raise ValueError("ローカルの caliboo_test 専用URLを指定してください。")
    address = _docker_host() if url.host == "db" else url.host
    if address == "localhost":
        address = "127.0.0.1"
    return url.update_query_dict({"hostaddr": address})


@contextmanager
def isolated_postgres(*, migrate: bool = True) -> Iterator[URL]:
    """専用DBにランダムなスキーマを作成。接続先の上書きやpublicへのフォールバックを防ぐ。"""
    url = test_database_url()
    schema = "test_" + uuid4().hex
    admin = create_engine(url, poolclass=NullPool, hide_parameters=True)
    with admin.begin() as connection:
        if connection.scalar(text("SELECT current_database()")) != "caliboo_test":
            raise RuntimeError("テスト専用DBに接続できません。")
        connection.execute(CreateSchema(schema))
    try:
        target = url.update_query_dict({"options": f"-csearch_path={schema}"})
        if migrate:
            with migration_transaction(target) as connection:
                command.upgrade(migration_config(connection), "head")
        yield target
    finally:
        dispose_engine()
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
