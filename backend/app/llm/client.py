"""Ollama SLM client with defensive helpers.

Small models (TinyLlama / Phi-3 Mini / Gemma 2B) are unreliable at strict
structured output, so every call here is wrapped with:
  - a timeout and exception guard (the assistant degrades gracefully if
    Ollama is down),
  - a tolerant JSON extractor for prompts that request JSON.

Higher layers always have a deterministic fallback; the LLM enriches
behaviour, it never gates it.
"""
import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from app.config import settings

logger = logging.getLogger(__name__)

_llm: ChatOllama | None = None


def get_llm() -> ChatOllama:
    global _llm
    if _llm is None:
        _llm = ChatOllama(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            temperature=settings.llm_temperature,
            timeout=settings.llm_timeout_seconds,
        )
    return _llm


def generate(system: str, user: str, fallback: str = "") -> str:
    """Single-turn generation. Returns `fallback` on any failure."""
    try:
        response = get_llm().invoke(
            [SystemMessage(content=system), HumanMessage(content=user)]
        )
        text = (response.content or "").strip()
        return text or fallback
    except Exception as exc:  # Ollama not running, model missing, timeout...
        logger.warning("LLM call failed (%s); using fallback", exc)
        return fallback


def extract_json(text: str) -> dict | None:
    """Pull the first JSON object out of SLM output, tolerating chatter
    and markdown fences around it."""
    if not text:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        brace = re.search(r"\{.*\}", text, re.DOTALL)
        candidate = brace.group(0) if brace else None
    if candidate is None:
        return None
    try:
        parsed = json.loads(candidate)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def generate_json(system: str, user: str) -> dict | None:
    """Generation that expects a JSON object back. Returns None on failure
    so callers fall back to deterministic logic."""
    return extract_json(generate(system, user))
