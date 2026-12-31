"""小型モデルには引用番号を選ばせ、保存用の出典と原文は入力から復元する。"""

from collections.abc import Iterator
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from caliboo_api.schemas.agent_jobs import CandidateDescription, StrengthResult, Text
from caliboo_api.services import llm, local_strength_chunks as chunks
from caliboo_api.services.strength_result import validate_evidence
from caliboo_api.services.text_utils import split_sentences

PROMPT_VERSION = "local-strength-2026-12-01.1"


class ReferencedCandidate(CandidateDescription):
    model_config = ConfigDict(extra="forbid")
    summary: Text
    scopeNote: Text
    evidenceRefs: list[int] = Field(min_length=1, max_length=10)
    growthAction: Text


class AbilityCandidate(ReferencedCandidate):
    kind: Literal["ability"] = "ability"


class ReferencedBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidates: list[ReferencedCandidate] = Field(max_length=3)
    notes: Text


class AbilityBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    candidates: list[AbilityCandidate] = Field(max_length=3)
    notes: Text


def quote_passages(text: str) -> Iterator[str]:
    # !NOTE: 見出しと本文を分け、長い1行のコードも短い連続部分として引用できるようにする。
    for line in text.splitlines():
        for sentence in split_sentences(line):
            for start in range(0, len(sentence), 240):
                quote = sentence[start:start + 240].strip()
                if quote:
                    yield quote


def _index_sources(snapshot: dict) -> tuple[list[dict], dict[int, chunks.Passage]]:
    # 既存の単発プロンプトの引用番号を保ち、背景欄にはその後に番号を割り当てる。
    indexed = [(source, list(quote_passages(source["text"]))) for source in snapshot["sources"]]
    background_ref = 1 + sum(len(quotes) for source, quotes in indexed
                             if source["evidenceEligible"])
    eligible_ref = 1
    registry = {}
    sources = []
    for source, quotes in indexed:
        passages = []
        cursor = 0
        for quote in quotes:
            start = source["text"].index(quote, cursor)
            cursor = start + len(quote)
            if source["evidenceEligible"]:
                ref = eligible_ref
                eligible_ref += 1
                passages.append({"ref": ref, "text": quote})
            else:
                ref = background_ref
                background_ref += 1
            registry[ref] = chunks.Passage(source, start, quote)
        if source["evidenceEligible"]:
            sources.append({**{k: v for k, v in source.items() if k != "text"},
                            "passages": passages})
        else:
            sources.append(source)
    return sources, registry


def _batch_type(records: set[str]) -> type[ReferencedBatch | AbilityBatch]:
    return ReferencedBatch if len(records) >= 2 else AbilityBatch


def generate(instructions: str, snapshot: dict, context: dict, config: llm.LLMSettings, *,
             checkpoints: chunks.Checkpoints | None = None) -> StrengthResult:
    llm.serialize_materials({"materials": snapshot, "context": context})
    sources, registry = _index_sources(snapshot)
    ai_records = chunks.ai_substitute_records(snapshot)
    eligible = {ref for ref, p in registry.items() if p.source["evidenceEligible"]}
    records = chunks.self_records(registry, eligible, ai_records)
    instructions += """
出力候補は、最も根拠の強いものを0〜3件に絞ります。上限を埋める必要はありません。
同じkindとskillCodeの候補は1件にまとめます。labelは何ができるかを表す短い日本語にし、
分類コードをlabelに使わず、資料で観察できる行動を具体的な動詞で表してください。
evidenceRefsには、判断を直接裏付けるpassagesのref番号だけを選びます。原文の転記は不要です。
AI代替の記録ではscopeNoteに「AIが代替した作業の記録に限る」と明記してください。"""
    output_type = _batch_type(records)
    if len(records) < 2:
        instructions += "\n本人の独立した記録は2件未満のため、kindはabilityだけを選べます。"

    def resolve(batch, allowed, version):
        candidates = []
        for candidate in batch.candidates:
            refs = dict.fromkeys(candidate.evidenceRefs)
            if not set(allowed).issuperset(refs):
                raise llm.LLMError("invalid_evidence")
            cites_ai = any(registry[r].record in ai_records for r in refs)
            if candidate.kind == "work_style" and cites_ai:
                if len(chunks.self_records(registry, refs, ai_records)) < 2:
                    raise llm.LLMError("invalid_evidence")
            evidence = [{"materialId": registry[r].source["id"], "quote": registry[r].text}
                        for r in refs]
            item = {**candidate.model_dump(exclude={"evidenceRefs"}), "evidence": evidence}
            if all(registry[r].record in ai_records for r in refs):
                item["scopeNote"] = chunks.AI_SCOPE_NOTE
            candidates.append(item)
        result = StrengthResult(trace={"provider": "ollama", "model": config.model,
                                       "promptVersion": version}, candidates=candidates,
                                notes=batch.notes)
        if version == chunks.PROMPT_VERSION:
            # 区間ごとに別の具体例が同じ分類へ集まる。各解釈と引用を一組として検証する。
            best = {}
            for item in result.candidates:
                validate_evidence(result.model_copy(update={"candidates": [item]}), snapshot)
                key = (item.kind, item.skillCode)
                if key not in best or item.confidence > best[key].confidence:
                    best[key] = item
            result.candidates = list(best.values())
        validate_evidence(result, snapshot)
        return result

    inputs = {"sources": sources, "context": context}
    split_once = False
    if chunks.fits(instructions, inputs, output_type, config):
        try:
            return resolve(llm.generate_json(instructions, inputs, output_type, config),
                           eligible, PROMPT_VERSION)
        except llm.LLMError as error:
            if error.code not in chunks.SIZE_ERRORS:
                raise
            split_once = True
    analysis = chunks.ChunkAnalysis(registry, context, config, checkpoints, ai_records)
    return analysis.run(instructions, _batch_type,
                        lambda batch, refs: resolve(batch, refs, chunks.PROMPT_VERSION), split_once)
