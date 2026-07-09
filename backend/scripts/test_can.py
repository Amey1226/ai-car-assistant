"""CAN bus smoke tests — run from backend/:
    python -m scripts.test_can
No Ollama required. Tests the CAN layer in isolation from the LLM.
"""
import sys
import time

from app.db import database
from app.services import vehicle


def check(name: str, condition: bool, detail: str = "") -> bool:
    status = "PASS" if condition else "FAIL"
    suffix = f"  [{detail}]" if detail and not condition else ""
    print(f"  {status}  {name}{suffix}")
    return condition


def main() -> int:
    database.init_db()
    vehicle.ensure_defaults()
    ok = True

    # ---------------------------------------------------- bus pub/sub
    print("CAN bus pub/sub:")
    from app.can.bus import CANBus, CANFrame
    bus = CANBus()
    received: list[CANFrame] = []
    bus.subscribe(received.append, 0x100)
    bus.send(CANFrame(0x100, b"\x01\x02\x03"))
    ok &= check("specific subscriber receives matching frame",
                len(received) == 1 and received[0].data == b"\x01\x02\x03")

    wildcard: list[CANFrame] = []
    bus.subscribe(wildcard.append)
    bus.send(CANFrame(0x200, b"\xFF"))
    ok &= check("wildcard subscriber receives all frames", len(wildcard) == 1)
    ok &= check("specific subscriber ignores non-matching id", len(received) == 1)

    # ------------------------------------------------ message encode/decode
    print("Message encode/decode round-trips:")
    from app.can import messages as msg

    raw = msg.encode_climate_cmd("set_temperature", 21, 3)
    dec = msg.decode_climate_cmd(raw)
    ok &= check("climate cmd round-trip",
                dec == {"action": "set_temperature", "temperature": 21, "fan_speed": 3},
                str(dec))

    raw = msg.encode_body_status(
        {"driver": 100, "passenger": 0, "rear_left": 0, "rear_right": 0},
        "tilted", False)
    dec = msg.decode_body_status(raw)
    ok &= check("body status round-trip",
                dec["windows"]["driver"] == 100
                and dec["sunroof"] == "tilted"
                and not dec["doors_locked"],
                str(dec))

    raw = msg.encode_media_cmd("play", "jazz")
    dec = msg.decode_media_cmd(raw)
    ok &= check("media cmd round-trip",
                dec == {"action": "play", "genre": "jazz"}, str(dec))

    raw = msg.encode_nav_cmd("route", "Airport")
    dec = msg.decode_nav_cmd(raw)
    ok &= check("nav cmd round-trip action", dec["action"] == "route")
    ok &= check("nav cmd destination truncated to 6 chars",
                dec["destination"] == "Airpor")

    raw = msg.encode_engine_status(80, 92, 65)
    dec = msg.decode_engine_status(raw)
    ok &= check("engine status round-trip",
                dec == {"speed_kmh": 80, "engine_temp_c": 92, "fuel_percent": 65},
                str(dec))

    # ------------------------------------------------- monitor + db log
    print("Monitor logging:")
    from app.can.monitor import initialize_monitor
    from app.can.bus import get_bus
    initialize_monitor()
    get_bus().send(CANFrame(msg.BROADCAST, msg.encode_broadcast("smoke")))
    time.sleep(0.05)
    frames = database.get_can_log(5)
    ok &= check("monitor logged BROADCAST frame",
                any(f["name"] == "BROADCAST" for f in frames),
                str([f["name"] for f in frames]))
    ok &= check("logged frame has decoded field",
                all("decoded" in f for f in frames))

    # ------------------------------------------ bridge fires on state update
    print("Bridge integration:")
    vehicle.update_state({"ac_on": True, "cabin_temperature": 20})
    time.sleep(0.05)
    frames = database.get_can_log(10)
    ok &= check("CLIMATE_STATUS logged after update_state",
                any(f["name"] == "CLIMATE_STATUS" for f in frames),
                str([f["name"] for f in frames]))

    # ---------------------------------------------- tool CMD -> STATUS pair
    print("Tool CMD->STATUS pair:")
    from app.tools.registry import execute_tool
    before = len(database.get_can_log(100))
    execute_tool("climate_control", {"action": "set_temperature", "temperature": 22}, "driver_1")
    time.sleep(0.1)
    after_frames = database.get_can_log(100)
    new_names = [f["name"] for f in after_frames[:len(after_frames) - before]]
    ok &= check("CLIMATE_CMD published by tool",
                "CLIMATE_CMD" in new_names, str(new_names))
    ok &= check("CLIMATE_STATUS published by bridge",
                "CLIMATE_STATUS" in new_names, str(new_names))

    execute_tool("window_control", {"action": "open", "position": "driver"}, "driver_1")
    time.sleep(0.1)
    latest = [f["name"] for f in database.get_can_log(10)]
    ok &= check("BODY_CMD published by window tool", "BODY_CMD" in latest, str(latest))
    ok &= check("BODY_STATUS published by bridge", "BODY_STATUS" in latest, str(latest))

    # ------------------------------------------ ECU response to BROADCAST
    print("ECU broadcast response:")
    from app.can.ecus import initialize_ecus
    ecus = initialize_ecus(get_bus())
    get_bus().send(CANFrame(msg.BROADCAST, msg.encode_broadcast("ping")))
    time.sleep(0.05)
    latest = [f["name"] for f in database.get_can_log(10)]
    ok &= check("EngineECU responds to BROADCAST with ENGINE_STATUS",
                "ENGINE_STATUS" in latest, str(latest))
    ok &= check("BatteryECU responds to BROADCAST with BATTERY_STATUS",
                "BATTERY_STATUS" in latest, str(latest))

    print("\n" + ("ALL CAN CHECKS PASSED" if ok else "SOME CAN CHECKS FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
