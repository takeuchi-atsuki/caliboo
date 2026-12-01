"""承認済み観点: 解釈契約と、通常取込・自動worker・holdout共通の根拠検証。"""

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import text

from caliboo_api.data.agent_jobs import create_job
from caliboo_api.db import bootstrap_db, session_scope
from caliboo_api.extension_models import AgentJob, StrengthCandidate, StrengthInterpretation
from caliboo_api.models import User
from caliboo_api.schemas.agent_jobs import StrengthResult
from caliboo_api.services import ai_worker, job_inference, llm, local_strength
from caliboo_api.services.strength_materials import normalize_strength_materials
from caliboo_api.services.strength_result import validate_evidence

TRACE = dict(provider="codex_agent", model="test", promptVersion="profile-test")


@pytest.mark.parametrize("single_record", [True, False])
def test_local_strength_resolves_only_selected_original_passages(monkeypatch, single_record):
    snapshot = materials()
    if single_record:
        snapshot["sources"] = snapshot["sources"][:2]
    original = "  検証した。\n\n  差分を照合した。  "
    snapshot["sources"][0]["text"] = original

    def generate(instructions, inputs, output_type, config):
        assert "AI代替" in instructions and "0〜3" in instructions
        assert output_type is (local_strength.AbilityBatch if single_record
                               else local_strength.ReferencedBatch)
        assert "passages" not in inputs["sources"][1]  # Problemは背景情報だけ
        assert inputs["sources"][0]["passages"][1] == {"ref": 2, "text": "差分を照合した。"}
        data = dict(label="根拠を照合する力", skillCode="TEST", confidence=80,
                    summary="差分を確認できた。", scopeNote="観測した範囲。", growthAction="手順を残す。",
                    evidenceRefs=[2])
        if single_record:
            with pytest.raises(ValidationError):
                output_type(candidates=[{**data, "kind": "work_style"}], notes="観測範囲")
        else:
            other_ref = inputs["sources"][2]["passages"][0]["ref"]
            data.update(kind="work_style", evidenceRefs=[2, other_ref])
        return output_type(candidates=[data], notes="観測範囲")

    monkeypatch.setattr(llm, "generate_json", generate)
    config = llm.LLMSettings("4b", provider="ollama")
    output = job_inference.generate("strength", snapshot, {}, config)
    assert validate_evidence(output, snapshot)
    assert snapshot["sources"][0]["text"] == original
    assert output.candidates[0].evidence[0].model_dump() == {
        "materialId": "report:1:keep", "quote": "差分を照合した。"}
    assert output.trace.promptVersion == local_strength.PROMPT_VERSION


def test_local_strength_rejects_unknown_reference(monkeypatch):
    def generate(instructions, inputs, output_type, config):
        return output_type(candidates=[dict(label="確かめる力", skillCode="TEST", confidence=80,
                                            summary="照合した。", scopeNote="資料内。", growthAction="手順化。",
                                            evidenceRefs=[99999])], notes="根拠")

    monkeypatch.setattr(llm, "generate_json", generate)
    with pytest.raises(llm.LLMError, match="invalid_evidence"):
        config = llm.LLMSettings("4b", provider="ollama")
        job_inference.generate("strength", materials(), {}, config)


def test_local_passages_preserve_source_substrings_and_input_limit():
    assert list(local_strength.quote_passages(" \r\n\t")) == []
    text = "   SQL。次。\r\n\r\n  " + "文" * 485
    passages = list(local_strength.quote_passages(text))
    assert passages[:2] == ["SQL。", "次。"]
    assert "".join(passages[2:]) == "文" * 485
    assert all(part in text and 0 < len(part) <= 240 for part in passages)
    snapshot = materials()
    snapshot["sources"][0]["text"] = " " * 200_001 + "記録。"
    with pytest.raises(llm.LLMError, match="input_too_large"):
        local_strength.generate("", snapshot, {}, llm.LLMSettings("4b", provider="ollama"))


