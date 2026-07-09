"""Reasoning Agent: turns intent + context into a concrete action plan.

This is where context-aware behaviour lives:
  "It is hot outside"  -> close windows, AC on, set preferred/comfort temp
  "Open the windows"   -> plain plan; the Safety Agent later checks rain

Planning is deterministic (slot extraction + context rules) because a 1.1B
model cannot be trusted to emit valid tool calls. The SLM contributes a
short reasoning narrative for the explainability panel; if it fails, the
deterministic rationale is shown instead.
"""
import json
import re

from app.db import database
from app.llm.client import generate
from app.services import vehicle

AGENT_NAME = "ReasoningAgent"

COMFORT_TEMP = 22

_GENRES = ("jazz", "rock", "pop", "classical", "lofi")
_WINDOW_SLOTS = {
    "driver": "driver", "passenger": "passenger",
    "rear left": "rear_left", "rear right": "rear_right",
}


def _extract_int(text: str) -> int | None:
    match = re.search(r"\b(\d{1,2})\b", text)
    return int(match.group(1)) if match else None


def _preferred_temp(user_id: str) -> int:
    prefs = database.get_preferences(user_id)
    try:
        return int(prefs.get("favorite_temperature", COMFORT_TEMP))
    except ValueError:
        return COMFORT_TEMP


def plan_actions(user_input: str, intent: str, user_id: str) -> tuple[list[dict], str]:
    """Returns (plan, rationale). A plan is a list of
    {"tool": str, "args": dict} steps, executed in order."""
    text = user_input.lower()
    state = vehicle.get_state()
    env = state.get("environment", {})

    if intent == "climate_control":
        return _plan_climate(text, state, env, user_id)

    if intent == "window_control":
        # Look for the verb closest to "window" so that a multi-action request
        # like "close the sunroof and open the windows" picks up "open", not "close".
        _win_ctx = re.search(
            r"\b(open|close|shut)\b[^.]{0,30}\bwindow|\bwindow[^.]{0,30}\b(open|close|shut)\b",
            text,
        )
        if _win_ctx:
            _verb = next(v for v in _win_ctx.groups() if v)
            action = "close" if _verb in ("close", "shut") else "open"
        else:
            action = "close" if re.search(r"\b(close|shut|up)\b", text) else "open"
        position = next((slot for name, slot in _WINDOW_SLOTS.items() if name in text), "all")
        plan = [{"tool": "window_control", "args": {"action": action, "position": position}}]
        reasons = [f"Driver asked to {action} the {position} window(s)."]
        if action == "open" and state.get("ac_on"):
            # Cooling an open cabin wastes energy; fresh air replaces AC.
            plan.append({"tool": "climate_control", "args": {"action": "off"}})
            reasons.append("AC is currently on — switching it off, since cooling "
                           "is wasted while windows are open.")
        return plan, " ".join(reasons)

    if intent == "sunroof_control":
        action = "close" if re.search(r"\b(close|shut)\b", text) else \
                 "tilt" if "tilt" in text else "open"
        return ([{"tool": "sunroof_control", "args": {"action": action}}],
                f"Driver asked to {action} the sunroof.")

    if intent == "music_control":
        if re.search(r"\b(pause|stop)\b", text):
            action, args = "pause", {}
        elif re.search(r"\b(next|skip)\b", text):
            action, args = "next", {}
        elif re.search(r"\b(previous|back|last)\b", text):
            action, args = "previous", {}
        else:
            action = "play"
            genre = next((g for g in _GENRES if g in text), None)
            if genre is None:
                prefs = database.get_preferences(user_id)
                genre = prefs.get("favorite_genre")
            args = {"genre": genre} if genre else {}
        return ([{"tool": "music_control", "args": {"action": action, **args}}],
                f"Music request mapped to '{action}'.")

    if intent == "navigation":
        if re.search(r"\b(nearby|nearest|find|around)\b", text):
            # Map common synonyms to canonical category names
            _CATEGORY_ALIASES = {
                "gas station":      ["gas", "petrol", "fuel", "pump", "gasoline", "filling"],
                "charging station": ["charging", "charger", "ev station", "electric"],
                "restaurant":       ["restaurant", "food", "eat", "dine", "dhaba", "hotel"],
                "coffee":           ["coffee", "cafe", "starbucks", "tea"],
                "hospital":         ["hospital", "clinic", "doctor", "medical", "pharmacy"],
                "parking":          ["parking", "park"],
            }
            category = "restaurant"  # default
            for cat, aliases in _CATEGORY_ALIASES.items():
                if any(alias in text for alias in aliases):
                    category = cat
                    break
            return ([{"tool": "navigation", "args": {"action": "nearby", "category": category}}],
                    f"Searching nearby places: {category}.")
        dest_match = re.search(r"\b(?:to|towards)\s+(.+?)(?:\.|$)", user_input, re.IGNORECASE)
        destination = dest_match.group(1).strip() if dest_match else user_input
        return ([{"tool": "navigation", "args": {"action": "route", "destination": destination}}],
                f"Routing to '{destination}'.")

    if intent == "door_control":
        action = "unlock" if re.search(r"\bunlock\b", text) else "lock"
        return ([{"tool": "door_control", "args": {"action": action}}],
                f"Driver asked to {action} the doors.")

    if intent == "vehicle_status":
        metric = "fuel" if re.search(r"\b(fuel|gas|range)\b", text) else \
                 "battery" if "battery" in text else \
                 "tires" if re.search(r"\b(tire|tyre|pressure)\b", text) else \
                 "engine" if "engine" in text else "all"
        return ([{"tool": "vehicle_status", "args": {"metric": metric}}],
                f"Status check: {metric}.")

    if intent == "emergency":
        action = "contacts" if "contact" in text else "assistance"
        return ([{"tool": "emergency", "args": {"action": action}}],
                "Emergency request — highest priority, no further reasoning.")

    if intent == "contextual_action":
        return _plan_contextual(text, state, env)

    return [], "No tool action required for this intent."


