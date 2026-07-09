"""Tool registry: single dispatch point for every tool call.

Each entry carries a JSON-schema-style description (what an LLM with
native function-calling would receive) plus the python callable. All
executions are logged to SQLite for the explainability panel.
"""
from app.db import database
from app.tools.emergency_tools import emergency
from app.tools.media_tools import music_control
from app.tools.navigation_tools import navigation
from app.tools.vehicle_tools import (
    climate_control,
    door_control,
    sunroof_control,
    vehicle_status,
    window_control,
)

TOOLS: dict[str, dict] = {
    "climate_control": {
        "fn": climate_control,
        "description": "Control AC, cabin temperature (16-30 C) and fan speed (0-5).",
        "parameters": {
            "action": "on | off | set_temperature | set_fan_speed",
            "temperature": "int, only for set_temperature",
            "fan_speed": "int 0-5, only for set_fan_speed",
        },
    },
    "window_control": {
        "fn": window_control,
        "description": "Open or close windows.",
        "parameters": {
            "action": "open | close",
            "position": "driver | passenger | rear_left | rear_right | all",
        },
    },
    "sunroof_control": {
        "fn": sunroof_control,
        "description": "Open, close or tilt the sunroof.",
        "parameters": {"action": "open | close | tilt"},
    },
    "navigation": {
        "fn": navigation,
        "description": "Set a route to a destination or find nearby places.",
        "parameters": {
            "action": "route | nearby",
            "destination": "string, for route",
            "category": "gas station | charging station | restaurant | coffee | hospital | parking",
        },
    },
    "vehicle_status": {
        "fn": vehicle_status,
        "description": "Report fuel, battery, tire pressure and engine temperature.",
        "parameters": {"metric": "all | fuel | battery | tires | engine"},
    },
    "music_control": {
        "fn": music_control,
        "description": "Play, pause or skip music; optionally pick a genre.",
        "parameters": {
            "action": "play | pause | next | previous",
            "genre": "jazz | rock | pop | classical | lofi (optional)",
            "track": "string (optional)",
        },
    },
    "door_control": {
        "fn": door_control,
        "description": "Lock or unlock the car doors.",
        "parameters": {"action": "lock | unlock"},
    },
    "emergency": {
        "fn": emergency,
        "description": "Trigger emergency assistance or list emergency contacts.",
        "parameters": {"action": "assistance | contacts"},
    },
}


def execute_tool(tool_name: str, args: dict, user_id: str) -> dict:
    entry = TOOLS.get(tool_name)
    if entry is None:
        result = {"success": False, "message": f"Unknown tool: {tool_name}"}
        database.log_tool(user_id, tool_name, args, result, False)
        return result
    try:
        result = entry["fn"](args)
    except Exception as exc:
        result = {"success": False, "message": f"Tool error: {exc}"}
    database.log_tool(user_id, tool_name, args, result, bool(result.get("success")))
    return result


def tool_catalog() -> list[dict]:
    return [
        {"name": name, "description": entry["description"], "parameters": entry["parameters"]}
        for name, entry in TOOLS.items()
    ]
