"""CAN message catalogue — software equivalent of a DBC file.

Arbitration IDs (11-bit, 0x000–0x7FF):
  0x100  ENGINE_STATUS    (status)  speed, engine_temp, fuel
  0x200  CLIMATE_CMD      (command) action, temperature, fan_speed
  0x210  CLIMATE_STATUS   (status)  ac_on, cabin_temp, fan_speed
  0x300  BODY_CMD         (command) subsystem, action, position
  0x310  BODY_STATUS      (status)  window bitmap, sunroof, doors
  0x400  BATTERY_STATUS   (status)  battery_percent
  0x500  MEDIA_CMD        (command) action, genre
  0x510  MEDIA_STATUS     (status)  playback status, genre
  0x600  NAV_CMD          (command) action, 6-char destination prefix
  0x700  EMERGENCY_CMD    (command) action
  0x7FF  BROADCAST        (any)     bus-wide ping / health check

Encoding: simple byte-level packing with struct. Real vehicles use
J1939 or proprietary bit-level DBC definitions; this mirrors that
structure while staying readable in Python.
"""
import struct

# ----------------------------------------------------------- arbitration IDs
ENGINE_STATUS    = 0x100
CLIMATE_CMD      = 0x200
CLIMATE_STATUS   = 0x210
BODY_CMD         = 0x300
BODY_STATUS      = 0x310
BATTERY_STATUS   = 0x400
MEDIA_CMD        = 0x500
MEDIA_STATUS     = 0x510
NAV_CMD          = 0x600
EMERGENCY_CMD    = 0x700
BROADCAST        = 0x7FF

# Human-readable names for the monitor log.
ID_NAMES: dict[int, str] = {
    ENGINE_STATUS:   "ENGINE_STATUS",
    CLIMATE_CMD:     "CLIMATE_CMD",
    CLIMATE_STATUS:  "CLIMATE_STATUS",
    BODY_CMD:        "BODY_CMD",
    BODY_STATUS:     "BODY_STATUS",
    BATTERY_STATUS:  "BATTERY_STATUS",
    MEDIA_CMD:       "MEDIA_CMD",
    MEDIA_STATUS:    "MEDIA_STATUS",
    NAV_CMD:         "NAV_CMD",
    EMERGENCY_CMD:   "EMERGENCY_CMD",
    BROADCAST:       "BROADCAST",
}

# ------------------------------------------------ ENGINE_STATUS (0x100) — 3 B
def encode_engine_status(speed_kmh: int, engine_temp_c: int, fuel_percent: int) -> bytes:
    # B0: speed 0–255 km/h
    # B1: engine temp + 40 offset (so 90°C → 130, avoiding negative raw value)
    # B2: fuel 0–100 %
    return struct.pack("BBB", min(speed_kmh, 255), min(engine_temp_c + 40, 255),
                       min(fuel_percent, 100))

def decode_engine_status(data: bytes) -> dict:
    speed, temp_raw, fuel = struct.unpack("BBB", data[:3])
    return {"speed_kmh": speed, "engine_temp_c": temp_raw - 40, "fuel_percent": fuel}

# ----------------------------------------------- CLIMATE_CMD (0x200) — 3 B
_CLIMATE_ACTIONS = {"on": 1, "off": 2, "set_temperature": 3, "set_fan_speed": 4}
_CLIMATE_ACTIONS_INV = {v: k for k, v in _CLIMATE_ACTIONS.items()}

def encode_climate_cmd(action: str, temperature: int = 0, fan_speed: int = 0) -> bytes:
    return struct.pack("BBB", _CLIMATE_ACTIONS.get(action, 0),
                       max(0, min(temperature, 255)), max(0, min(fan_speed, 5)))

def decode_climate_cmd(data: bytes) -> dict:
    code, temp, fan = struct.unpack("BBB", data[:3])
    return {"action": _CLIMATE_ACTIONS_INV.get(code, "unknown"),
            "temperature": temp, "fan_speed": fan}

# --------------------------------------------- CLIMATE_STATUS (0x210) — 3 B
def encode_climate_status(ac_on: bool, cabin_temp: int, fan_speed: int) -> bytes:
    return struct.pack("BBB", int(ac_on), max(0, min(cabin_temp, 255)),
                       max(0, min(fan_speed, 5)))

def decode_climate_status(data: bytes) -> dict:
    ac, temp, fan = struct.unpack("BBB", data[:3])
    return {"ac_on": bool(ac), "cabin_temperature": temp, "fan_speed": fan}

# -------------------------------------------------- BODY_CMD (0x300) — 3 B
_BODY_SUB  = {"window": 0, "sunroof": 1, "doors": 2}
_BODY_ACT  = {"close": 0, "open": 1, "tilt": 2, "lock": 3, "unlock": 4}
_BODY_POS  = {"all": 0, "driver": 1, "passenger": 2, "rear_left": 3, "rear_right": 4}
_BODY_SUB_INV = {v: k for k, v in _BODY_SUB.items()}
_BODY_ACT_INV = {v: k for k, v in _BODY_ACT.items()}
_BODY_POS_INV = {v: k for k, v in _BODY_POS.items()}

def encode_body_cmd(subsystem: str, action: str, position: str = "all") -> bytes:
    return struct.pack("BBB", _BODY_SUB.get(subsystem, 0),
                       _BODY_ACT.get(action, 0), _BODY_POS.get(position, 0))

def decode_body_cmd(data: bytes) -> dict:
    sub, act, pos = struct.unpack("BBB", data[:3])
    return {"subsystem": _BODY_SUB_INV.get(sub, "unknown"),
            "action": _BODY_ACT_INV.get(act, "unknown"),
            "position": _BODY_POS_INV.get(pos, "all")}

