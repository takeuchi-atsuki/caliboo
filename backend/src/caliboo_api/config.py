"""アプリ設定。DBの資格情報はログや設定オブジェクトの表示に含めない。"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

DEFAULT_DATABASE_URL = "postgresql+psycopg://caliboo@127.0.0.1:55432/caliboo"
_TRUE_VALUES = {"1", "true"}


def _parse_bool_env(value: str | None) -> bool:
    return value is not None and value.strip().lower() in _TRUE_VALUES


def postgres_url(value: str | URL) -> URL:
    try:
        url = make_url(value)
    except (ArgumentError, ValueError):
        raise ValueError("PostgreSQL の接続URLを確認してください。") from None
    if url.drivername not in {"postgresql", "postgresql+psycopg"} or not url.database:
        raise ValueError("データベース名を含む PostgreSQL URL が必要です。")
    password_file = os.environ.get("CALIBOO_DB_PASSWORD_FILE")
    if password_file and url.password is None:
        url = url.set(password=Path(password_file).read_text(encoding="utf-8").rstrip("\r\n"))
    return url.set(drivername="postgresql+psycopg")


@dataclass(frozen=True)
class Settings:
    database_url: URL = field(repr=False)
    cookie_secure: bool


def get_settings(*, shared: bool = False) -> Settings:
    value = os.environ.get("CALIBOO_DATABASE_URL")
    secret = os.environ.get("CALIBOO_DATABASE_URL_FILE")
    if secret and value is None:
        value = Path(secret).read_text(encoding="utf-8").strip()
    shared = shared or _parse_bool_env(os.environ.get("CALIBOO_SHARED"))
    if shared and not value:
        raise ValueError("共有DBの接続URLが設定されていません。")
    url = postgres_url(DEFAULT_DATABASE_URL if value is None else value)
    if shared:
        # URLのパラメーターでホスト・認証方式を上書きさせない。
        allowed = {"sslmode", "sslrootcert", "connect_timeout", "application_name"}
        if (not url.host or not url.username or url.host.startswith("/")
                or url.query.get("sslmode") != "verify-full" or set(url.query) - allowed
                or any(not isinstance(v, str) for v in url.query.values())):
            raise ValueError("共有DBにはホスト・ユーザー名と sslmode=verify-full が必要です。")
        url = url.update_query_dict(
            {"sslrootcert": "system", "connect_timeout": "15", **url.query},
        )
    return Settings(
        database_url=url,
        cookie_secure=_parse_bool_env(os.environ.get("CALIBOO_COOKIE_SECURE")),
    )
