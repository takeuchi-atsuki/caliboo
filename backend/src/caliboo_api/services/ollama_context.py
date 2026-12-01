"""Ollamaへ送る指示・スキーマ・資料・チャット書式を含む入力枠を計数する。"""

import gzip
import json
import re
from functools import lru_cache
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from pydantic import BaseModel
from tokenizers import Tokenizer

from caliboo_api.services import llm

INPUT_BUDGET = llm.OLLAMA_CONTEXT - llm.OLLAMA_OUTPUT - 256


@lru_cache(maxsize=1)
def _qwen_tokenizer() -> Tokenizer:
    path = Path(__file__).resolve().parents[1] / "tokenizer_assets" / "qwen35.json.gz"
    with gzip.open(path, "rb") as packed:
        tokenizer = Tokenizer.from_buffer(packed.read())
    # Ollama/GGUF側はNFCに変換しない。分解された濁点も送信時の文字列のまま数える。
    tokenizer.normalizer = None
    return tokenizer


def input_tokens(instructions: str, materials: dict, output_type: type[BaseModel],
                 config: llm.LLMSettings) -> int:
    try:
        content = llm.serialize_materials(materials)
    except llm.LLMError as exc:
        if exc.code == "input_too_large":
            return INPUT_BUDGET + 1
        raise
    schema = llm.strict_schema(output_type.model_json_schema())
    messages = llm.ollama_messages(instructions, content, schema)
    # OllamaのQwen3.5レンダラーがthink=false・ツールなしで生成するテンプレート。
    rendered = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)
    rendered += "<|im_start|>assistant\n<think>\n\n</think>\n\n"
    if config.model.removesuffix(":local") != llm.OLLAMA_MODEL:
        # 未校正のモデルではUTF-8バイト数で余裕を取る。
        return len(rendered.encode("utf-8"))
    return len(_qwen_tokenizer().encode(rendered, add_special_tokens=False).ids)


def model_digest(config: llm.LLMSettings) -> str:
    """再取得したジョブが同じモデル実体の中間結果だけを読めるようにする。"""
    connection = HTTPConnection("127.0.0.1", 11434, timeout=config.timeout)
    try:
        connection.request("GET", "/api/tags")
        response = connection.getresponse()
        raw = response.read(1_000_001)
        if response.status != 200:
            raise llm.LLMError("provider_unavailable")
    except (HTTPException, OSError):
        raise llm.LLMError("provider_unavailable") from None
    finally:
        connection.close()
    if len(raw) > 1_000_000:
        raise llm.LLMError("invalid_output")
    name = config.model.removesuffix(":local").removeprefix("registry.ollama.ai/")
    name = name.removeprefix("library/")
    if ":" not in name.rsplit("/", 1)[-1]:
        name += ":latest"
    try:
        models = json.loads(raw)["models"]
        if not isinstance(models, list):
            raise ValueError
        for model in models:
            if model["name"] == name:
                digest = model["digest"].removeprefix("sha256:")
                if not re.fullmatch(r"[0-9a-f]{64}", digest):
                    raise ValueError
                return digest
    except (ValueError, KeyError, TypeError, AttributeError):
        raise llm.LLMError("invalid_output") from None
    raise llm.LLMError("invalid_configuration")