# ------------------------------------------------ BODY_STATUS (0x310) — 3 B
_WIN_ORDER = ["driver", "passenger", "rear_left", "rear_right"]
_SUNROOF_CODE = {"closed": 0, "open": 1, "tilted": 2}
_SUNROOF_CODE_INV = {v: k for k, v in _SUNROOF_CODE.items()}

def encode_body_status(windows: dict, sunroof: str, doors_locked: bool) -> bytes:
    bitmap = 0
    for i, name in enumerate(_WIN_ORDER):
        if windows.get(name, 0) > 0:
            bitmap |= (1 << i)
    return struct.pack("BBB", bitmap, _SUNROOF_CODE.get(sunroof, 0), int(doors_locked))

def decode_body_status(data: bytes) -> dict:
    bitmap, sunroof_code, locked = struct.unpack("BBB", data[:3])
    windows = {name: (100 if bitmap & (1 << i) else 0)
               for i, name in enumerate(_WIN_ORDER)}
    return {"windows": windows,
            "sunroof": _SUNROOF_CODE_INV.get(sunroof_code, "closed"),
            "doors_locked": bool(locked)}

# ----------------------------------------------- BATTERY_STATUS (0x400) — 1 B
def encode_battery_status(battery_percent: int) -> bytes:
    return struct.pack("B", min(battery_percent, 100))

def decode_battery_status(data: bytes) -> dict:
    return {"battery_percent": data[0]}

# -------------------------------------------------- MEDIA_CMD (0x500) — 2 B
_MEDIA_ACT  = {"play": 1, "pause": 2, "next": 3, "previous": 4}
_MEDIA_GENRE = {None: 0, "jazz": 1, "rock": 2, "pop": 3, "classical": 4, "lofi": 5}
_MEDIA_ACT_INV   = {v: k for k, v in _MEDIA_ACT.items()}
_MEDIA_GENRE_INV = {v: k for k, v in _MEDIA_GENRE.items()}

def encode_media_cmd(action: str, genre: str | None = None) -> bytes:
    return struct.pack("BB", _MEDIA_ACT.get(action, 0), _MEDIA_GENRE.get(genre, 0))

def decode_media_cmd(data: bytes) -> dict:
    act, genre = struct.unpack("BB", data[:2])
    return {"action": _MEDIA_ACT_INV.get(act, "unknown"),
            "genre": _MEDIA_GENRE_INV.get(genre)}

# ----------------------------------------------- MEDIA_STATUS (0x510) — 2 B
_MEDIA_STAT = {"stopped": 0, "playing": 1, "paused": 2}
_MEDIA_STAT_INV = {v: k for k, v in _MEDIA_STAT.items()}

def encode_media_status(status: str, genre: str | None) -> bytes:
    return struct.pack("BB", _MEDIA_STAT.get(status, 0), _MEDIA_GENRE.get(genre, 0))

def decode_media_status(data: bytes) -> dict:
    stat, genre = struct.unpack("BB", data[:2])
    return {"status": _MEDIA_STAT_INV.get(stat, "stopped"),
            "genre": _MEDIA_GENRE_INV.get(genre)}

# --------------------------------------------------- NAV_CMD (0x600) — 7 B
_NAV_ACT = {"route": 1, "nearby": 2, "cancel": 3}
_NAV_ACT_INV = {v: k for k, v in _NAV_ACT.items()}

def encode_nav_cmd(action: str, destination: str = "") -> bytes:
    dest_bytes = destination[:6].encode("ascii", errors="replace").ljust(6, b"\x00")
    return bytes([_NAV_ACT.get(action, 0)]) + dest_bytes  # 7 bytes total

def decode_nav_cmd(data: bytes) -> dict:
    action = _NAV_ACT_INV.get(data[0], "unknown")
    destination = data[1:7].rstrip(b"\x00").decode("ascii", errors="replace")
    return {"action": action, "destination": destination}

# ------------------------------------------------ EMERGENCY_CMD (0x700) — 1 B
_EMRG_ACT = {"assistance": 1, "contacts": 2}
_EMRG_ACT_INV = {v: k for k, v in _EMRG_ACT.items()}

def encode_emergency_cmd(action: str) -> bytes:
    return struct.pack("B", _EMRG_ACT.get(action, 0))

def decode_emergency_cmd(data: bytes) -> dict:
    return {"action": _EMRG_ACT_INV.get(data[0], "unknown")}

# ------------------------------------------------------- BROADCAST (0x7FF) — 8 B
def encode_broadcast(status: str = "ok") -> bytes:
    return status[:8].encode("ascii", errors="replace").ljust(8, b"\x00")

def decode_broadcast(data: bytes) -> dict:
    return {"status": data.rstrip(b"\x00").decode("ascii", errors="replace")}

# -------------------------------------------------- decoder dispatch table
DECODERS: dict[int, callable] = {
    ENGINE_STATUS:   decode_engine_status,
    CLIMATE_CMD:     decode_climate_cmd,
    CLIMATE_STATUS:  decode_climate_status,
    BODY_CMD:        decode_body_cmd,
    BODY_STATUS:     decode_body_status,
    BATTERY_STATUS:  decode_battery_status,
    MEDIA_CMD:       decode_media_cmd,
    MEDIA_STATUS:    decode_media_status,
    NAV_CMD:         decode_nav_cmd,
    EMERGENCY_CMD:   decode_emergency_cmd,
    BROADCAST:       decode_broadcast,
}
