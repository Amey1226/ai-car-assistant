"""CAN bus monitor: subscribes to every frame and logs it to SQLite.

The /can/log API endpoint reads from the can_log table that this module
populates. One monitor is initialized at startup; it never needs to be
called again after that.
"""
import logging

from app.can import messages as msg
from app.can.bus import CANFrame, get_bus
from app.db import database

logger = logging.getLogger(__name__)


def _on_frame(frame: CANFrame) -> None:
    name = msg.ID_NAMES.get(frame.arbitration_id,
                             f"0x{frame.arbitration_id:03X}")
    hex_data = " ".join(f"{b:02X}" for b in frame.data)
    decoder = msg.DECODERS.get(frame.arbitration_id)
    try:
        decoded = decoder(frame.data) if decoder else {}
    except Exception:
        decoded = {}

    database.log_can_frame(
        arbitration_id=frame.arbitration_id,
        name=name,
        dlc=frame.dlc,
        hex_data=hex_data,
        decoded=decoded,
        timestamp=frame.timestamp,
    )
    logger.debug("CAN  %s  [%s]  %s", name, hex_data, decoded)


def initialize_monitor() -> None:
    """Call once at startup — subscribes to every frame on the bus."""
    get_bus().subscribe(_on_frame)
    logger.info("CAN monitor active.")
