"""In-memory software CAN bus — singleton pub/sub message broker.

Thread-safe. Any node calls send(); all subscribers on that arbitration
ID (or wildcard subscribers) receive the frame synchronously.
"""
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class CANFrame:
    arbitration_id: int       # 11-bit standard frame (0x000–0x7FF)
    data: bytes               # 0–8 bytes
    timestamp: float = field(default_factory=time.time)

    @property
    def dlc(self) -> int:
        return len(self.data)

    def __repr__(self) -> str:
        hex_id = f"0x{self.arbitration_id:03X}"
        hex_data = " ".join(f"{b:02X}" for b in self.data)
        return f"CANFrame(id={hex_id}, dlc={self.dlc}, data=[{hex_data}])"


Listener = Callable[[CANFrame], None]


class CANBus:
    """Single software CAN bus. Shared by all ECUs and tool callers."""

    def __init__(self) -> None:
        self._by_id: dict[int, list[Listener]] = {}
        self._wildcard: list[Listener] = []
        self._lock = threading.Lock()

    def subscribe(self, callback: Listener, arbitration_id: int | None = None) -> None:
        """Subscribe to a specific arbitration ID or to every frame (id=None)."""
        with self._lock:
            if arbitration_id is None:
                self._wildcard.append(callback)
            else:
                self._by_id.setdefault(arbitration_id, []).append(callback)

    def send(self, frame: CANFrame) -> None:
        """Broadcast frame to all matching + wildcard subscribers."""
        with self._lock:
            listeners = list(self._by_id.get(frame.arbitration_id, [])) + list(self._wildcard)
        for fn in listeners:
            try:
                fn(frame)
            except Exception as exc:
                logger.warning("CAN listener error (frame skipped): %s", exc)

    def send_raw(self, arbitration_id: int, data: bytes) -> CANFrame:
        frame = CANFrame(arbitration_id=arbitration_id, data=data)
        self.send(frame)
        return frame


_bus: CANBus = CANBus()


def get_bus() -> CANBus:
    return _bus
