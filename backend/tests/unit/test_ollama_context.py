import json
from unittest.mock import Mock

import pytest
from pydantic import BaseModel

from caliboo_api.services import llm, ollama_context


class Calibration(BaseModel):
    text: str


CONFIG = llm.LLMSettings(llm.OLLAMA_MODEL, provider="ollama")


@pytest.mark.parametrize("value,measured", [
    ("照合後に件数を報告した。", 76),
    ("SELECT a.id FROM logs AS a WHERE a.id > 42;", 83),
    ("def checked(x):\n    return x is not None", 79),
    ("進捗🧑‍💻 × SQL: SELECT 1;", 84),
    ("か\u3099を分けて記録", 75),
])
def test_full_prompt_matches_ollama_qwen35(value, measured):
    # 0.40.19 の /api/chat の prompt_eval_count（同じスキーマ・指示・think=false）。
    assert ollama_context.input_tokens("分析する。", {"source": value}, Calibration, CONFIG) == measured


def test_uncalibrated_model_and_serialization_limit():
    other = llm.LLMSettings("other", provider="ollama")
    data = {"source": "照合しました。"}
    assert (ollama_context.input_tokens("", data, Calibration, other)
            > ollama_context.input_tokens("", data, Calibration, CONFIG))
    assert (ollama_context.input_tokens("", {"text": "長" * 70_000}, Calibration, CONFIG)
            > ollama_context.INPUT_BUDGET)


def test_digest_of_the_actual_local_tag(monkeypatch):
    digest = "a" * 64
    response = Mock(status=200)
    response.read.return_value = json.dumps({"models": [
        {"name": "other:latest", "digest": "b" * 64},
        {"name": "analysis:latest", "digest": digest},
    ]}).encode()
    connection = Mock()
    connection.getresponse.return_value = response
    factory = Mock(return_value=connection)
    monkeypatch.setattr(ollama_context, "HTTPConnection", factory)
    config = llm.LLMSettings("analysis:local", timeout=3, provider="ollama")
    assert ollama_context.model_digest(config) == digest
    factory.assert_called_once_with("127.0.0.1", 11434, timeout=3)
    connection.request.assert_called_once_with("GET", "/api/tags")
    connection.close.assert_called_once()


@pytest.mark.parametrize("status,raw,code", [
    (503, b"unavailable", "provider_unavailable"),
    (200, b'{"models":[]}', "invalid_configuration"),
    (200, b'{"models":null}', "invalid_output"),
    (200, b'{"models":[{"name":"qwen3.5:4b-q4_K_M","digest":"bad"}]}', "invalid_output"),
    pytest.param(200, b"x" * 1_000_001, "invalid_output", id="oversize"),
])
def test_invalid_tag_response_is_not_cached(monkeypatch, status, raw, code):
    connection = Mock()
    response = connection.getresponse.return_value
    response.status = status
    response.read.return_value = raw
    monkeypatch.setattr(ollama_context, "HTTPConnection", lambda *args, **kwargs: connection)
    with pytest.raises(llm.LLMError, match=code):
        ollama_context.model_digest(CONFIG)
