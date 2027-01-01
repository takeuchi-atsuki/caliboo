import pytest
from sqlalchemy import text

import caliboo_api.db as db
from caliboo_api.migrate import migration_transaction
from caliboo_api.models import Department


def test_init_engine_connects_to_isolated_postgres(postgres_db):
    db.init_engine(postgres_db)
    with db.session_scope() as session:
        assert session.scalar(text("SELECT current_database()")) == "caliboo_test"
        assert session.scalar(text("SELECT current_schema()")).startswith("test_")


def test_get_session_raises_when_not_initialized(monkeypatch):
    monkeypatch.setattr(db, "_engine", None)
    monkeypatch.setattr(db, "_SessionLocal", None)

    with pytest.raises(RuntimeError):
        next(db.get_session())


def test_bootstrap_db_raises_when_not_initialized(monkeypatch):
    monkeypatch.setattr(db, "_engine", None)
    monkeypatch.setattr(db, "_SessionLocal", None)

    with pytest.raises(RuntimeError):
        db.bootstrap_db()


def test_session_scope_yields_usable_session(postgres_db):
    db.init_engine(postgres_db)
    db.bootstrap_db()

    with db.session_scope() as session:
        assert session.query(Department).first() is not None


def test_bootstrap_db_raises_when_legacy_schema_is_detected(empty_postgres):
    """未管理の旧スキーマに対し、削除や自動上書きは行わず移行手順を案内する。"""
    with migration_transaction(empty_postgres) as connection:
        connection.execute(text("CREATE TABLE home_profile (id INTEGER PRIMARY KEY)"))
    db.init_engine(empty_postgres)

    with pytest.raises(RuntimeError, match="migrate upgrade"):
        db.bootstrap_db()


def test_bootstrap_db_does_not_raise_for_brand_new_empty_database(postgres_db):
    db.init_engine(postgres_db)
    db.bootstrap_db()

    with db.session_scope() as session:
        assert session.query(Department).count() == 6
