"""停止済みの旧Caliboo DBを読み取り専用で開き、空のPostgreSQLに一括移行する。"""

import argparse
import sqlite3
from contextlib import contextmanager
from itertools import zip_longest
from pathlib import Path
from typing import Iterator

from alembic import command
from psycopg import Connection as PgConnection, Error as PostgresError, sql
from psycopg.types.json import Json
from sqlalchemy import Boolean, JSON, String, Table, create_engine, func, inspect, select, text
from sqlalchemy.engine import URL, Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from caliboo_api.config import get_settings
from caliboo_api.extension_models import Base
from caliboo_api.migrate import migration_config, migration_transaction, require_current


@contextmanager
def _snapshot(path: Path) -> Iterator[Connection]:
    uri = path.resolve(strict=True).as_uri() + "?mode=ro"
    engine = create_engine(
        "sqlite://", creator=lambda: sqlite3.connect(uri, uri=True),
        poolclass=NullPool, hide_parameters=True,
    )
    with engine.connect() as source:
        source.exec_driver_sql("PRAGMA trusted_schema=OFF")
        source.exec_driver_sql("PRAGMA query_only=ON")
        source.exec_driver_sql("BEGIN")
        if source.exec_driver_sql("PRAGMA integrity_check").scalar_one_or_none() != "ok":
            raise ValueError("SQLiteの整合性検査に失敗しました。")
        if source.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise ValueError("SQLiteの外部キーに不整合があります。")
        inspector = inspect(source)
        if set(inspector.get_table_names()) != set(Base.metadata.tables):
            raise ValueError("移行元が対象版のCalibooテーブル構成と一致しません。")
        for table in Base.metadata.sorted_tables:
            columns = {c["name"] for c in inspector.get_columns(table.name)}
            if columns != set(table.c.keys()):
                raise ValueError(f"{table.name} の列構成が一致しません。")
            for column in table.c:
                if isinstance(column.type, Boolean):
                    invalid = select(1).select_from(table).where(column.not_in([0, 1])).limit(1)
                    if source.scalar(invalid):
                        raise ValueError(f"{table.name} の真偽値に変換できないデータがあります。")
        yield source


def _rows(connection: Connection, table: Table) -> Iterator[tuple]:
    # JSON nullとSQL NULLを別々に照合する。文字列の主キーは両DBでバイト順に揃える。
    json_columns = [c for c in table.c if isinstance(c.type, JSON)]
    flags = [c.is_(None) for c in json_columns]
    order = [
        c.collate("C") if connection.dialect.name == "postgresql" and isinstance(c.type, String)
        else c for c in table.primary_key
    ]
    statement = select(table, *flags).order_by(*order).execution_options(yield_per=500)
    with connection.execute(statement) as rows:
        for row in rows:
            yield tuple(row)


def _driver(target: Connection) -> PgConnection:
    driver = target.connection.driver_connection
    if not isinstance(driver, PgConnection):
        raise RuntimeError("PostgreSQLの接続がありません。")
    return driver


def _copy(source: Connection, target: Connection, table: Table) -> None:
    statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table.name), sql.SQL(", ").join(sql.Identifier(c.name) for c in table.c),
    )
    # 同じSQLAlchemyトランザクション内のpsycopg接続を使用し、全件をメモリに載せない。
    with _driver(target).cursor() as cursor, cursor.copy(statement) as copy:
        for row in _rows(source, table):
            values = list(row[:len(table.c)])
            nulls = iter(row[len(table.c):])
            for index, column in enumerate(table.c):
                if isinstance(column.type, JSON) and not next(nulls):
                    values[index] = Json(values[index])
            copy.write_row(values)


def _sequences(source: Connection, target: Connection, *, verify: bool) -> None:
    floors: dict[str, int] = {}
    if source.exec_driver_sql(
        "SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'"
    ).first():
        for name, value in source.exec_driver_sql("SELECT name, seq FROM sqlite_sequence"):
            floors[name] = value
    for table in Base.metadata.sorted_tables:
        column = table.autoincrement_column
        if column is None:
            continue
        highest = source.scalar(select(func.max(column))) or 0
        # AUTOINCREMENTで採番後に削除されたIDも再利用しない。
        next_id = max(0, highest, floors.get(table.name, 0)) + 1
        sequence = target.scalar(text(
            "SELECT relname FROM pg_class WHERE oid = "
            "pg_get_serial_sequence(:relation, :column)::regclass"
        ), {"relation": table.name, "column": column.name})
        if not sequence:
            raise ValueError(f"{table.name} の採番シーケンスがありません。")
        with _driver(target).cursor() as cursor:
            name = sql.Identifier(sequence)
            if not verify:
                # !NOTE: setval()はロールバックできない。RESTARTはDDLと一緒に取り消せる。
                cursor.execute(sql.SQL("ALTER SEQUENCE {} RESTART WITH {}").format(name, next_id))
            cursor.execute(sql.SQL("SELECT last_value, is_called FROM {}").format(name))
            if cursor.fetchone() != (next_id, False):
                raise ValueError(f"{table.name} の次のIDが一致しません。")


def transfer(path: Path, url: URL, *, verify: bool = False) -> dict[str, int]:
    """移行先の不一致・既存行・制約違反ではDDLとデータをまとめて取り消す。"""
    with _snapshot(path) as source, migration_transaction(url) as target:
        config = migration_config(target)
        if not verify:
            command.upgrade(config, "head")
        require_current(target)
        command.check(config)
        tables = Base.metadata.sorted_tables
        with _driver(target).cursor() as cursor:
            names = sql.SQL(", ").join(sql.Identifier(t.name) for t in tables)
            cursor.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(names))
        if not verify:
            for table in tables:
                if target.execute(select(1).select_from(table).limit(1)).first():
                    raise ValueError(f"移行先の {table.name} が空ではありません。")
            for table in tables:
                _copy(source, target, table)
        _sequences(source, target, verify=verify)
        counts = {}
        for table in tables:
            count = 0
            for left, right in zip_longest(_rows(source, table), _rows(target, table)):
                if left != right:
                    raise ValueError(f"{table.name} の内容または件数が一致しません。")
                count += 1
            counts[table.name] = count
        return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--verify", action="store_true", help="移行直後の照合のみ行う")
    args = parser.parse_args()
    try:
        counts = transfer(args.snapshot, get_settings().database_url, verify=args.verify)
    except (SQLAlchemyError, PostgresError, OSError, ValueError) as error:
        # DBの例外には行データが含まれ得る。内容や接続情報は出力しない。
        parser.exit(1, f"移行・照合に失敗しました ({type(error).__name__})。"
                    "移行元の構成・整合性、移行先の状態、接続設定を確認してください。\n")
    for name, count in counts.items():
        print(f"{name}: {count}")
    print(f"照合成功 {len(counts)}テーブル、{sum(counts.values())}行")


if __name__ == "__main__":
    main()
