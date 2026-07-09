"""Memory Agent: retrieves relevant long-term memories before each
response and learns new facts after it.

Learning paths:
  1. Explicit preference statements ("I like jazz") -> stored immediately.
  2. Behavioural learning: repeated tool usage (favorite temperature,
     genres, destinations) -> stored as habits/preferences.
  3. Every N turns the conversation is summarized by the SLM and the
     summary becomes a long-term memory, keeping prompts short.
"""
import re

from app.config import settings
from app.db import database
from app.llm.client import generate
from app.memory import long_term
from app.memory.short_term import format_history

AGENT_NAME = "MemoryAgent"

_PREFERENCE_RE = re.compile(
    r"\b(i (?:like|love|prefer|hate|always|usually)[^.!?]*|my favou?rite[^.!?]*|remember that[^.!?]*)",
    re.IGNORECASE,
)

_SUMMARY_SYSTEM = (
    "Summarize this car-assistant conversation in 2 short sentences focused on "
    "what the driver wanted and any preferences shown. Reply with the summary only."
)


def recall(user_id: str, query: str) -> list[dict]:
    return long_term.search_memories(user_id, query)


_TEMP_PREF_RE = re.compile(r"\b(\d{2})\s*(?:degrees?|°|c\b)", re.IGNORECASE)


def learn_from_message(user_id: str, user_input: str) -> list[str]:
    """Store explicit preference statements verbatim (they're already
    natural-language facts, ideal for semantic recall). Structured slots
    the planner consumes (favorite temperature) are extracted as well."""
    stored = []
    for match in _PREFERENCE_RE.finditer(user_input):
        fact = match.group(0).strip()
        long_term.add_memory(user_id, f"Driver said: {fact}", kind="preference")
        stored.append(fact)

        # "I prefer the cabin at 21 degrees" must also reach the structured
        # preferences table, which the ReasoningAgent reads when planning.
        temp_match = _TEMP_PREF_RE.search(fact)
        if temp_match and re.search(r"temperature|cabin|degrees?|warm|cool", fact, re.IGNORECASE):
            temp = int(temp_match.group(1))
            if 16 <= temp <= 30:
                database.upsert_preference(user_id, "favorite_temperature", str(temp))
                stored.append(f"favorite_temperature={temp}")
    return stored


def learn_from_tool_use(user_id: str, tool_name: str, args: dict) -> list[str]:
    """Behavioural personalization: infer preferences from what the driver
    actually does, not just what they say."""
    stored = []
    if tool_name == "climate_control" and args.get("action") == "set_temperature":
        temp = args.get("temperature")
        long_term.add_memory(user_id, f"Driver's preferred cabin temperature is {temp}C.",
                             kind="preference")
        database.upsert_preference(user_id, "favorite_temperature", str(temp))
        stored.append(f"favorite_temperature={temp}")
    elif tool_name == "music_control" and args.get("genre"):
        genre = args["genre"]
        long_term.add_memory(user_id, f"Driver often listens to {genre} music.", kind="habit")
        database.upsert_preference(user_id, "favorite_genre", genre)
        stored.append(f"favorite_genre={genre}")
    elif tool_name == "navigation" and args.get("destination"):
        dest = args["destination"]
        long_term.add_memory(user_id, f"Driver navigates to {dest}.", kind="place")
        stored.append(f"destination={dest}")
    return stored


def maybe_summarize(user_id: str, session_id: str) -> str | None:
    turns = database.count_session_turns(session_id)
    if turns == 0 or turns % settings.summarize_every_n_turns != 0:
        return None
    history = database.get_recent_messages(session_id, settings.summarize_every_n_turns)
    summary = generate(_SUMMARY_SYSTEM, format_history(history), fallback="")
    if summary:
        long_term.add_memory(user_id, f"Conversation summary: {summary}", kind="summary")
    return summary or None
