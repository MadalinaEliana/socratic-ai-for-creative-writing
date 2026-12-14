"""Central configuration. Same model for system and baseline (fair comparison)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Config:
    provider: str = field(default_factory=lambda: os.getenv("TUTOR_PROVIDER", "ollama"))
    model: str = field(default_factory=lambda: os.getenv("TUTOR_MODEL", "qwen3.5:9b"))
    ollama_base_url: str = field(
        default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    )
    language: str = "English"

    # LLM call budget per turn (up to 6 for the full system).
    max_calls_per_turn: int = 6
    n_candidates: int = 3
    max_tokens: int = 700

    # Limits for deterministic checker rules.
    max_reply_words: int = 60
    max_reply_chars: int = 400
    max_sentences: int = 3

    log_dir: str = field(default_factory=lambda: os.getenv("TUTOR_LOG_DIR", "logs"))
    log_raw: bool = False  # True => also save raw prompts/responses