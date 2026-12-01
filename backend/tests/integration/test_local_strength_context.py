"""長い日報群から、離れた2件の原文を根拠とする仕事の傾向を講師まで届ける。"""

from caliboo_api.services import ai_worker, llm, ollama_context


def test_work_style_across_contexts(other_member_client, admin_client, monkeypatch):
    member = other_member_client
    user_id = member.get("/api/auth/me").raise_for_status().json()["id"]
    first = "欠損のある行まで実測値と照合した。"
    last = "復元した後も期待値と一致することを確認した。"
    expected = {}
    for date, keep, quote in [
        ("2026-09-28", first, first),
        ("2026-09-29", "\n".join(f"SELECT value FROM measurements WHERE id = {i};"
                                 for i in range(450)) + "\n" + last, last),
    ]:
        saved = member.post("/api/report", json={
            "date": date, "keep": keep, "problem": "", "try": "次は別環境でも検証する。",
            "mood": [], "moodComment": "", "status": "submitted",
        }).raise_for_status().json()
        expected[f"report:{saved['id'].rsplit('_', 1)[1]}:keep"] = quote
    calls = []

    def choose_quotes(instructions, inputs, output_type, config):
        assert ollama_context.input_tokens(instructions, inputs, output_type, config) <= 5888
        refs = [p["ref"] for source in inputs["sources"] for p in source["passages"]
                if source["evidenceEligible"] and p["text"] in expected.values()]
        calls.append(output_type.__name__)
        if output_type.__name__.endswith("Observations"):
            return output_type(evidenceRefs=refs, contextRefs=[])
        return output_type(candidates=[{
            "label": "失敗後の結果を確認する", "kind": "work_style", "skillCode": "TEST",
            "summary": "欠損と復元の両方で確認した", "scopeNote": "今回の日報2件に限る",
            "growthAction": "次も期待値と比較する", "confidence": 80, "evidenceRefs": refs,
        }], notes="日報間で共通する行動を確認")

    monkeypatch.setattr(llm, "generate_json", choose_quotes)
    monkeypatch.setattr(ollama_context, "model_digest", lambda config: "a" * 64)
    assert ai_worker.process_next(llm.LLMSettings(llm.OLLAMA_MODEL, provider="ollama"))
    assert calls.count("MapObservations") >= 2 and calls[-1] == "ReferencedBatch"
    view = member.get("/api/development/strengths").raise_for_status().json()
    assert view["candidates"] == [] and view["reviewPending"]
    assert [j["status"] for j in view["jobs"]] == ["completed", "superseded"]
    review = admin_client.get("/api/development/strengths", params={"userId": user_id}).json()
    candidate, = review["candidates"]
    assert (candidate["kind"], candidate["status"]) == ("work_style", "pending")
    assert {e["materialId"]: e["quote"] for e in candidate["evidence"]} == expected
