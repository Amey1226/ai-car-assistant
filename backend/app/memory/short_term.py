"""Short-term memory = recent conversation window from SQLite.

Kept deliberately simple: the last N turns verbatim. Older context is
captured by periodic LLM summarization into long-term memory (see
memory_agent), which keeps the SLM prompt small.
"""
from app.config import settings
from app.db import database


def get_history(session_id: str) -> list[dict]:
    return database.get_recent_messages(session_id, settings.short_term_window)


def format_history(history: list[dict]) -> str:
    if not history:
        return "(no previous conversation)"
    return "\n".join(f"{m['role']}: {m['content']}" for m in history)
