"""LLM access + code-enforced call budget.

`TurnLLM` wraps the client for a SINGLE turn: counts calls, refuses calls beyond
max_calls, and records metadata (latency, tokens) for logging.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from .config import Config


class LLMError(Exception):
    pass


class BudgetExceeded(LLMError):
    pass


class LLMFormatError(LLMError):
    pass


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


class LLMClient(Protocol):
    def complete(self, *, role: str, system: str, messages: list[dict], max_tokens: int) -> LLMResult: ...


class OllamaClient:
    """Local Ollama client (e.g., qwen3.5:9b)."""

    JSON_ROLES = {"analyze", "generate", "select", "check"}

    def __init__(
        self,
        model: str = "qwen3.5:9b",
        base_url: str | None = None,
        timeout: float = 120.0,
        think: bool = False,
    ):
        self.model = model
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self.timeout = timeout
        self.think = think

    def complete(self, *, role: str, system: str, messages: list[dict], max_tokens: int) -> LLMResult:
        t0 = time.perf_counter()

        full_messages: list[dict] = []
        if system:
            full_messages.append({"role": "system", "content": system})
        full_messages.extend(messages)
        temp = 0.0 if role in {"analyze", "select", "check"} else 0.6
        payload: dict = {
            "model": self.model,
            "messages": full_messages,
            "stream": False,
            "think": self.think,
            "keep_alive": "30m",  # keep the model in memory between turns (Ollama's default unloads it after 5 min)
            "options": {"num_predict": max_tokens, "temperature": temp},
        }
        if role in self.JSON_ROLES:
            payload["format"] = "json"

        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        return LLMResult(
            text=data.get("message", {}).get("content", ""),
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
            latency_ms=(time.perf_counter() - t0) * 1000,
        )


class AnthropicClient:
    """Anthropic API client. Reads ANTHROPIC_API_KEY from the environment."""

    def __init__(self, model: str, api_key: str | None = None):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("Install the package: pip install anthropic") from e
        self.model = model
        self._client = anthropic.Anthropic(api_key=api_key or os.getenv("ANTHROPIC_API_KEY"))

    def complete(self, *, role: str, system: str, messages: list[dict], max_tokens: int) -> LLMResult:
        t0 = time.perf_counter()
        resp = self._client.messages.create(
            model=self.model, max_tokens=max_tokens, system=system, messages=messages
        )
        text = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
        return LLMResult(
            text=text,
            input_tokens=getattr(resp.usage, "input_tokens", 0),
            output_tokens=getattr(resp.usage, "output_tokens", 0),
            latency_ms=(time.perf_counter() - t0) * 1000,
        )


def create_client(cfg: Config) -> LLMClient:
    """Instantiate the configured LLM provider ('ollama' or 'anthropic')."""
    provider = cfg.provider.lower()
    if provider == "ollama":
        return OllamaClient(model=cfg.model, base_url=cfg.ollama_base_url)
    if provider == "anthropic":
        return AnthropicClient(model=cfg.model)
    raise ValueError(f"Unsupported provider: {cfg.provider}")


def extract_json(text: str) -> dict:
    """Extract the first JSON object from a response (tolerates ```json ... ```)."""
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        raise LLMFormatError("No JSON object found in response")
    try:
        obj = json.loads(t[start : end + 1])
    except json.JSONDecodeError as e:
        raise LLMFormatError(f"Invalid JSON: {e}") from e
    if not isinstance(obj, dict):
        raise LLMFormatError("JSON is not an object")
    return obj


class TurnLLM:
    def __init__(self, client: LLMClient, max_calls: int, log_raw: bool = False):
        self._client = client
        self.max_calls = max_calls
        self.log_raw = log_raw
        self.calls: list[dict] = []

    @property
    def remaining(self) -> int:
        return self.max_calls - len(self.calls)

    def complete(self, role: str, system: str, messages: list[dict], max_tokens: int = 700) -> LLMResult:
        if self.remaining <= 0:
            raise BudgetExceeded(f"Budget exceeded: max {self.max_calls} calls/turn")
        record: dict = {"role": role}
        self.calls.append(record)  # a failed call still counts against the budget
        try:
            res = self._client.complete(role=role, system=system, messages=messages, max_tokens=max_tokens)
        except Exception as e:
            record["error"] = repr(e)
            raise LLMError(f"LLM call failed ({role}): {e}") from e
        record.update(
            latency_ms=round(res.latency_ms, 1),
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
        )
        if self.log_raw:
            record.update(system=system, messages=messages, response=res.text)
        return res

    def complete_json(self, role: str, system: str, user_text: str, max_tokens: int = 700) -> dict:
        res = self.complete(role, system, [{"role": "user", "content": user_text}], max_tokens)
        return extract_json(res.text)