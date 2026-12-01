import sqlite3
from contextlib import closing

from caliboo_api import db
from caliboo_api.data.ojt_history import append_message, thread_for
from caliboo_api.models import User


def test_restart_adds_missing_history_indexes_once(tmp_path):
    path = str(tmp_path / "history.db")
    db.init_engine(path)
    db.bootstrap_db()
    with db.session_scope() as session:
        user = session.query(User).filter_by(login_id="yuki").one()
        thread = thread_for(session, user.id, "dev")
        append_message(session, thread, "me", "既存の会話")
        session.commit()

    with closing(sqlite3.connect(path)) as connection:
        connection.execute("DROP INDEX ix_ojt_messages_thread_id_id")
        connection.execute("DROP INDEX ix_reports_history")
        connection.commit()

    db.bootstrap_db()
    with closing(sqlite3.connect(path)) as connection:
        for name, columns in (("ix_ojt_messages_thread_id_id", ["thread_id", "id"]),
                              ("ix_reports_history", ["user_id", "status", "date", "id"])):
            details = connection.execute(f'PRAGMA index_info("{name}")')
            assert [row[2] for row in details] == columns
        version = connection.execute("PRAGMA schema_version").fetchone()

    db.bootstrap_db()
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("PRAGMA schema_version").fetchone() == version
        assert connection.execute("SELECT text FROM ojt_messages").fetchall() == [("既存の会話",)]
