"""Virtual ECUs — simulate real vehicle modules on the CAN bus.

Each ECU subscribes to its command message ID and publishes a status
frame back after the vehicle state has been updated by the tool layer.
This gives the CAN log an authentic command → response pattern.
"""
import logging

from app.can import messages as msg
from app.can.bus import CANBus, CANFrame

logger = logging.getLogger(__name__)


class ClimateControlECU:
    NAME = "ClimateControlECU"

    def __init__(self, bus: CANBus) -> None:
        self._bus = bus
        bus.subscribe(self._on_frame, msg.CLIMATE_CMD)

    def _on_frame(self, frame: CANFrame) -> None:
        from app.services import vehicle
        decoded = msg.decode_climate_cmd(frame.data)
        logger.debug("%s <- %s", self.NAME, decoded)
        state = vehicle.get_state()
        self._bus.send(CANFrame(
            arbitration_id=msg.CLIMATE_STATUS,
            data=msg.encode_climate_status(
                state.get("ac_on", False),
                state.get("cabin_temperature", 24),
                state.get("fan_speed", 2),
            ),
        ))


class BodyControlECU:
    NAME = "BodyControlECU"

    def __init__(self, bus: CANBus) -> None:
        self._bus = bus
        bus.subscribe(self._on_frame, msg.BODY_CMD)

    def _on_frame(self, frame: CANFrame) -> None:
        from app.services import vehicle
        decoded = msg.decode_body_cmd(frame.data)
        logger.debug("%s <- %s", self.NAME, decoded)
        state = vehicle.get_state()
        self._bus.send(CANFrame(
            arbitration_id=msg.BODY_STATUS,
            data=msg.encode_body_status(
                state.get("windows", {}),
                state.get("sunroof", "closed"),
                state.get("doors_locked", True),
            ),
        ))


class EngineECU:
    NAME = "EngineECU"

    def __init__(self, bus: CANBus) -> None:
        self._bus = bus
        bus.subscribe(self._on_broadcast, msg.BROADCAST)

    def _on_broadcast(self, frame: CANFrame) -> None:
        from app.services import vehicle
        state = vehicle.get_state()
        self._bus.send(CANFrame(
            arbitration_id=msg.ENGINE_STATUS,
            data=msg.encode_engine_status(
                state.get("speed_kmh", 0),
                state.get("engine_temp_c", 90),
                state.get("fuel_percent", 68),
            ),
        ))


class BatteryECU:
    NAME = "BatteryECU"

    def __init__(self, bus: CANBus) -> None:
        self._bus = bus
        bus.subscribe(self._on_broadcast, msg.BROADCAST)

    def _on_broadcast(self, frame: CANFrame) -> None:
        from app.services import vehicle
        state = vehicle.get_state()
        self._bus.send(CANFrame(
            arbitration_id=msg.BATTERY_STATUS,
            data=msg.encode_battery_status(state.get("battery_percent", 91)),
        ))


class MediaECU:
    NAME = "MediaECU"

    def __init__(self, bus: CANBus) -> None:
        self._bus = bus
        bus.subscribe(self._on_frame, msg.MEDIA_CMD)

    def _on_frame(self, frame: CANFrame) -> None:
        from app.services import vehicle
        decoded = msg.decode_media_cmd(frame.data)
        logger.debug("%s <- %s", self.NAME, decoded)
        state = vehicle.get_state()
        music = state.get("music", {})
        self._bus.send(CANFrame(
            arbitration_id=msg.MEDIA_STATUS,
            data=msg.encode_media_status(
                music.get("status", "stopped"),
                music.get("genre"),
            ),
        ))


class NavigationECU:
    NAME = "NavigationECU"

    def __init__(self, bus: CANBus) -> None:
        bus.subscribe(self._on_frame, msg.NAV_CMD)

    def _on_frame(self, frame: CANFrame) -> None:
        decoded = msg.decode_nav_cmd(frame.data)
        logger.debug("%s <- %s", self.NAME, decoded)


class EmergencyECU:
    NAME = "EmergencyECU"

    def __init__(self, bus: CANBus) -> None:
        bus.subscribe(self._on_frame, msg.EMERGENCY_CMD)

    def _on_frame(self, frame: CANFrame) -> None:
        decoded = msg.decode_emergency_cmd(frame.data)
        logger.warning("%s <- EMERGENCY: %s", self.NAME, decoded)


def initialize_ecus(bus: CANBus) -> list:
    """Instantiate all ECUs and wire them to the bus. Returns the list
    so callers can keep references alive (prevents GC of subscribers)."""
    return [
        ClimateControlECU(bus),
        BodyControlECU(bus),
        EngineECU(bus),
        BatteryECU(bus),
        MediaECU(bus),
        NavigationECU(bus),
        EmergencyECU(bus),
    ]
