"""Simulated vehicle + environment.

State is persisted in SQLite (vehicle_state table) so it survives restarts
and so the dashboard, tools, and safety agent all read one source of truth.
The environment (weather, outside temperature) is simulated and can be
changed from the dashboard to demo context-aware reasoning.
"""
from app.db import database
from app.can.bridge import publish_from_state_update

DEFAULT_STATE = {
    "ac_on": False,
    "cabin_temperature": 24,
    "fan_speed": 2,                # 0-5
    "windows": {                   # 0 = closed, 100 = fully open
        "driver": 0, "passenger": 0, "rear_left": 0, "rear_right": 0,
    },
    "sunroof": "closed",           # closed | open | tilted
    "doors_locked": True,
    "speed_kmh": 0,
    "fuel_percent": 68,
    "battery_percent": 91,
    "engine_temp_c": 90,
    "tire_pressure_psi": {
        "front_left": 33, "front_right": 33, "rear_left": 32, "rear_right": 34,
    },
    "music": {"status": "stopped", "track": None, "genre": None},
    "environment": {
        "weather": "clear",        # clear | rain | snow
        "outside_temp_c": 31,
    },
    "location": {"lat": 18.5204, "lng": 73.8567},  # updated by browser GPS
}


def ensure_defaults() -> None:
    """Seed any missing keys without clobbering existing state."""
    current = database.get_vehicle_state()
    missing = {k: v for k, v in DEFAULT_STATE.items() if k not in current}
    if missing:
        database.set_vehicle_state(missing)


def get_state() -> dict:
    return database.get_vehicle_state()


def update_state(updates: dict) -> dict:
    """Shallow-merge updates; nested dicts are merged one level deep so a
    tool can update just the driver window."""
    current = database.get_vehicle_state()
    merged = {}
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(current.get(key), dict):
            merged[key] = {**current[key], **value}
        else:
            merged[key] = value
    database.set_vehicle_state(merged)
    new_state = get_state()
    publish_from_state_update(updates, new_state)
    return new_state


def state_summary(state: dict | None = None) -> str:
    """Compact natural-language snapshot injected into LLM prompts."""
    s = state or get_state()
    windows = s.get("windows", {})
    open_windows = [name for name, pos in windows.items() if pos > 0]
    env = s.get("environment", {})
    music = s.get("music", {})
    parts = [
        f"AC {'on' if s.get('ac_on') else 'off'} at {s.get('cabin_temperature')}C, fan {s.get('fan_speed')}/5",
        f"windows open: {', '.join(open_windows) if open_windows else 'none'}",
        f"sunroof {s.get('sunroof')}",
        f"doors {'locked' if s.get('doors_locked') else 'unlocked'}",
        f"speed {s.get('speed_kmh')} km/h",
        f"fuel {s.get('fuel_percent')}%",
        f"battery {s.get('battery_percent')}%",
        f"music {music.get('status')}" + (f" ({music.get('track')})" if music.get("track") else ""),
        f"weather {env.get('weather')}, outside {env.get('outside_temp_c')}C",
    ]
    return "; ".join(parts)
