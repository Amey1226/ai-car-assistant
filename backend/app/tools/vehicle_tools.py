"""Vehicle hardware tools: climate, windows, sunroof, status.

Every tool takes a plain `args` dict and returns a JSON-serializable dict
with at least {"success": bool, "message": str}. Tools mutate the
simulated vehicle through the vehicle service only.
"""
from app.services import vehicle
from app.can import messages as msg
from app.can.bus import CANFrame, get_bus

TEMP_MIN, TEMP_MAX = 16, 30
WINDOW_POSITIONS = ["driver", "passenger", "rear_left", "rear_right", "all"]


def climate_control(args: dict) -> dict:
    action = args.get("action")
    updates: dict = {}
    if action == "on":
        updates["ac_on"] = True
    elif action == "off":
        updates["ac_on"] = False
    elif action == "set_temperature":
        temp = args.get("temperature")
        if not isinstance(temp, (int, float)) or not TEMP_MIN <= temp <= TEMP_MAX:
            return {"success": False,
                    "message": f"Temperature must be between {TEMP_MIN} and {TEMP_MAX} C."}
        updates.update(ac_on=True, cabin_temperature=int(temp))
    elif action == "set_fan_speed":
        speed = args.get("fan_speed")
        if not isinstance(speed, int) or not 0 <= speed <= 5:
            return {"success": False, "message": "Fan speed must be 0-5."}
        updates["fan_speed"] = speed
    else:
        return {"success": False, "message": f"Unknown climate action: {action}"}

    get_bus().send(CANFrame(msg.CLIMATE_CMD,
        msg.encode_climate_cmd(action,
                               updates.get("cabin_temperature", 0),
                               updates.get("fan_speed", 0))))
    state = vehicle.update_state(updates)
    return {
        "success": True,
        "message": f"Climate updated: AC {'on' if state['ac_on'] else 'off'}, "
                   f"{state['cabin_temperature']}C, fan {state['fan_speed']}/5.",
        "state": {"ac_on": state["ac_on"],
                  "cabin_temperature": state["cabin_temperature"],
                  "fan_speed": state["fan_speed"]},
    }


def window_control(args: dict) -> dict:
    action = args.get("action")
    position = args.get("position", "all")
    if position not in WINDOW_POSITIONS:
        return {"success": False, "message": f"Unknown window: {position}"}
    if action not in ("open", "close"):
        return {"success": False, "message": f"Unknown window action: {action}"}

    value = 100 if action == "open" else 0
    targets = WINDOW_POSITIONS[:-1] if position == "all" else [position]
    get_bus().send(CANFrame(msg.BODY_CMD,
        msg.encode_body_cmd("window", action, position)))
    state = vehicle.update_state({"windows": {t: value for t in targets}})
    past_tense = "opened" if action == "open" else "closed"
    return {
        "success": True,
        "message": f"{position.replace('_', ' ').title()} window(s) {past_tense}.",
        "state": {"windows": state["windows"]},
    }


def sunroof_control(args: dict) -> dict:
    action = args.get("action")
    if action not in ("open", "close", "tilt"):
        return {"success": False, "message": f"Unknown sunroof action: {action}"}
    target = {"open": "open", "close": "closed", "tilt": "tilted"}[action]
    get_bus().send(CANFrame(msg.BODY_CMD,
        msg.encode_body_cmd("sunroof", action)))
    vehicle.update_state({"sunroof": target})
    return {"success": True, "message": f"Sunroof is now {target}.",
            "state": {"sunroof": target}}


def door_control(args: dict) -> dict:
    action = args.get("action")
    if action not in ("lock", "unlock"):
        return {"success": False, "message": f"Unknown door action: {action}"}
    get_bus().send(CANFrame(msg.BODY_CMD,
        msg.encode_body_cmd("door", action)))
    state = vehicle.update_state({"doors_locked": action == "lock"})
    label = "locked" if state["doors_locked"] else "unlocked"
    return {"success": True, "message": f"Doors {label}.",
            "state": {"doors_locked": state["doors_locked"]}}


def vehicle_status(args: dict) -> dict:
    state = vehicle.get_state()
    metric = args.get("metric", "all")
    report = {
        "fuel": {"fuel_percent": state["fuel_percent"],
                 "estimated_range_km": round(state["fuel_percent"] * 6.5)},
        "battery": {"battery_percent": state["battery_percent"]},
        "tires": {"tire_pressure_psi": state["tire_pressure_psi"],
                  "recommended_psi": 33},
        "engine": {"engine_temp_c": state["engine_temp_c"],
                   "normal_range_c": "85-105"},
    }
    # The message carries the actual readings: it is both the spoken
    # fallback and the ground truth the response grounding gate checks.
    pressures = ", ".join(f"{k.replace('_', ' ')} {v}"
                          for k, v in state["tire_pressure_psi"].items())
    messages = {
        "fuel": f"Fuel is at {state['fuel_percent']}%, roughly "
                f"{round(state['fuel_percent'] * 6.5)} km of range.",
        "battery": f"Battery is at {state['battery_percent']}%.",
        "tires": f"Tire pressures (PSI): {pressures}; recommended is 33.",
        "engine": f"Engine temperature is {state['engine_temp_c']}C (normal 85-105).",
    }
    if metric in report:
        data = {metric: report[metric]}
        message = messages[metric]
    else:
        data = report
        message = " ".join(messages.values())
    return {"success": True, "message": message, "state": data}
