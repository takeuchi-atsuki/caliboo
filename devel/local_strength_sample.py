"""一時DBでPoC日報を提出し、ローカル推論と講師確認待ちの引用を検証する。"""

import argparse
import json
import os
import re
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from caliboo_api.db import session_scope
from caliboo_api.main import app
from caliboo_api.services import llm, ollama_context


POC = Path(__file__).parent / "poc_takeuchi"


def sample_reports(long_input: bool) -> list[dict]:
    original = json.loads((POC / "trace/report_payload.json").read_text(encoding="utf-8"))
    if not long_input:
        return [original]

    # 同日の別々の3課題を独立した日報として提出し、それぞれ実際に残った成果物を添える。
    diary = json.loads((POC / "trace/diary_input.json").read_text(encoding="utf-8"))
    artifacts = (
        ("model/generate.py",),
        ("sql/exercises.sql", "sql/exercise-results.md"),
        ("users/test_list_users.py",),
    )
    reports = []
    for item, files in zip(diary["trajectory"], artifacts, strict=True):
        sections = [item["task"]["title"], item["workerOutput"]]
        sections.extend(f"{name}\n{(POC / name).read_text(encoding='utf-8')}" for name in files)
        reports.append({**original, "keep": "\n\n".join(sections), "problem": "", "try": ""})
    return reports


def login(client: TestClient, login_id: str) -> dict:
    response = client.post("/api/auth/login", json={
        "loginId": login_id, "password": f"caliboo-{login_id}",
    })
    return response.raise_for_status().json()


@contextmanager
def sample_client(provider: str):
    os.environ["CALIBOO_AI_PROVIDER"] = provider
    try:
        with TestClient(app, base_url="https://testserver") as client:
            yield client
    finally:
        # Windowsでも一時DBを削除できるよう、ワーカー停止後に接続プールを閉じる。
        with session_scope() as session:
            session.get_bind().dispose()


def submit_reports(client: TestClient, reports: list[dict]) -> dict[str, str]:
    login(client, "sora")
    originals = {}
    for report in reports:
        saved = client.post("/api/report", json=report).raise_for_status().json()
        originals[f"report:{int(saved['id'].rsplit('_', 1)[1])}:keep"] = report["keep"]
    return originals


@contextmanager
def observe_chat():
    """Ollamaの実HTTP応答から処理段階とトークン数だけを記録する。"""
    calls = []

    class MeasuredConnection(llm.HTTPConnection):
        def request(self, method, url, body=None, *args, **kwargs):
            self.schema = json.loads(body)["format"]["title"] if url == "/api/chat" else None
            return super().request(method, url, body, *args, **kwargs)

        def getresponse(self):
            response = super().getresponse()
            if self.schema and response.status == 200:
                read = response.read

                def measured_read(*args, **kwargs):
                    raw = read(*args, **kwargs)
                    packet = json.loads(raw)
                    calls.append({"schema": self.schema, "inputTokens": packet["prompt_eval_count"],
                                  "outputTokens": packet["eval_count"]})
                    return raw

                response.read = measured_read
            return response

    with patch.object(llm, "HTTPConnection", MeasuredConnection):
        yield calls


def check_candidate(candidate: dict, originals: dict[str, str]) -> set[str]:
    if candidate["status"] != "pending" or not candidate["evidence"]:
        raise RuntimeError("引用付きの講師確認待ち候補を確認できませんでした")
    if not re.search(r"[ぁ-んァ-ヶ一-龯]", candidate["label"]) or not candidate["summary"].strip():
        raise RuntimeError("強みを日本語で示す見出しと判断理由が必要です")
    if not re.search(r"AI|人工知能|代替|代行|代理", candidate["scopeNote"], re.IGNORECASE):
        raise RuntimeError("この日報はAIによる代替作業です。各候補の評価範囲を確認してください")
    cited = set()
    for entry in candidate["evidence"]:
        source = entry["source"]
        original = originals.get(entry["materialId"])
        if (original is None or source["id"] != entry["materialId"] or source["field"] != "keep"
                or source["text"] != original or not entry["quote"].strip()
                or entry["quote"] not in original):
            raise RuntimeError("保存された引用が、出典IDの指す日報のKeepと一致しません")
        cited.add(entry["materialId"])
    if candidate["kind"] == "work_style" and len(cited) < 2:
        raise RuntimeError("仕事の傾向を支える独立した日報が2件未満です")
    return cited


