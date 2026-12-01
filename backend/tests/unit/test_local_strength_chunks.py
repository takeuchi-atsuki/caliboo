"""ローカル強み解析の切り替え境界、原文位置、段階的な再試行と再開。"""

from collections import Counter

import pytest
from fastapi import HTTPException

from caliboo_api.services import llm, local_strength, local_strength_chunks as chunks
from caliboo_api.services import ollama_context

CONFIG = llm.LLMSettings(llm.OLLAMA_MODEL, provider="ollama")


def report(index, text, field="keep"):
    return dict(id=f"report:{index}:{field}", kind="report", field=field, date="2026-12-01",
                text=text, evidenceEligible=field == "keep",
                sourceRole="self_report" if field == "keep" else "difficulty")


def candidate(refs, kind="ability"):
    return dict(kind=kind, skillCode="TEST", label="結果を照合する", confidence=80,
                summary="期待値と照合した。", scopeNote="この資料で確認。", growthAction="例を追加する。",
                evidenceRefs=refs)


def entries(inputs):
    return [(s, p) for s in inputs["sources"] for p in s.get("passages", [])]


def limits(monkeypatch, *, direct=5889, map_max=2, merge_max=100):
    def count(instructions, inputs, output_type, config):
        if output_type is chunks.MapObservations:
            return 5888 if len(entries(inputs)) <= map_max else 5889
        if issubclass(output_type, chunks.MergeObservations):
            return 5888 if len(entries(inputs)) <= merge_max else 5889
        if instructions.endswith(chunks.FINAL) or instructions == chunks.AI_FINAL:
            return 5888
        return direct

    monkeypatch.setattr(ollama_context, "input_tokens", count)


def generate(snapshot, checkpoints=None):
    return local_strength.generate("指示", {"sources": snapshot}, {}, CONFIG,
                                   checkpoints=checkpoints)


def select(inputs, output_type):
    passages = entries(inputs)
    eligible = [p["ref"] for s, p in passages
                if s["evidenceEligible"] and not p.get("contextOnly")]
    keep = list(dict.fromkeys(eligible[:1] + eligible[-1:]))
    if output_type is chunks.CompactObservations:
        keep = keep[:1]
    return output_type(evidenceRefs=keep, contextRefs=[])


