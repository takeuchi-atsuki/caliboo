"""ci_shared.py 専用。使い捨ての共有 DB にアプリ用ロールで接続する。"""

import sys

from sqlalchemy import select, text

from caliboo_api import db
from caliboo_api.config import get_settings
from caliboo_api.data.account_data import initialize_profile, now_iso
from caliboo_api.models import HomeProfile, User


def check(phase: str, name: str, developers: list[str]) -> None:
    settings = get_settings(shared=True)
    assert settings.database_url.host == "database"
    assert settings.database_url.database == "caliboo_shared"
    assert settings.database_url.username == name
    db.init_engine(settings.database_url)
    try:
        db.bootstrap_db()
        with db.session_scope() as session:
            assert session.scalar(text("SELECT current_user")) == name
            assert session.scalar(text("SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()"))
            assert session.scalar(text("SELECT count(*) FROM departments")) > 0
            assert not session.scalar(text("SELECT has_schema_privilege('public', 'CREATE')"))
            version_write = text("SELECT has_table_privilege('alembic_version', 'UPDATE')")
            assert not session.scalar(version_write)
            assert session.scalar(text("SELECT has_table_privilege('reports', 'INSERT')"))
            if phase == "write":
                user = User(login_id=name, display_name=name, role="member", created_at=now_iso())
                session.add(user)
                session.flush()
                initialize_profile(session, user.id)
                session.commit()
            else:
                # デモアカウントの混入、書き込みの欠落、ユーザーとプロフィールの不整合を検出。
                assert phase == "verify"
                users = select(User.login_id).order_by(User.login_id)
                assert list(session.scalars(users)) == developers
                assert list(session.scalars(users.join(HomeProfile))) == developers
                print(f"{name} confirmed {len(developers)} profiles over TLS")
    finally:
        db.dispose_engine()


if __name__ == "__main__":
    check(sys.argv[1], sys.argv[2], sys.argv[3:])
