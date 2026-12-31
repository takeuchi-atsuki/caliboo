"""設定時だけ外部推論を行う境界。本文・認証情報を例外へ含めない。"""

import json
import math
import os
from dataclasses import dataclass, field
from http.client import HTTPConnection, HTTPException
from urllib.error import URLError
from typing import TypeVar
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import BaseModel, ValidationError


Output = TypeVar("Output", bound=BaseModel)


class _NoRedirect(HTTPRedirectHandler):
    # !NOTE: 認証情報と資料は固定のHTTPSエンドポイント以外へ転送しない。
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


urlopen = build_opener(_NoRedirect).open


class LLMError(Exception):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


@dataclass(frozen=True)
class LLMSettings:
    model: str
    api_key: str = field(default="", repr=False)
    timeout: float = 30
    provider: str = "openai"


OLLAMA_MODEL = "qwen3.5:4b-q4_K_M"
OLLAMA_CONTEXT = 8192
OLLAMA_OUTPUT = 2048


def provider_name() -> str:
    provider = os.environ.get("CALIBOO_AI_PROVIDER", "manual")
    if provider not in {"manual", "openai", "ollama"}:
        raise LLMError("invalid_configuration")
    return provider


def settings() -> LLMSettings:
    provider = provider_name()
    local = provider == "ollama"
    model = os.environ.get("CALIBOO_AI_MODEL", OLLAMA_MODEL if local else "").strip()
    key = "" if local else os.environ.get("OPENAI_API_KEY", "").strip()
    try:
        timeout = float(os.environ.get("CALIBOO_AI_TIMEOUT_SECONDS", "300" if local else "30"))
    except ValueError:
        raise LLMError("invalid_configuration") from None
    if provider == "manual" or not model or (not local and not key):
        raise LLMError("invalid_configuration")
    if local and model.lower().endswith(("-cloud", ":cloud")):
        raise LLMError("invalid_configuration")
    if not math.isfinite(timeout) or not 1 <= timeout <= (1800 if local else 120):
        raise LLMError("invalid_configuration")
    return LLMSettings(model=model, api_key=key, timeout=timeout, provider=provider)


def strict_schema(schema: dict) -> dict:
    result = {}
    for key, value in schema.items():
        if key == "default":
            continue
        if isinstance(value, dict):
            value = strict_schema(value)
        elif isinstance(value, list):
            value = [strict_schema(item) if isinstance(item, dict) else item for item in value]
        result[key] = value
    if result.get("type") == "object":
        result["additionalProperties"] = False
        result["required"] = list(result.get("properties", {}))
    return result


def ollama_messages(instructions: str, content: str, schema: dict) -> list[dict]:
    system = instructions + "\n出力JSONの形式は次の通りです。\n" + json.dumps(
        schema, ensure_ascii=False, separators=(",", ":"))
    return [{"role": "system", "content": system}, {"role": "user", "content": content}]


def _ollama_json(instructions: str, content: str, output_type: type[Output],
                 config: LLMSettings) -> Output:
    schema = strict_schema(output_type.model_json_schema())
    # !NOTE: ローカルに保存された別名がクラウドを指しても、Ollama自身に転送を拒否させる。
    local_model = config.model.removesuffix(":local") + ":local"
    body = json.dumps({
        "model": local_model, "format": schema, "stream": False, "think": False,
        "truncate": False, "shift": False,
        "messages": ollama_messages(instructions, content, schema),
        "options": {"num_ctx": OLLAMA_CONTEXT, "num_predict": OLLAMA_OUTPUT, "temperature": 0},
    }, ensure_ascii=False).encode("utf-8")
    # !NOTE: ループバックへ直接接続し、OSのHTTPプロキシやリダイレクトに原文を渡さない。
    connection = HTTPConnection("127.0.0.1", 11434, timeout=config.timeout)
    try:
        connection.request("POST", "/api/chat", body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        raw = response.read(1_000_001)
        if response.status == 404:
            raise LLMError("invalid_configuration")
        if response.status == 400:
            detail = raw.lower()
            if b"too long" in detail or b"longer than the context length" in detail:
                raise LLMError("input_too_large")
        if response.status != 200:
            raise LLMError("provider_unavailable" if response.status >= 500 else "invalid_output")
    except (HTTPException, OSError):
        raise LLMError("provider_unavailable") from None
    finally:
        connection.close()
    if len(raw) > 1_000_000:
        raise LLMError("invalid_output")
    try:
        packet = json.loads(raw)
        if packet["done"] is not True or packet["done_reason"] != "stop":
            raise LLMError("incomplete_output")
        if packet["message"]["role"] != "assistant":
            raise LLMError("invalid_output")
        return output_type.model_validate_json(packet["message"]["content"], strict=True)
    except (ValueError, KeyError, TypeError):
        raise LLMError("invalid_output") from None


def serialize_materials(materials: dict) -> str:
    content = json.dumps(materials, ensure_ascii=False, allow_nan=False)
    if len(content.encode("utf-8")) > 200_000:
        raise LLMError("input_too_large")
    return content


def generate_json(instructions: str, materials: dict, output_type: type[Output],
                  config: LLMSettings) -> Output:
    content = serialize_materials(materials)
    if config.provider == "ollama":
        return _ollama_json(instructions, content, output_type, config)
    if config.provider != "openai":
        raise LLMError("invalid_configuration")
    request = Request("https://api.openai.com/v1/responses", method="POST", headers={
        "Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json",
    }, data=json.dumps({
        "model": config.model, "store": False, "max_output_tokens": 8192,
        "instructions": instructions,
        "input": [{"role": "user", "content": content}],
        "text": {"format": {
            "type": "json_schema", "name": output_type.__name__, "strict": True,
            "schema": strict_schema(output_type.model_json_schema()),
        }},
    }, ensure_ascii=False).encode("utf-8"))
    try:
        with urlopen(request, timeout=config.timeout) as response:
            raw = response.read(1_000_001)
    except (URLError, OSError):
        raise LLMError("provider_unavailable") from None
    if len(raw) > 1_000_000:
        raise LLMError("invalid_output")
    try:
        packet = json.loads(raw)
        if packet["status"] != "completed":
            raise LLMError("incomplete_output")
        contents = [part for item in packet["output"] if item["type"] == "message"
                    for part in item["content"]]
        if not contents or any(part["type"] != "output_text" for part in contents):
            raise LLMError("invalid_output")
        text = "".join(part["text"] for part in contents)
        return output_type.model_validate_json(text, strict=True)
    except (ValueError, KeyError, TypeError, ValidationError):
        raise LLMError("invalid_output") from None
