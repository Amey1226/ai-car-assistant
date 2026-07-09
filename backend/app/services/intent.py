"""Intent detection: deterministic rules first, SLM fallback second.

With a 1.1B model, keyword routing is far more reliable than asking the
model to classify. The LLM is only consulted when no rule fires, and its
answer is validated against the closed label set.
"""
import re

from app.llm.client import generate

INTENTS = [
    "climate_control",
    "window_control",
    "sunroof_control",
    "door_control",
    "music_control",
    "navigation",
    "vehicle_status",
    "emergency",
    "knowledge_query",
    "preference_statement",
    "confirmation",
    "contextual_action",
    "general_chat",
]

# Ordered: first match wins. Emergency first; questions and preference
# statements are checked BEFORE control rules so "how do I reset a window?"
# becomes a knowledge query, not a window command.
_RULES: list[tuple[str, str]] = [
    ("emergency", r"\b(emergency|accident|crash|help me|sos|injured|call (an )?ambulance)\b"),
    ("confirmation", r"^\s*(yes|yeah|yep|sure|go ahead|do it|confirm|ok(ay)?|no|nope|cancel|don'?t)\b"),
    ("preference_statement", r"\b(i (like|love|prefer|hate|always|usually)|my favou?rite|remember that)\b"),
    # "what is MY battery level" is a live reading, not a manual question —
    # must outrank knowledge_query so the answer comes from the status tool
    # (ground truth) instead of RAG (where the SLM may invent numbers).
    ("vehicle_status", r"\b(my|current|the car'?s) (fuel|battery|tire|tyre|pressure|charge|range|engine)\b"),
    ("knowledge_query", r"\b(how (do|can|does|often|long)|what (is|does|are)|why (is|does)|when should|"
                        r"warning light|manual|maintenance|service interval|mean[s]?\b|explain)\b"),
    ("climate_control", r"\b(ac|a/c|air ?con\w*|climate|heater|heating|fan speed|too (hot|cold|warm)|"
                        r"(it'?s|its|it is) \w*\s*(hot|cold|warm|freezing|boiling)|"
                        r"(hot|cold|freezing|stuffy) in here|temperature to|set .*degrees?)\b"),
    ("window_control", r"\bwindows?\b"),
    ("sunroof_control", r"\b(sunroof|moon ?roof)\b"),
    ("door_control", r"\b(lock|unlock)\b.{0,20}\bdoors?\b|\bdoors?\b.{0,20}\b(lock|unlock)\b|\block the (car|doors?)\b|\bunlock the (car|doors?)\b"),
    ("music_control", r"\b(music|song|playlist|play |pause|next track|previous track|skip|volume)\b"),
    ("navigation", r"\b(navigate|directions?|route|take me|drive (to|me)|nearby|nearest|"
                   r"gas station|petrol|fuel pump|petrol pump|filling station|"
                   r"charging station|restaurant|coffee|cafe|hospital|parking)\b"),
    ("vehicle_status", r"\b(fuel|battery|tire|tyre|pressure|engine temp\w*|status|range|"
                       r"how much (gas|fuel|charge))\b"),
    ("contextual_action", r"\b(drowsy|sleepy|tired|exhausted|can'?t see|barely see|"
                          r"getting dark|dark out|restless|eyes? (are |is )?(heavy|drooping))\b"),
]

_SYNONYMS: dict[str, str] = {
    # music
    "kill the music": "pause music",
    "kill music":     "pause music",
    "stop the music": "pause music",
    "stop music":     "pause music",
    "silence":        "pause music",
    "mute music":     "pause music",
    "next song":      "next track",
    "next one":       "next track",
    "previous song":  "previous track",
    "go back":        "previous track",
    "louder":         "volume up",
    "quieter":        "volume down",
    "turn it up":     "volume up",
    "turn it down":   "volume down",
    # climate
    "it's freezing":  "too cold",
    "its freezing":   "too cold",
    "boiling":        "too hot",
    "i'm sweating":   "too hot",
    "im sweating":    "too hot",
    "crank the heat": "heater on",
    # windows
    "roll down":      "open windows",
    "roll up":        "close windows",
    "wind down":      "open windows",
    "wind up":        "close windows",
    # confirmation
    "absolutely":     "yes",
    "do it":          "yes",
    "nah":            "no",
    "negative":       "no",
}


def _normalize(text: str) -> str:
    lowered = text.lower()
    for phrase, replacement in _SYNONYMS.items():
        lowered = lowered.replace(phrase, replacement)
    return lowered


_LLM_SYSTEM = (
    "You classify a car-driver message into exactly one intent label. "
    "Use 'knowledge_query' for ANY question about the car, its features, maintenance, "
    "warning lights, or the owner's manual. "
    "Use 'contextual_action' when the driver describes their physical state or environment "
    "that implies a vehicle action (e.g. feeling drowsy, can't see well, it's dark). "
    "Use 'general_chat' ONLY for messages completely unrelated to the car or driving. "
    "Labels: " + ", ".join(INTENTS) + ". "
    "Reply with the single label only, nothing else."
)


_EXCLUSIVE_INTENTS = {"emergency", "confirmation"}
_TOOL_INTENTS = {
    "climate_control", "window_control", "sunroof_control", "door_control",
    "music_control", "navigation", "vehicle_status", "emergency",
    "contextual_action",
}


def detect_intents(text: str) -> list[tuple[str, str]]:
    """Returns list of (intent, method) pairs — one per distinct intent found.

    Emergency and confirmation are exclusive: if either fires, all other
    matches are dropped. This prevents "help, also play music" from
    diluting an emergency signal.
    """
    lowered = _normalize(text)
    matched: list[tuple[str, str]] = []
    seen: set[str] = set()

    for intent, pattern in _RULES:
        if intent not in seen and re.search(pattern, lowered):
            matched.append((intent, "rules"))
            seen.add(intent)

    # Exclusive intents take sole ownership of the turn.
    exclusive = [pair for pair in matched if pair[0] in _EXCLUSIVE_INTENTS]
    if exclusive:
        return exclusive[:1]

    if matched:
        # contextual_action is a catch-all — suppress it when a specific tool
        # intent already covers the request to avoid duplicate planning.
        specific = [p for p in matched if p[0] != "contextual_action"]
        if specific:
            return specific
        return matched

    # LLM fallback when no rule fires.
    answer = generate(_LLM_SYSTEM, text, fallback="general_chat").strip().lower()
    for intent in INTENTS:
        if intent in answer:
            return [(intent, "llm")]
    return [("general_chat", "fallback")]


def detect_intent(text: str) -> tuple[str, str]:
    """Single-intent wrapper kept for backward compatibility."""
    return detect_intents(text)[0]