def materials():
    sources = [
        dict(id="report:1:keep", kind="report", field="keep", text="境界を確認した。",
             date="2026-09-27", evidenceEligible=True),
        dict(id="report:1:problem", kind="report", field="problem", text="説明に困った。",
             date="2026-09-27", evidenceEligible=False),
        dict(id="submission:2:answer", kind="submission", field="answer",
             text="結果を照合した。", date="2026-09-28", evidenceEligible=True),
        dict(id="submission:2:feedback", kind="submission", field="feedback",
             text="丁寧な確認。", date="2026-09-28", evidenceEligible=True),
        dict(id="submission:3:feedback", kind="submission", field="feedback",
             text="追加の所見。", date="2026-09-29", evidenceEligible=True),
    ]
    return normalize_strength_materials({"sources": sources})


def evidence(*source_ids):
    sources = {source["id"]: source for source in materials()["sources"]}
    return [dict(materialId=source_id, quote=sources[source_id]["text"])
            for source_id in source_ids]


def candidate(kind="work_style", source_ids=("report:1:keep", "submission:2:answer")):
    return dict(kind=kind, skillCode="TEST", label="確かめながら進める",
                summary="異なる仕事で結果を照合した。", scopeNote="2件の記録で観測した範囲。",
                confidence=80, growthAction="別の課題でも試す", evidence=evidence(*source_ids))


def result(*candidates):
    return StrengthResult.model_validate(dict(trace=TRACE, candidates=list(candidates),
                                              notes="原文で確認した"))


def test_work_style_requires_interpretation_and_distinct_self_records():
    valid = candidate()
    assert validate_evidence(result(valid, candidate(kind="ability")), materials())
    for field in ("summary", "scopeNote"):
        invalid = {**valid, field: "  "}
        with pytest.raises(ValidationError):
            result(invalid)

    rejected = [
        ["report:1:keep", "report:1:keep"],
        ["submission:2:answer", "submission:2:feedback"],
        ["submission:2:feedback", "submission:2:feedback"],
        ["submission:2:feedback", "submission:3:feedback"],
        ["report:1:keep", "submission:3:feedback"],
        ["report:1:problem", "submission:2:answer"],
    ]
    for source_ids in rejected:
        with pytest.raises(HTTPException) as error:
            validate_evidence(result(candidate(source_ids=source_ids)), materials())
        assert error.value.status_code == 422
    with pytest.raises(HTTPException):
        validate_evidence(result(candidate(), candidate()), materials())
    invalid_quote = candidate()
    invalid_quote["evidence"][0]["quote"] = "原文にない達成"
    with pytest.raises(HTTPException):
        validate_evidence(result(invalid_quote), materials())


def test_automatic_worker_uses_shared_profile_contract(user_ids, monkeypatch):
    user_id = user_ids["yuki"]
    with session_scope() as session:
        job = create_job(session, user_id, "strength", materials())
        session.commit()
        job_id = job.id

    monkeypatch.setattr(job_inference, "generate", lambda kind, snapshot, context, config:
                        result(candidate()))
    assert ai_worker.process_next(llm.LLMSettings("test-model", "test-secret", 1))
    with session_scope() as session:
        assert session.get(AgentJob, job_id).status == "completed"
        row = session.query(StrengthCandidate).filter_by(job_id=job_id).one()
        interpretation = session.get(StrengthInterpretation, row.id)
        assert (interpretation.kind, interpretation.summary, interpretation.scope_note) == (
            "work_style", "異なる仕事で結果を照合した。", "2件の記録で観測した範囲。")

    with session_scope() as session:
        second = create_job(session, user_id, "strength", materials(), {"revision": 2})
        session.commit()
        second_id = second.id
    monkeypatch.setattr(job_inference, "generate", lambda kind, snapshot, context, config:
                        result(candidate(source_ids=["report:1:keep", "report:1:keep"])))
    assert ai_worker.process_next(llm.LLMSettings("test-model", "test-secret", 1))
    with session_scope() as session:
        assert session.get(AgentJob, second_id).status == "failed"
        assert session.query(StrengthCandidate).filter_by(job_id=second_id).count() == 0


def test_existing_database_gets_additional_interpretation_table(user_ids):
    # !NOTE: 既存DBへ旧テーブルのALTERを要求せず、新しいテーブルだけを作れることを確認する。
    with session_scope() as session:
        session.execute(text("DROP TABLE strength_interpretations"))
        session.commit()
    bootstrap_db()
    with session_scope() as session:
        assert session.execute(text("SELECT COUNT(*) FROM strength_interpretations")).scalar() == 0
        assert session.get(User, user_ids["yuki"]) is not None
