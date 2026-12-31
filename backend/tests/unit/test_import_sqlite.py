"""一方向の旧DB取込だけでSQLiteを使用する。アプリと移行先は実PostgreSQL。"""

from pathlib import Path
import sqlite3
import sys

import pytest
from sqlalchemy import JSON, BigInteger, Integer, MetaData, create_engine, insert, null, text
from sqlalchemy.engine import URL

from caliboo_api import import_sqlite
from caliboo_api.extension_models import Base
from caliboo_api.migrate import migration_transaction


@pytest.fixture()
def snapshot(tmp_path: Path) -> Path:
    path = tmp_path / "legacy.db"
    engine = create_engine(URL.create("sqlite", database=str(path)))
    legacy = MetaData()
    for table in Base.metadata.sorted_tables:
        original = table.to_metadata(legacy)
        for column in original.c:
            if isinstance(column.type, BigInteger):
                column.type = Integer()
    users = legacy.tables["users"]
    users.dialect_options["sqlite"]["autoincrement"] = True
    with engine.begin() as connection:
        legacy.create_all(connection)
        for user_id in (3, 99):
            connection.execute(insert(users).values(
                id=user_id, login_id=str(user_id), role="member", display_name="移行前",
                created_at="2026-12-31T12:00:00+00:00",
            ))
        connection.execute(users.delete().where(users.c.id == 99))
        connection.execute(insert(legacy.tables["account_states"]).values(
            user_id=3, active=False,
        ))
        for job_id, result in enumerate([JSON.NULL, null(), {"明細": [True, None, "引用"]}], 1):
            connection.execute(insert(legacy.tables["agent_jobs"]).values(
                id=job_id, user_id=3, kind="strength", fingerprint=str(job_id),
                status="pending", materials={"sources": []}, created_at="2026", result=result,
            ))
    engine.dispose()
    return path


def test_transfer_is_verified_read_only_and_keeps_deleted_id_floor(snapshot, empty_postgres):
    before = snapshot.read_bytes()
    counts = import_sqlite.transfer(snapshot, empty_postgres)
    assert counts["users"] == 1 and counts["agent_jobs"] == 3
    assert import_sqlite.transfer(snapshot, empty_postgres, verify=True) == counts
    assert snapshot.read_bytes() == before
    with pytest.raises(ValueError, match="空ではありません"):
        import_sqlite.transfer(snapshot, empty_postgres)
    with migration_transaction(empty_postgres) as connection:
        assert connection.scalar(text("SELECT active FROM account_states")) is False
        assert connection.execute(text(
            "SELECT result IS NULL FROM agent_jobs ORDER BY id"
        )).scalars().all() == [False, True, False]
        assert connection.scalar(text("SELECT nextval('users_id_seq')")) == 100


def test_import_failure_rolls_back_rows_and_sequence(snapshot, postgres_db, monkeypatch):
    original = import_sqlite._sequences

    def fail_after_restart(source, target, *, verify):
        original(source, target, verify=verify)
        assert target.scalar(text("SELECT count(*) FROM users")) == 1
        raise RuntimeError("injected failure")

    monkeypatch.setattr(import_sqlite, "_sequences", fail_after_restart)
    with pytest.raises(RuntimeError, match="injected failure"):
        import_sqlite.transfer(snapshot, postgres_db)
    with migration_transaction(postgres_db) as connection:
        assert connection.scalar(text("SELECT count(*) FROM users")) == 0
        assert connection.scalar(text("SELECT nextval('users_id_seq')")) == 1


def test_snapshot_schema_mismatch_does_not_initialize_target(tmp_path, empty_postgres):
    path = tmp_path / "empty.db"
    path.touch()
    with pytest.raises(ValueError, match="テーブル構成"):
        import_sqlite.transfer(path, empty_postgres)
    with migration_transaction(empty_postgres) as connection:
        assert connection.scalar(text("SELECT to_regclass('alembic_version')")) is None


def test_snapshot_invalid_link_is_rejected_before_ddl(snapshot, empty_postgres):
    with sqlite3.connect(snapshot) as connection:
        connection.execute("UPDATE account_states SET user_id = 1234")
    connection.close()
    with pytest.raises(ValueError, match="外部キー"):
        import_sqlite.transfer(snapshot, empty_postgres)
    with migration_transaction(empty_postgres) as target:
        assert not target.scalar(text("SELECT to_regclass('users')"))


def test_snapshot_invalid_column_is_rejected(snapshot, empty_postgres):
    with sqlite3.connect(snapshot) as connection:
        connection.execute("ALTER TABLE users ADD COLUMN unexpected TEXT")
    connection.close()
    with pytest.raises(ValueError, match="列構成"):
        import_sqlite.transfer(snapshot, empty_postgres)


def test_import_cli_verify_detects_changes_and_redacts_data(
    snapshot, empty_postgres, monkeypatch, capsys,
):
    monkeypatch.setenv("CALIBOO_DATABASE_URL", empty_postgres.render_as_string(hide_password=False))
    monkeypatch.setattr(sys, "argv", ["import_sqlite", str(snapshot)])
    import_sqlite.main()
    assert "照合成功" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["import_sqlite", str(snapshot), "--verify"])
    with migration_transaction(empty_postgres) as connection:
        connection.execute(text("UPDATE users SET display_name = '機密ダミー'"))
    with pytest.raises(SystemExit) as error:
        import_sqlite.main()
    assert error.value.code == 1
    output = capsys.readouterr()
    assert "機密ダミー" not in output.err + output.out
    assert "postgresql+" not in output.err + output.out
    with migration_transaction(empty_postgres) as connection:
        assert connection.scalar(text("SELECT nextval('users_id_seq')")) == 100
    with pytest.raises(ValueError, match="次のID"):
        import_sqlite.transfer(snapshot, empty_postgres, verify=True)


def test_invalid_boolean_is_not_silently_converted(snapshot, empty_postgres):
    with sqlite3.connect(snapshot) as connection:
        connection.execute("UPDATE account_states SET active = 2")
    connection.close()
    with pytest.raises(ValueError, match="真偽値"):
        import_sqlite.transfer(snapshot, empty_postgres)
