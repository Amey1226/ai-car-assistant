"""CAN bridge: publishes status frames when vehicle state changes.

Called by vehicle.update_state() after mutating SQLite. Determines
which CAN message IDs to publish based on which keys were updated.
This is the STATUS side of the command -> status pattern:
  tool publishes CMD  ->  state updates  ->  bridge publishes STS
"""
import logging

from app.can import messages as msg
from app.can.bus import CANFrame, get_bus

logger = logging.getLogger(__name__)

_CLIMATE_KEYS = {"ac_on", "cabin_temperature", "fan_speed"}
_BODY_KEYS    = {"windows", "sunroof", "doors_locked"}
_ENGINE_KEYS  = {"speed_kmh", "engine_temp_c", "fuel_percent"}


def publish_from_state_update(updates: dict, new_state: dict) -> None:
    """Publish the appropriate status frames for the keys that changed."""
    bus = get_bus()

    if _CLIMATE_KEYS & set(updates):
        bus.send(CANFrame(
            arbitration_id=msg.CLIMATE_STATUS,
            data=msg.encode_climate_status(
                new_state.get("ac_on", False),
                new_state.get("cabin_temperature", 24),
                new_state.get("fan_speed", 2),
            ),
        ))

    if _BODY_KEYS & set(updates):
        bus.send(CANFrame(
            arbitration_id=msg.BODY_STATUS,
            data=msg.encode_body_status(
                new_state.get("windows", {}),
                new_state.get("sunroof", "closed"),
                new_state.get("doors_locked", True),
            ),
        ))

    if _ENGINE_KEYS & set(updates):
        bus.send(CANFrame(
            arbitration_id=msg.ENGINE_STATUS,
            data=msg.encode_engine_status(
                new_state.get("speed_kmh", 0),
                new_state.get("engine_temp_c", 90),
                new_state.get("fuel_percent", 68),
            ),
        ))

    if "battery_percent" in updates:
        bus.send(CANFrame(
            arbitration_id=msg.BATTERY_STATUS,
            data=msg.encode_battery_status(new_state.get("battery_percent", 0)),
        ))

    if "music" in updates:
        music = new_state.get("music", {})
        bus.send(CANFrame(
            arbitration_id=msg.MEDIA_STATUS,
            data=msg.encode_media_status(
                music.get("status", "stopped"),
                music.get("genre"),
            ),
        ))
