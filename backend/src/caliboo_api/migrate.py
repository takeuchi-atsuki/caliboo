"""PostgreSQLのDDLとモデルとの差分検査を同一トランザクションで実行する。"""

import argparse
from contextlib import contextmanager
from typing import Iterator

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from caliboo_api.config import get_settings, postgres_url


def migration_config(connection: Connection) -> Config:
    config = Config()
    config.set_main_option("script_location", "caliboo_api:migrations")
    config.attributes["connection"] = connection
    return config


def lock_schema(connection: Connection) -> None:
    # !NOTE: 同一DB・スキーマの起動、移行、取込を排他する。異なるテストは並行実行できる。
    connection.execute(text("SELECT pg_advisory_xact_lock(1128352834, hashtext(current_schema()))"))


def require_current(connection: Connection) -> None:
    script = ScriptDirectory.from_config(migration_config(connection))
    head = script.get_current_head()
    if not head or MigrationContext.configure(connection).get_current_heads() != (head,):
        raise RuntimeError(
            "DBが最新ではありません。python -m caliboo_api.migrate upgrade を実行してください。"
        )


@contextmanager
def migration_transaction(url: str | URL) -> Iterator[Connection]:
    engine = create_engine(postgres_url(url), poolclass=NullPool, hide_parameters=True)
    with engine.begin() as connection:
        connection.execute(text("SET LOCAL lock_timeout = '30s'"))
        lock_schema(connection)
        yield connection


def migrate(url: str | URL, *, check_only: bool = False) -> None:
    with migration_transaction(url) as connection:
        config = migration_config(connection)
        if not check_only:
            command.upgrade(config, "head")
        require_current(connection)
        # !NOTE: 変更の書き忘れがあれば、直前に適用したDDL・バージョン更新も取り消す。
        command.check(config)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("upgrade", "check"))
    parser.add_argument("--shared", action="store_true", help="共有DBの明示とTLS検証を必須にする")
    args = parser.parse_args()
    try:
        settings = get_settings(shared=args.shared)
        migrate(settings.database_url, check_only=args.operation == "check")
    except (CommandError, SQLAlchemyError, ValueError, OSError, RuntimeError) as error:
        # スキーマ変更中のDB例外にはレコードや認証情報が含まれることがある。
        parser.exit(1, f"マイグレーション失敗 ({type(error).__name__})。"
                    "接続先、TLS、権限、履歴、モデルとの差分を確認してください。\n")


if __name__ == "__main__":
    main()
