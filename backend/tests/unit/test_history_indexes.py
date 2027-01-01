from sqlalchemy import inspect, text

from caliboo_api import db
from caliboo_api.data.ojt_history import append_message, thread_for
from caliboo_api.models import User


def test_restart_adds_missing_history_indexes_once(bootstrapped_db, upgrade_existing):
    with db.session_scope() as session:
        user = session.query(User).filter_by(login_id="yuki").one()
        thread = thread_for(session, user.id, "dev")
        append_message(session, thread, "me", "既存の会話")
        session.commit()

    upgrade_existing("0002_features")
    inspector = inspect(db._engine)
    for table, name, columns in (
        ("ojt_messages", "ix_ojt_messages_thread_id_id", ["thread_id", "id"]),
        ("reports", "ix_reports_history", ["user_id", "status", "date", "id"]),
    ):
        indexes = {index["name"]: index["column_names"] for index in inspector.get_indexes(table)}
        assert indexes[name] == columns
    identities = text("SELECT 'ix_reports_history'::regclass::oid, "
                      "'ix_ojt_messages_thread_id_id'::regclass::oid")
    with db.session_scope() as session:
        version = session.execute(identities).one()

    db.bootstrap_db()
    with db.session_scope() as session:
        assert session.execute(identities).one() == version
        assert session.execute(text("SELECT text FROM ojt_messages")).all() == [("既存の会話",)]
