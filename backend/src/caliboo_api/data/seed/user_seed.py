"""開発用ユーザーアカウントのシードデータ。

!NOTE: パスワードは平文のまま定義しているが、開発環境専用のダミーアカウントである
       (`db.bootstrap_db()`投入時に`auth/password.py`の`hash_password()`でハッシュ化
       してから保存する。DBに平文パスワードが残ることは無い)。本番運用を想定した
       値ではない。運用時はCALIBOO_DEMO_SEED=falseとし、manageで初期管理者を作成する。
"""

USERS_SEED = [
    {"login_id": login_id, "password": f"caliboo-{login_id}", "display_name": name, "role": role}
    for login_id, name, role in (
        ("yuki", "ユウキ", "member"),
        ("sora", "ソラ", "member"),
        ("haruka", "ハルカ", "member"),
        ("sensei", "佐藤先生", "admin"),
    )
]
