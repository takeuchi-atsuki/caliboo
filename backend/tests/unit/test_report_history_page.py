import caliboo_api.db as db
from caliboo_api.models import Report, User


def add_report(login_id, date, status="submitted"):
    with db.session_scope() as session:
        user_id = session.query(User.id).filter_by(login_id=login_id).scalar()
        report = Report(
            user_id=user_id,
            date=date,
            status=status,
            keep="Keepの本文",
            problem="Problemの本文",
            try_="Tryの本文",
            mood=None,
            mood_comment="コメント",
            saved_at="2026-11-21T00:00:00Z",
        )
        session.add(report)
        session.commit()
        return report.id


def test_history_page_limits_rows_and_preserves_date_and_id_order(client):
    path = "/api/report/history/page"
    assert client.get(path).json() == {"history": [], "nextBeforeId": None}
    ids = [add_report("yuki", "2026-11-20") for _ in range(31)]
    older_id = add_report("yuki", "2026-11-19")
    add_report("yuki", "2026-11-21", status="draft")
    add_report("sora", "2026-11-21")

    first = client.get(path).json()
    assert first == {
        "history": [{"id": row_id, "date": "2026-11-20", "mood": []} for row_id in ids[:0:-1]],
        "nextBeforeId": ids[1],
    }

    # ページ送りの途中で先頭に行が追加されても、同じ日付の既読行は繰り返さない。
    add_report("yuki", "2026-11-20")
    second = client.get(path, params={"beforeId": first["nextBeforeId"]}).json()
    assert second == {
        "history": [
            {"id": ids[0], "date": "2026-11-20", "mood": []},
            {"id": older_id, "date": "2026-11-19", "mood": []},
        ],
        "nextBeforeId": None,
    }


def test_only_own_submitted_reports_can_be_read_or_used_as_cursors(client, other_member_client):
    submitted_id = add_report("yuki", "2026-11-20")
    draft_id = add_report("yuki", "2026-11-19", status="draft")

    detail = client.get(f"/api/report/history/{submitted_id}")
    assert detail.status_code == 200
    assert detail.json() == {
        "date": "2026-11-20",
        "keep": "Keepの本文",
        "problem": "Problemの本文",
        "try": "Tryの本文",
        "mood": [],
        "moodComment": "コメント",
    }

    for account, report_id in [(client, draft_id), (other_member_client, submitted_id)]:
        assert account.get(f"/api/report/history/{report_id}").status_code == 404
        page = account.get("/api/report/history/page", params={"beforeId": report_id})
        assert page.status_code == 404