@pytest.mark.parametrize(("tokens", "stages"), [
    (5888, ["AbilityBatch"]), (5889, ["MapObservations", "AbilityBatch"]),
])
def test_total_request_boundary(monkeypatch, tokens, stages):
    limits(monkeypatch, direct=tokens)
    calls = []

    def infer(instructions, inputs, output_type, config):
        calls.append(output_type.__name__)
        if output_type is chunks.MapObservations:
            return select(inputs, output_type)
        return output_type(candidates=[candidate([1])], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    result = generate([report(1, "検証した。")])
    assert calls == stages
    assert result.trace.promptVersion == (local_strength.PROMPT_VERSION if tokens == 5888
                                          else chunks.PROMPT_VERSION)


def test_all_positions_fan_in_dedup_and_different_records(monkeypatch):
    limits(monkeypatch, map_max=2)
    snapshot = [report(i, f"  資料{i}。\r\n  結果{i}。") for i in range(1, 19)]
    original = {source["id"]: source["text"] for source in snapshot}
    seen = []
    merges = []

    def infer(instructions, inputs, output_type, config):
        if issubclass(output_type, chunks.MapObservations):
            if output_type is chunks.MapObservations:
                for source, piece in entries(inputs):
                    start = piece["start"]
                    assert original[source["id"]][start:start + len(piece["text"])] == piece["text"]
                    seen.append(piece["ref"])
            else:
                merges.append(len(entries(inputs)))
            return select(inputs, output_type)
        assert output_type is local_strength.ReferencedBatch
        refs = [piece["ref"] for source, piece in entries(inputs)]
        return output_type(candidates=[candidate([refs[0], refs[-1], refs[-1]], "work_style")],
                           notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    result = generate(snapshot)
    assert seen == list(range(1, 37))
    assert len(merges) >= 5 and max(merges) <= 8  # 1子あたり2引用、最大4子
    assert [e.model_dump() for e in result.candidates[0].evidence] == [
        {"materialId": "report:1:keep", "quote": "資料1。"},
        {"materialId": "report:18:keep", "quote": "結果18。"},
    ]


def test_separate_chunks_of_one_record_carry_qualifications(monkeypatch):
    limits(monkeypatch, map_max=2)
    snapshot = [report(1, "検証した。照合した。未実施だった。"),
                report(1, "AI代替PoC・感情は未測定", "problem")]
    leaf_ids = []

    def infer(instructions, inputs, output_type, config):
        pieces = entries(inputs)
        assert all(s["workActor"] == "AI代替" for s, p in pieces)
        if output_type is chunks.MapObservations:
            assert any(p.get("contextOnly") and p["ref"] == 4 for s, p in pieces)
            ref = pieces[0][1]["ref"]
            leaf_ids.append(ref)
            return output_type(evidenceRefs=[ref] if ref <= 2 else [],
                               contextRefs=[3] if ref == 3 else [])
        assert output_type is local_strength.AbilityBatch
        assert instructions == chunks.AI_FINAL
        assert {p["ref"] for s, p in pieces if p.get("contextOnly")} == {3, 4}
        return output_type(candidates=[candidate([1, 2])], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    result = generate(snapshot)
    assert leaf_ids == [1, 2, 3]
    assert result.candidates[0].scopeNote == chunks.AI_SCOPE_NOTE


@pytest.mark.parametrize("bad", [2, 3, 9999])
def test_map_rejects_background_other_chunk_or_invented_ref(monkeypatch, bad):
    limits(monkeypatch, map_max=2)
    snapshot = [report(1, "検証した。"), report(1, "次の予定。", "problem"),
                report(2, "再現した。")]
    monkeypatch.setattr(llm, "generate_json", lambda instructions, inputs, output_type, config:
                        output_type(evidenceRefs=[bad], contextRefs=[]))
    with pytest.raises(llm.LLMError, match="invalid_evidence"):
        generate(snapshot)


class MemoryCheckpoints:
    def __init__(self):
        self.store = {}

    def read(self, key):
        return self.store.get(key)

    def write(self, key, value):
        self.store[key] = value


def test_resume_skips_valid_work_and_rejects_invalid_final_before_saving(monkeypatch):
    limits(monkeypatch, map_max=2)
    snapshot = [report(1, "検証した。照合した。"), report(2, "確認した。")]
    checkpoints = MemoryCheckpoints()
    calls = Counter()

    def infer(instructions, inputs, output_type, config):
        if output_type is chunks.MapObservations:
            key = entries(inputs)[0][1]["ref"]
            calls[key] += 1
            if key == 3 and calls[key] == 1:
                raise llm.LLMError("provider_unavailable")
            return select(inputs, output_type)
        calls["final"] += 1
        refs = [1, 2] if calls["final"] == 1 else [1, 3]
        return output_type(candidates=[candidate(refs, "work_style")], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    with pytest.raises(llm.LLMError, match="provider_unavailable"):
        generate(snapshot, checkpoints)
    with pytest.raises(HTTPException, match="two distinct self records"):
        generate(snapshot, checkpoints)
    assert len(checkpoints.store) == 2
    expected = generate(snapshot, checkpoints)
    assert generate(snapshot, checkpoints) == expected
    assert calls == {1: 1, 3: 2, "final": 2}


@pytest.mark.parametrize("code", sorted(chunks.SIZE_ERRORS))
def test_runtime_size_error_bisects_and_minimum_stops(monkeypatch, code):
    limits(monkeypatch, direct=5888, map_max=4)
    seen = []

    def infer(instructions, inputs, output_type, config):
        refs = [p["ref"] for s, p in entries(inputs)]
        if not instructions.endswith(chunks.FINAL):
            seen.append(refs)
            if output_type is local_strength.AbilityBatch or len(refs) > 1:
                raise llm.LLMError(code)
            return select(inputs, output_type)
        return output_type(candidates=[candidate([refs[-1]])], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    result = generate([report(1, "頭。中。端。")])
    assert [1] in seen and [2] in seen and [3] in seen
    assert result.candidates[0].evidence[0].quote == "端。"

    def fail(instructions, inputs, output_type, config):
        raise llm.LLMError(code)

    monkeypatch.setattr(llm, "generate_json", fail)
    with pytest.raises(llm.LLMError, match=code):
        generate([report(1, "最小片。")])


def test_merge_input_and_final_output_have_independent_limits(monkeypatch):
    limits(monkeypatch, map_max=1, merge_max=2)
    calls = []

    def infer(instructions, inputs, output_type, config):
        refs = [p["ref"] for s, p in entries(inputs)]
        calls.append((output_type, refs))
        if issubclass(output_type, chunks.MapObservations):
            assert len(refs) <= 2
            return select(inputs, output_type)
        if len(refs) > 1:
            raise llm.LLMError("incomplete_output")
        return output_type(candidates=[candidate(refs)], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    result = generate([report(i, f"結果{i}。") for i in range(1, 6)])
    assert result.candidates[0].evidence[0].quote == "結果1。"
    assert sum(schema is chunks.CompactObservations for schema, refs in calls) >= 3
    assert [schema for schema, refs in calls if not issubclass(schema, chunks.MapObservations)] == [
        local_strength.ReferencedBatch, local_strength.AbilityBatch]


def test_mixed_authorship_keeps_scope_attached_to_individual_record(monkeypatch):
    limits(monkeypatch, map_max=2)
    sources = [report(1, "SQLを実行した。"), report(1, "AI代替PoC・未測定。", "problem"),
               report(2, "期待値と照合した。")]

    def infer(instructions, inputs, output_type, config):
        if output_type is chunks.MapObservations:
            return select(inputs, output_type)
        assert instructions.endswith(chunks.FINAL)
        assert output_type is local_strength.AbilityBatch
        assert {s["record"] for s in inputs["sources"] if s.get("workActor")} == {"report:1"}
        return output_type(candidates=[candidate([1, 2])], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    assert generate(sources).candidates[0].scopeNote == "この資料で確認。"


@pytest.mark.parametrize("direct", [5888, 5889])
def test_ai_record_cannot_supply_a_missing_human_observation(monkeypatch, direct):
    limits(monkeypatch, direct=direct, map_max=4)
    sources = [report(1, "検証した。"), report(1, "AI代替PoC・未測定。", "problem"),
               report(2, "目視した。"), report(3, "結果を確認した。")]

    def infer(instructions, inputs, output_type, config):
        if output_type is chunks.MapObservations:
            return output_type(evidenceRefs=[1, 2, 3], contextRefs=[])
        assert output_type is local_strength.ReferencedBatch
        return output_type(candidates=[candidate([1, 2], "work_style")], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    with pytest.raises(llm.LLMError, match="invalid_evidence"):
        generate(sources)


def test_multiple_substituted_reports_in_one_short_request_only_allow_abilities(monkeypatch):
    limits(monkeypatch, direct=5888)
    sources = [report(i, "AI代替PoC。確認した。") for i in (1, 2)]

    def infer(instructions, inputs, output_type, config):
        assert output_type is local_strength.AbilityBatch
        return output_type(candidates=[candidate([2, 4])], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    assert generate(sources).candidates[0].scopeNote == chunks.AI_SCOPE_NOTE


@pytest.mark.parametrize("invalid", [False, True])
def test_duplicate_long_candidates_keep_strongest_valid_interpretation(monkeypatch, invalid):
    limits(monkeypatch, map_max=2)
    sources = [report(1, "確認した。照合した。"), report(2, "別件で再現した。")]

    def infer(instructions, inputs, output_type, config):
        if output_type is chunks.MapObservations:
            return select(inputs, output_type)
        weaker = candidate([1, 2] if invalid else [1, 3], "work_style")
        stronger = {**candidate([2, 3], "work_style"), "confidence": 90}
        return output_type(candidates=[weaker, stronger], notes="確認した。")

    monkeypatch.setattr(llm, "generate_json", infer)
    if invalid:
        with pytest.raises(HTTPException, match="two distinct self records"):
            generate(sources)
    else:
        result = generate(sources)
        assert len(result.candidates) == 1 and result.candidates[0].confidence == 90
        assert [e.quote for e in result.candidates[0].evidence] == ["照合した。", "別件で再現した。"]


@pytest.mark.parametrize(("note", "ai"), [
    ("AI代替PoC・感情は未測定。", True),
    ("今回はAIが竹内の実作業を代替したため、未測定。", True),
    ("AIの補完を利用した。差分は本人が検証した。", False),
    ("AI代替PoCではない。AIは実作業を代替していない。", False),
    ("AI代替PoC・一部だけAIが担当した。残りは本人が実装した。", False),
    ("今回はAIがテスト生成を代行した。実装は本人が担当した。", False),
])
def test_actor_is_scoped_to_explicit_whole_record_declarations(note, ai):
    sources = [report(1, "確認した。"), report(1, note, "problem"), report(2, "計算した。")]
    assert chunks.ai_substitute_records({"sources": sources}) == ({"report:1"} if ai else set())
