"""Safety Agent: every plan passes through here before execution.

Hard rules (deterministic — safety must never depend on an SLM):
  - Emergency tools are always allowed.
  - Opening windows/sunroof while it rains or snows -> hold the plan and
    ask the driver to confirm.
  - Sunroof operation above 120 km/h -> blocked (manual limit).
  - Cabin temperature outside 16-30 C -> blocked by tool validation.

Verdicts: allow | confirm (plan parked in session_store) | block.
"""
from app.services import vehicle

AGENT_NAME = "SafetyAgent"

SUNROOF_MAX_SPEED_KMH = 120


def review_plan(plan: list[dict]) -> dict:
    state = vehicle.get_state()
    env = state.get("environment", {})
    weather = env.get("weather", "clear")
    speed = state.get("speed_kmh", 0)

    for step in plan:
        tool, args = step["tool"], step["args"]

        if tool == "emergency":
            return {"verdict": "allow", "reason": "Emergency actions are always permitted."}

        if tool == "sunroof_control" and args.get("action") in ("open", "tilt") \
                and speed > SUNROOF_MAX_SPEED_KMH:
            return {
                "verdict": "block",
                "reason": f"Sunroof cannot be opened above {SUNROOF_MAX_SPEED_KMH} km/h "
                          f"(current speed {speed} km/h).",
            }

        opens_aperture = (
            (tool == "window_control" and args.get("action") == "open")
            or (tool == "sunroof_control" and args.get("action") in ("open", "tilt"))
        )
        if opens_aperture and weather in ("rain", "snow"):
            return {
                "verdict": "confirm",
                "reason": f"{weather.capitalize()} is currently detected. Opening may let "
                          f"{'water' if weather == 'rain' else 'snow'} into the vehicle.",
                "question": f"{weather.capitalize()} is currently detected. Opening may let "
                            f"{'water' if weather == 'rain' else 'snow'} enter the vehicle. "
                            "Do you still want to continue?",
            }

    return {"verdict": "allow", "reason": "No safety rules triggered."}
