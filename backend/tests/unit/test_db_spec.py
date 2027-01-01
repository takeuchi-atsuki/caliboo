from sqlalchemy import inspect

import caliboo_api.db as db
from caliboo_api.data.assignment_proposal_data import create_or_get_pending_proposal
from caliboo_api.data.seed.user_seed import USERS_SEED
from caliboo_api.models import AssignmentSubmission, Department, HomeProfile, User


def test_bootstrap_db_seeds_data_on_first_call(postgres_db):
    db.init_engine(postgres_db)

    db.bootstrap_db()

    with db.session_scope() as session:
        assert session.query(Department).count() == 6


def test_bootstrap_db_does_not_reseed_on_second_call(postgres_db):
    db.init_engine(postgres_db)

    db.bootstrap_db()
    db.bootstrap_db()

    with db.session_scope() as session:
        assert session.query(Department).count() == 6


def test_bootstrap_db_seeds_users_with_hashed_passwords(postgres_db):
    db.init_engine(postgres_db)

    db.bootstrap_db()

    with db.session_scope() as session:
        users_by_login_id = {user.login_id: user for user in session.query(User).all()}

    assert set(users_by_login_id) == {seed["login_id"] for seed in USERS_SEED}
    for seed in USERS_SEED:
        user = users_by_login_id[seed["login_id"]]
        assert user.role == seed["role"]
        assert user.display_name == seed["display_name"]
        assert user.password_hash != seed["password"]
        assert user.password_hash.startswith("scrypt$")


def test_bootstrap_db_gives_every_user_a_home_profile(postgres_db):
    """不変条件: 全ユーザーがhome_profileを1行持つ。"""
    db.init_engine(postgres_db)

    db.bootstrap_db()

    with db.session_scope() as session:
        user_count = session.query(User).count()
        profile_count = session.query(HomeProfile).count()

    assert user_count == 4
    assert profile_count == 4


def test_bootstrap_db_assigns_seeded_assignment_submissions_to_yuki(postgres_db):
    db.init_engine(postgres_db)

    db.bootstrap_db()

    with db.session_scope() as session:
        yuki = session.query(User).filter(User.login_id == "yuki").first()
        submission_user_ids = {
            row.user_id for row in session.query(AssignmentSubmission).all()
        }

    assert submission_user_ids == {yuki.id}


def test_bootstrap_db_creates_new_tables_for_pre_17_database_and_proposal_api_works(
    bootstrapped_db, upgrade_existing,
):
    """課題案導入前のテーブル構成に戻し、既存の日報から更新後も生成できることを確認する。"""
    upgrade_existing("0001_core")

    table_names = set(inspect(db._engine).get_table_names())
    assert {"assignment_proposals", "assignment_recipients"} <= table_names

    with db.session_scope() as session:
        haruka = session.query(User).filter(User.login_id == "haruka").first()
        assert haruka is not None
        haruka_id = haruka.id

    result = create_or_get_pending_proposal(haruka_id)
    detail, is_new = result
    assert is_new is True
    assert detail.status == "pending"