def _plan_climate(text: str, state: dict, env: dict, user_id: str) -> tuple[list[dict], str]:
    plan: list[dict] = []
    reasons: list[str] = []
    preferred = _preferred_temp(user_id)
    open_windows = [w for w, pos in (state.get("windows") or {}).items() if pos > 0]

    explicit_temp = None
    if re.search(r"\b(temperature|degrees?|set .*to)\b", text):
        explicit_temp = _extract_int(text)

    if re.search(r"\bfan\b", text):
        speed = _extract_int(text)
        if speed is not None:
            plan.append({"tool": "climate_control",
                         "args": {"action": "set_fan_speed", "fan_speed": min(speed, 5)}})
            reasons.append(f"Set fan speed to {min(speed, 5)}.")
    elif re.search(r"\b(off|turn off|switch off|stop)\b", text):
        plan.append({"tool": "climate_control", "args": {"action": "off"}})
        reasons.append("Driver asked to turn the AC off.")
    elif explicit_temp is not None:
        plan.append({"tool": "climate_control",
                     "args": {"action": "set_temperature", "temperature": explicit_temp}})
        reasons.append(f"Driver requested {explicit_temp}C explicitly.")
    elif re.search(r"\b(hot|warm|boiling|stuffy)\b", text):
        # Context-aware comfort plan: cabin will heat up; cooling is most
        # effective with windows closed.
        if open_windows:
            plan.append({"tool": "window_control", "args": {"action": "close", "position": "all"}})
            reasons.append(f"Windows ({', '.join(open_windows)}) are open — closing them so the AC can cool efficiently.")
        plan.append({"tool": "climate_control",
                     "args": {"action": "set_temperature", "temperature": preferred}})
        reasons.append(
            f"It is {env.get('outside_temp_c')}C outside; enabling AC at the driver's "
            f"preferred {preferred}C."
        )
    elif re.search(r"\b(cold|freezing|chilly)\b", text):
        target = max(preferred, 25)
        plan.append({"tool": "climate_control",
                     "args": {"action": "set_temperature", "temperature": target}})
        reasons.append(f"Driver is cold; warming the cabin to {target}C.")
    else:
        plan.append({"tool": "climate_control",
                     "args": {"action": "set_temperature", "temperature": preferred}})
        reasons.append(f"Generic climate request; enabling AC at preferred temperature {preferred}C.")

    return plan, " ".join(reasons)