def analyze(client: TestClient, originals: dict[str, str], start: float) -> dict:
    config = llm.settings()
    member = login(client, "sora")
    while True:
        state = client.get("/api/development/strengths").raise_for_status().json()
        if (len(state["jobs"]) != len(originals)
                or any(job["status"] != "superseded" for job in state["jobs"][1:])):
            raise RuntimeError("最新のサンプル日報群に対応する解析ジョブを特定できませんでした")
        job = state["jobs"][0]
        if job["status"] == "completed":
            break
        if job["status"] != "pending" or job.get("lastError"):
            raise RuntimeError(f"強み解析の状態 {job['status']} / {job.get('lastError')}")
        if time.monotonic() - start > config.timeout * (1 if len(originals) == 1 else 10) + 15:
            raise RuntimeError("強み解析ワーカーの完了待ちがタイムアウトしました")
        time.sleep(0.5)

    if state["candidates"] or not state["reviewPending"]:
        raise RuntimeError("このサンプルで講師確認待ちの候補を確認できませんでした")
    login(client, "sensei")
    detail = client.get(f"/api/development/jobs/{job['id']}").raise_for_status().json()
    trace = detail["result"]["trace"]
    if trace["provider"] != "ollama" or trace["model"] != config.model:
        raise RuntimeError("保存された推論元・モデルがローカル設定と一致しません")
    sources = detail["materials"]["sources"]
    if {s["id"]: s["text"] for s in sources if s["evidenceEligible"]} != originals:
        raise RuntimeError("完了したジョブの解析材料と実際に提出した日報が一致しません")
    review = client.get("/api/development/strengths", params={
        "userId": member["id"],
    }).raise_for_status().json()
    candidates = [row for row in review["candidates"] if row["jobId"] == job["id"]]
    if not candidates or len(candidates) != len(detail["result"]["candidates"]):
        raise RuntimeError("講師が確認できる候補件数とジョブの解析結果が一致しません")
    cited = set()
    for candidate in candidates:
        cited.update(check_candidate(candidate, originals))
    return {
        "sampleDate": sources[0]["date"], "reportCount": len(originals),
        "elapsedSeconds": round(time.monotonic() - start, 1), "citedReportCount": len(cited),
        "status": job["status"], "attempts": job["attempts"], "trace": trace,
        "candidateCount": len(candidates), "reviewPending": state["reviewPending"],
        "candidates": detail["result"]["candidates"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--long", action="store_true", help="3課題の日報と成果物で分割・統合を検証")
    args = parser.parse_args()
    reports = sample_reports(args.long)
    with TemporaryDirectory(prefix="caliboo-local-strength-") as workspace:
        os.environ["CALIBOO_SQLITE_PATH"] = str(Path(workspace) / "sample.db")
        os.environ["CALIBOO_DEMO_SEED"] = "true"
        if args.long:
            os.environ["CALIBOO_AI_MODEL"] = llm.OLLAMA_MODEL
            # 材料がすべて揃った最新ジョブだけを計測するため、提出中はワーカーを停止する。
            with sample_client("manual") as client:
                originals = submit_reports(client, reports)
            start = time.monotonic()
        with observe_chat() as calls, sample_client("ollama") as client:
            if not args.long:
                start = time.monotonic()
                originals = submit_reports(client, reports)
            result = analyze(client, originals, start)
            if args.long:
                result["modelDigest"] = ollama_context.model_digest(llm.settings())
    stages = Counter(call["schema"] for call in calls)
    map_calls = stages["MapObservations"]
    merges = stages["MergeObservations"] + stages["CompactObservations"]
    final_calls = stages["AbilityBatch"] + stages["ReferencedBatch"]
    if final_calls != 1 or (args.long and (map_calls < 2 or merges < 1)):
        raise RuntimeError(f"期待した推論段階を実測できませんでした: {dict(stages)}")
    if args.long and any(call["inputTokens"] > ollama_context.INPUT_BUDGET for call in calls):
        raise RuntimeError("Ollamaの実入力が分割予算を超えています")
    result["inferenceCalls"] = {"map": map_calls, "intermediateMerge": merges, "final": final_calls}
    result["tokenUsage"] = calls
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
