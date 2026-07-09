"""Emergency assistance tool. Always allowed by the safety agent."""
from app.can import messages as msg
from app.can.bus import CANFrame, get_bus

_CONTACTS = [
    {"name": "Emergency Services", "number": "112"},
    {"name": "Roadside Assistance", "number": "1800-209-8282"},
    {"name": "Primary Contact (Mom)", "number": "+91-98xxxxxx12"},
]


def emergency(args: dict) -> dict:
    action = args.get("action", "assistance")
    get_bus().send(CANFrame(msg.EMERGENCY_CMD, msg.encode_emergency_cmd(action)))
    if action == "contacts":
        listing = "; ".join(f"{c['name']}: {c['number']}" for c in _CONTACTS)
        return {"success": True, "message": f"Emergency contacts: {listing}",
                "state": {"contacts": _CONTACTS}}
    return {
        "success": True,
        "message": "Emergency assistance activated. Your location has been shared with "
                   "emergency services (simulated). Hazard lights on. Stay calm — help is on the way.",
        "state": {"emergency_active": True, "location_shared": True, "hazard_lights": True},
    }