_CONTEXTUAL_SYSTEM = (
    "You are the action planner of an in-car assistant. "
    "Given what the driver says and the current vehicle state, decide which tools to activate. "
    "Available tools:\n"
    '  {"tool":"window_control","args":{"action":"open|close","position":"driver|passenger|rear_left|rear_right|all"}}\n'
    '  {"tool":"sunroof_control","args":{"action":"open|close|tilt"}}\n'
    '  {"tool":"climate_control","args":{"action":"on|off|set_temperature|set_fan_speed","temperature":16-30,"fan_speed":0-5}}\n'
    '  {"tool":"music_control","args":{"action":"play|pause|next|previous","genre":"jazz|rock|pop|classical|lofi"}}\n'
    "Output ONLY a valid JSON array of tool calls. If no action is needed output [].\n"
    'Example: [{"tool":"window_control","args":{"action":"open","position":"all"}}]'
)

_VALID_TOOL_ARGS: dict[str, dict] = {
    "window_control":  {"action": {"open", "close"}, "position": {"driver", "passenger", "rear_left", "rear_right", "all"}},
    "sunroof_control": {"action": {"open", "close", "tilt"}},
    "climate_control": {"action": {"on", "off", "set_temperature", "set_fan_speed"}},
    "music_control":   {"action": {"play", "pause", "next", "previous"}, "genre": {"jazz", "rock", "pop", "classical", "lofi"}},
}


def _validate_slm_plan(raw: list) -> list[dict]:
    validated = []
    for step in raw:
        if not isinstance(step, dict):
            continue
        tool = step.get("tool")
        args = dict(step.get("args", {}))
        constraints = _VALID_TOOL_ARGS.get(tool)
        if not constraints:
            continue
        if args.get("action") not in constraints.get("action", set()):
            continue
        if "position" in args and "position" in constraints:
            if args["position"] not in constraints["position"]:
                args["position"] = "all"
        if tool == "climate_control":
            if args.get("action") == "set_temperature":
                try:
                    args["temperature"] = max(16, min(30, int(args.get("temperature", 22))))
                except (ValueError, TypeError):
                    args["temperature"] = 22
            if args.get("action") == "set_fan_speed":
                try:
                    args["fan_speed"] = max(0, min(5, int(args.get("fan_speed", 3))))
                except (ValueError, TypeError):
                    args["fan_speed"] = 3
        if "genre" in args and args["genre"] not in constraints.get("genre", set()):
            del args["genre"]
        validated.append({"tool": tool, "args": args})
    return validated


def _plan_contextual(text: str, state: dict, env: dict) -> tuple[list[dict], str]:
    context = (
        f"Speed: {state.get('speed_kmh', 0)} km/h, "
        f"Weather: {env.get('weather', 'clear')}, "
        f"Outside temp: {env.get('outside_temp_c', 20)}C, "
        f"AC: {'on' if state.get('ac_on') else 'off'}, "
        f"Windows: {state.get('windows', {})}"
    )
    prompt = f"Vehicle state: {context}\nDriver says: {text}"
    raw = generate(_CONTEXTUAL_SYSTEM, prompt, fallback="[]")

    match = re.search(r"\[.*?\]", raw, re.DOTALL)
    if not match:
        return [], "No contextual action inferred."
    try:
        raw_plan = json.loads(match.group())
    except json.JSONDecodeError:
        return [], "Could not parse SLM plan."
    if not isinstance(raw_plan, list):
        return [], "Invalid plan format from SLM."

    plan = _validate_slm_plan(raw_plan)
    if not plan:
        return [], "SLM plan had no valid tool calls."
    return plan, f"SLM inferred actions from driver context: '{text}'"


_NARRATIVE_SYSTEM = (
    "You are the reasoning module of a car assistant. In one or two short sentences, "
    "explain why the planned actions fit the driver's request and context. "
    "Do not invent actions."
)


def reasoning_narrative(user_input: str, plan: list[dict], rationale: str,
                        context_summary: str) -> str:
    if not plan:
        return rationale
    plan_text = "; ".join(f"{p['tool']}({p['args']})" for p in plan)
    prompt = (f"Driver said: {user_input}\nVehicle context: {context_summary}\n"
              f"Planned actions: {plan_text}")
    return generate(_NARRATIVE_SYSTEM, prompt, fallback=rationale)
