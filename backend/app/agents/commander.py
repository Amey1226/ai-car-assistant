"""Commander Agent: understands the request and routes it.

Responsibilities:
  - intent detection (rules-first, SLM fallback)
  - sentiment detection
  - confirmation handling (resume or cancel a plan the Safety Agent held)
  - routing: which specialist agent owns this turn
"""
import re

from app.agents import session_store
from app.services.intent import _TOOL_INTENTS, detect_intents
from app.services.sentiment import detect_sentiment

AGENT_NAME = "CommanderAgent"

_ROUTES = {
    "climate_control": "VehicleControlAgent",
    "window_control": "VehicleControlAgent",
    "sunroof_control": "VehicleControlAgent",
    "music_control": "VehicleControlAgent",
    "navigation": "VehicleControlAgent",
    "vehicle_status": "VehicleControlAgent",
    "emergency": "VehicleControlAgent",
    "knowledge_query": "RetrievalAgent",
    "preference_statement": "MemoryAgent",
    "general_chat": "ReasoningAgent",
    "confirmation": "SafetyAgent",
    "contextual_action": "VehicleControlAgent",
}

_YES_RE = re.compile(r"^\s*(yes|yeah|yep|sure|go ahead|do it|confirm|ok(ay)?)\b", re.IGNORECASE)


def analyze(user_input: str, session_id: str) -> dict:
    intent_pairs = detect_intents(user_input)
    intents = [i for i, _ in intent_pairs]
    intent = intents[0]          # primary intent drives routing
    method = intent_pairs[0][1]
    sentiment = detect_sentiment(user_input)

    # A bare yes/no only means something if a plan is actually waiting.
    pending = session_store.peek_pending(session_id)
    if intent == "confirmation" and pending is None:
        intent = "general_chat"
        intents = ["general_chat"]

    confirmation = None
    if intent == "confirmation":
        confirmation = "approved" if _YES_RE.match(user_input) else "rejected"

    return {
        "intent": intent,
        "intents": intents,
        "intent_method": method,
        "sentiment": sentiment,
        "selected_agent": _ROUTES.get(intent, "ReasoningAgent"),
        "confirmation": confirmation,
        "needs_retrieval": "knowledge_query" in intents,
        "needs_tool": any(i in _TOOL_INTENTS for i in intents),
    }
