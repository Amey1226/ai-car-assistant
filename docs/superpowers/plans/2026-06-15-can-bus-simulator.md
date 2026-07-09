# CAN Bus Simulator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a software-only CAN bus simulator that gives the AI Car Assistant live, time-varying vehicle telemetry (RPM, temps, voltage, fault codes) so the agent can answer real-time diagnostic questions without any hardware.

**Architecture:** A background thread (`app/can/simulator.py`) runs a state machine that ticks every second, updating vehicle signals per the active scenario (idle, highway, overheating, misfire, etc.) and auto-triggering DTC fault codes when thresholds are crossed. Five new tools (`app/tools/can_tools.py`) expose the simulator to the agent. A new intent `can_diagnostics` routes those questions through the existing LangGraph pipeline.

**Tech Stack:** Python threading (stdlib), existing FastAPI + LangGraph pipeline, no new dependencies.

---

## File Map

| Action | Path | Responsibility |
|---|---|---|
| Create | `backend/app/can/__init__.py` | Package marker |
| Create | `backend/app/can/dtc_codes.py` | DTC code registry with descriptions + severity |
| Create | `backend/app/can/simulator.py` | `CANBusSimulator` class — state machine + background thread |
| Create | `backend/app/tools/can_tools.py` | 5 agent-callable tools reading from simulator |
| Create | `backend/tests/test_can_simulator.py` | Unit tests for simulator + tools |
| Modify | `backend/app/tools/registry.py` | Register 5 new CAN tools |
| Modify | `backend/app/services/intent.py` | Add `can_diagnostics` intent + rules |
| Modify | `backend/app/agents/commander.py` | Route `can_diagnostics` → `VehicleControlAgent` |
| Modify | `backend/app/api/routes.py` | Add `/can/status`, `/can/scenario`, `/can/fault` endpoints |
| Modify | `backend/app/main.py` | Start/stop simulator on FastAPI startup/shutdown |

---

## Task 1: DTC Code Registry

**Files:**
- Create: `backend/app/can/__init__.py`
- Create: `backend/app/can/dtc_codes.py`
- Create: `backend/tests/__init__.py`
- Create: `backend/tests/test_can_simulator.py` (partial — just the DTC test)

- [ ] **Step 1: Create package marker**

Create `backend/app/can/__init__.py` as an empty file.

- [ ] **Step 2: Create `backend/app/can/dtc_codes.py`**

```python
"""DTC (Diagnostic Trouble Code) registry with descriptions and severity."""

DTC_REGISTRY: dict[str, dict] = {
    "P0217": {
        "description": "Engine Overtemperature Condition",
        "system": "Engine Cooling",
        "severity": "critical",
        "action": "Stop driving immediately. Allow engine to cool. Check coolant level.",
    },
    "P0300": {
        "description": "Random/Multiple Cylinder Misfire Detected",
        "system": "Ignition/Fuel",
        "severity": "high",
        "action": "Inspect spark plugs, ignition coils, and fuel injectors.",
    },
    "P0301": {
        "description": "Cylinder 1 Misfire Detected",
        "system": "Ignition/Fuel",
        "severity": "high",
        "action": "Check spark plug and ignition coil on cylinder 1.",
    },
    "P0302": {
        "description": "Cylinder 2 Misfire Detected",
        "system": "Ignition/Fuel",
        "severity": "high",
        "action": "Check spark plug and ignition coil on cylinder 2.",
    },
    "P0562": {
        "description": "System Voltage Low",
        "system": "Charging System",
        "severity": "high",
        "action": "Check battery charge, alternator output, and connections.",
    },
    "P0128": {
        "description": "Coolant Temperature Below Thermostat Regulating Temperature",
        "system": "Engine Cooling",
        "severity": "low",
        "action": "Thermostat may be stuck open. Monitor coolant temp at warm-up.",
    },
    "P0171": {
        "description": "System Too Lean (Bank 1)",
        "system": "Fuel System",
        "severity": "medium",
        "action": "Check for vacuum leaks, dirty MAF sensor, or clogged fuel injectors.",
    },
    "P0420": {
        "description": "Catalyst System Efficiency Below Threshold (Bank 1)",
        "system": "Emissions",
        "severity": "medium",
        "action": "Catalytic converter may be failing. Have emissions system inspected.",
    },
}


def lookup(code: str) -> dict:
    return DTC_REGISTRY.get(code.upper(), {
        "description": "Unknown fault code",
        "system": "Unknown",
        "severity": "unknown",
        "action": "Have vehicle inspected by a technician.",
    })
```

- [ ] **Step 3: Create `backend/tests/__init__.py`** (empty file)

- [ ] **Step 4: Write the DTC lookup test in `backend/tests/test_can_simulator.py`**

```python
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

from app.can.dtc_codes import lookup


def test_lookup_known_code():
    result = lookup("P0301")
    assert result["description"] == "Cylinder 1 Misfire Detected"
    assert result["severity"] == "high"
    assert "spark plug" in result["action"]


def test_lookup_case_insensitive():
    result = lookup("p0562")
    assert result["description"] == "System Voltage Low"


def test_lookup_unknown_code():
    result = lookup("P9999")
    assert result["severity"] == "unknown"
    assert result["description"] == "Unknown fault code"
```

- [ ] **Step 5: Run tests**

```
cd backend
.venv\Scripts\python.exe -m pytest tests/test_can_simulator.py::test_lookup_known_code tests/test_can_simulator.py::test_lookup_case_insensitive tests/test_can_simulator.py::test_lookup_unknown_code -v
```

Expected: 3 PASSED

- [ ] **Step 6: Commit**

```
git add backend/app/can/__init__.py backend/app/can/dtc_codes.py backend/tests/__init__.py backend/tests/test_can_simulator.py
git commit -m "feat: add CAN DTC code registry with lookup"
```

---

## Task 2: CAN Bus Simulator State Machine

**Files:**
- Create: `backend/app/can/simulator.py`
- Modify: `backend/tests/test_can_simulator.py` (append simulator tests)

- [ ] **Step 1: Write failing simulator tests (append to `backend/tests/test_can_simulator.py`)**

```python
import time
from app.can.simulator import CANBusSimulator, SCENARIOS


def test_snapshot_has_required_keys():
    sim = CANBusSimulator()
    snap = sim.get_snapshot()
    required = {
        "rpm", "speed_kmh", "coolant_temp_c", "oil_temp_c",
        "battery_voltage_v", "throttle_pos_pct", "engine_load_pct",
        "mass_air_flow_gs", "short_term_fuel_trim_pct",
        "long_term_fuel_trim_pct", "o2_sensor_mv",
        "active_dtcs", "mil_on", "scenario", "uptime_seconds",
    }
    assert required.issubset(snap.keys())


def test_set_scenario_valid():
    sim = CANBusSimulator()
    assert sim.set_scenario("highway") is True
    assert sim.get_snapshot()["scenario"] == "highway"


def test_set_scenario_invalid():
    sim = CANBusSimulator()
    assert sim.set_scenario("warp_drive") is False


def test_inject_and_clear_fault():
    sim = CANBusSimulator()
    sim.inject_fault("P0420")
    snap = sim.get_snapshot()
    assert "P0420" in snap["active_dtcs"]
    assert snap["mil_on"] is True

    sim.clear_faults()
    snap = sim.get_snapshot()
    assert snap["active_dtcs"] == []
    assert snap["mil_on"] is False


def test_background_tick_increments_uptime():
    sim = CANBusSimulator()
    sim.start()
    time.sleep(2.5)
    sim.stop()
    assert sim.get_snapshot()["uptime_seconds"] >= 2


def test_overheating_scenario_sets_dtc():
    sim = CANBusSimulator()
    sim.set_scenario("overheating")
    # Force coolant above threshold
    with sim._lock:
        sim._state.coolant_temp_c = 110.0
        sim._tick()
    snap = sim.get_snapshot()
    assert "P0217" in snap["active_dtcs"]


def test_misfire_scenario_sets_dtc():
    sim = CANBusSimulator()
    sim.set_scenario("misfire")
    with sim._lock:
        sim._tick()
    snap = sim.get_snapshot()
    assert "P0301" in snap["active_dtcs"]


def test_battery_drain_scenario_sets_dtc():
    sim = CANBusSimulator()
    sim.set_scenario("battery_drain")
    with sim._lock:
        sim._state.battery_voltage_v = 11.5
        sim._tick()
    snap = sim.get_snapshot()
    assert "P0562" in snap["active_dtcs"]


def test_scenarios_list():
    assert "idle" in SCENARIOS
    assert "highway" in SCENARIOS
    assert "overheating" in SCENARIOS
    assert "misfire" in SCENARIOS
    assert "battery_drain" in SCENARIOS
```

- [ ] **Step 2: Run tests to confirm they fail**

```
cd backend
.venv\Scripts\python.exe -m pytest tests/test_can_simulator.py -k "not test_lookup" -v
```

Expected: ImportError or similar (module doesn't exist yet)

- [ ] **Step 3: Create `backend/app/can/simulator.py`**

```python
"""CAN Bus Simulator — software-only vehicle telemetry state machine.

Runs a background thread that updates signals every second according to
the active scenario. DTCs are automatically set/cleared as thresholds are
crossed.
"""
import random
import threading
import time
from dataclasses import dataclass, field

SCENARIOS = ["parked", "idle", "city", "highway", "overheating", "battery_drain", "misfire"]

_OVERHEAT_THRESHOLD_C = 108.0
_LOW_VOLTAGE_THRESHOLD_V = 11.8


@dataclass
class _CANState:
    rpm: int = 0
    throttle_pos_pct: float = 0.0
    engine_load_pct: float = 0.0
    intake_air_temp_c: float = 28.0
    mass_air_flow_gs: float = 0.0
    coolant_temp_c: float = 22.0
    oil_temp_c: float = 22.0
    battery_voltage_v: float = 12.6
    speed_kmh: float = 0.0
    short_term_fuel_trim_pct: float = 0.0
    long_term_fuel_trim_pct: float = 0.0
    o2_sensor_mv: float = 450.0
    active_dtcs: list = field(default_factory=list)
    mil_on: bool = False
    scenario: str = "idle"
    uptime_seconds: int = 0


class CANBusSimulator:
    def __init__(self) -> None:
        self._state = _CANState()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._running = False

    # --- public API ---

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True, name="can-bus-sim")
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def get_snapshot(self) -> dict:
        with self._lock:
            s = self._state
            return {
                "rpm": s.rpm,
                "speed_kmh": round(s.speed_kmh, 1),
                "coolant_temp_c": round(s.coolant_temp_c, 1),
                "oil_temp_c": round(s.oil_temp_c, 1),
                "battery_voltage_v": round(s.battery_voltage_v, 2),
                "throttle_pos_pct": round(s.throttle_pos_pct, 1),
                "engine_load_pct": round(s.engine_load_pct, 1),
                "intake_air_temp_c": round(s.intake_air_temp_c, 1),
                "mass_air_flow_gs": round(s.mass_air_flow_gs, 2),
                "short_term_fuel_trim_pct": round(s.short_term_fuel_trim_pct, 2),
                "long_term_fuel_trim_pct": round(s.long_term_fuel_trim_pct, 2),
                "o2_sensor_mv": round(s.o2_sensor_mv, 1),
                "active_dtcs": list(s.active_dtcs),
                "mil_on": s.mil_on,
                "scenario": s.scenario,
                "uptime_seconds": s.uptime_seconds,
            }

    def set_scenario(self, scenario: str) -> bool:
        if scenario not in SCENARIOS:
            return False
        with self._lock:
            self._state.scenario = scenario
            if scenario not in ("overheating", "misfire", "battery_drain"):
                self._clear_scenario_dtcs()
        return True

    def inject_fault(self, code: str) -> None:
        with self._lock:
            if code not in self._state.active_dtcs:
                self._state.active_dtcs.append(code)
                self._state.mil_on = True

    def clear_faults(self) -> None:
        with self._lock:
            self._state.active_dtcs.clear()
            self._state.mil_on = False

    # --- internal ---

    def _clear_scenario_dtcs(self) -> None:
        scenario_dtcs = {"P0217", "P0301", "P0562"}
        self._state.active_dtcs = [d for d in self._state.active_dtcs if d not in scenario_dtcs]
        if not self._state.active_dtcs:
            self._state.mil_on = False

    def _set_dtc(self, code: str) -> None:
        if code not in self._state.active_dtcs:
            self._state.active_dtcs.append(code)
            self._state.mil_on = True

    def _clear_dtc(self, code: str) -> None:
        if code in self._state.active_dtcs:
            self._state.active_dtcs.remove(code)
        if not self._state.active_dtcs:
            self._state.mil_on = False

    def _noise(self, value: float, sigma: float) -> float:
        return value + random.gauss(0, sigma)

    def _warmup(self, current: float, target: float, rate: float) -> float:
        if abs(current - target) < rate:
            return target + random.gauss(0, 0.1)
        direction = 1 if target > current else -1
        return current + direction * rate + random.gauss(0, 0.05)

    def _loop(self) -> None:
        while self._running:
            time.sleep(1.0)
            with self._lock:
                self._tick()

    def _tick(self) -> None:
        s = self._state
        s.uptime_seconds += 1
        scenario = s.scenario

        if scenario == "parked":
            s.rpm = 0
            s.speed_kmh = 0.0
            s.throttle_pos_pct = 0.0
            s.engine_load_pct = 0.0
            s.mass_air_flow_gs = 0.0
            s.battery_voltage_v = self._warmup(s.battery_voltage_v, 12.6, 0.02)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 22.0, 0.3)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 22.0, 0.2)

        elif scenario == "idle":
            s.rpm = int(self._noise(800, 20))
            s.speed_kmh = 0.0
            s.throttle_pos_pct = self._noise(5.0, 0.5)
            s.engine_load_pct = self._noise(10.0, 1.0)
            s.mass_air_flow_gs = self._noise(2.5, 0.1)
            s.battery_voltage_v = self._warmup(s.battery_voltage_v, 13.8, 0.05)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 90.0, 0.8)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 85.0, 0.5)
            s.o2_sensor_mv = self._noise(450, 50)

        elif scenario == "city":
            s.rpm = int(self._noise(1800, 200))
            s.speed_kmh = self._noise(35.0, 5.0)
            s.throttle_pos_pct = self._noise(30.0, 5.0)
            s.engine_load_pct = self._noise(40.0, 5.0)
            s.mass_air_flow_gs = self._noise(12.0, 1.0)
            s.battery_voltage_v = self._warmup(s.battery_voltage_v, 14.2, 0.05)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 92.0, 0.3)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 87.0, 0.2)
            s.o2_sensor_mv = self._noise(700, 100)

        elif scenario == "highway":
            s.rpm = int(self._noise(2800, 100))
            s.speed_kmh = self._noise(110.0, 5.0)
            s.throttle_pos_pct = self._noise(50.0, 3.0)
            s.engine_load_pct = self._noise(65.0, 3.0)
            s.mass_air_flow_gs = self._noise(22.0, 1.0)
            s.battery_voltage_v = self._warmup(s.battery_voltage_v, 14.4, 0.05)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 93.0, 0.2)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 90.0, 0.1)
            s.o2_sensor_mv = self._noise(800, 80)

        elif scenario == "overheating":
            s.rpm = int(self._noise(2000, 200))
            s.speed_kmh = self._noise(40.0, 5.0)
            s.throttle_pos_pct = self._noise(35.0, 3.0)
            s.engine_load_pct = self._noise(60.0, 5.0)
            s.mass_air_flow_gs = self._noise(14.0, 1.0)
            s.battery_voltage_v = self._warmup(s.battery_voltage_v, 14.0, 0.05)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 115.0, 0.5)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 110.0, 0.4)
            if s.coolant_temp_c >= _OVERHEAT_THRESHOLD_C:
                self._set_dtc("P0217")
            else:
                self._clear_dtc("P0217")

        elif scenario == "battery_drain":
            s.rpm = int(self._noise(800, 20))
            s.speed_kmh = 0.0
            s.throttle_pos_pct = self._noise(5.0, 0.5)
            s.engine_load_pct = self._noise(10.0, 1.0)
            s.mass_air_flow_gs = self._noise(2.5, 0.1)
            s.battery_voltage_v = max(10.5, s.battery_voltage_v - 0.02)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 90.0, 0.5)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 85.0, 0.3)
            if s.battery_voltage_v <= _LOW_VOLTAGE_THRESHOLD_V:
                self._set_dtc("P0562")
            else:
                self._clear_dtc("P0562")

        elif scenario == "misfire":
            s.rpm = int(self._noise(800, 150))
            s.speed_kmh = 0.0
            s.throttle_pos_pct = self._noise(5.0, 2.0)
            s.engine_load_pct = self._noise(15.0, 5.0)
            s.mass_air_flow_gs = self._noise(2.5, 0.5)
            s.battery_voltage_v = self._warmup(s.battery_voltage_v, 13.8, 0.05)
            s.coolant_temp_c = self._warmup(s.coolant_temp_c, 90.0, 0.5)
            s.oil_temp_c = self._warmup(s.oil_temp_c, 85.0, 0.3)
            self._set_dtc("P0301")

        # Clamp to realistic ranges
        s.coolant_temp_c = max(15.0, min(130.0, s.coolant_temp_c))
        s.oil_temp_c = max(15.0, min(130.0, s.oil_temp_c))
        s.battery_voltage_v = max(10.0, min(15.5, s.battery_voltage_v))
        s.throttle_pos_pct = max(0.0, min(100.0, s.throttle_pos_pct))
        s.engine_load_pct = max(0.0, min(100.0, s.engine_load_pct))
        s.speed_kmh = max(0.0, s.speed_kmh)
        s.o2_sensor_mv = max(0.0, min(1100.0, s.o2_sensor_mv))


_simulator = CANBusSimulator()


def get_simulator() -> CANBusSimulator:
    return _simulator
```

- [ ] **Step 4: Run simulator tests**

```
cd backend
.venv\Scripts\python.exe -m pytest tests/test_can_simulator.py -v
```

Expected: All 11 tests PASSED

- [ ] **Step 5: Commit**

```
git add backend/app/can/simulator.py backend/tests/test_can_simulator.py
git commit -m "feat: add CAN bus simulator state machine with scenarios and DTC auto-trigger"
```

---

## Task 3: CAN Tools

**Files:**
- Create: `backend/app/tools/can_tools.py`
- Modify: `backend/tests/test_can_simulator.py` (append tool tests)

- [ ] **Step 1: Append tool tests to `backend/tests/test_can_simulator.py`**

```python
from app.tools.can_tools import (
    get_live_telemetry,
    get_fault_codes,
    clear_fault_codes,
    inject_fault,
    set_scenario,
)
from app.can.simulator import get_simulator


def _fresh_sim():
    """Replace the module-level singleton with a clean instance for isolation."""
    import app.can.simulator as sim_mod
    import app.tools.can_tools as tools_mod
    fresh = CANBusSimulator()
    sim_mod._simulator = fresh
    return fresh


def test_get_live_telemetry_all():
    result = get_live_telemetry({})
    assert result["success"] is True
    assert "RPM" in result["message"]
    state = result["state"]
    assert "telemetry" in state
    assert "engine" in state["telemetry"]
    assert "temperature" in state["telemetry"]


def test_get_live_telemetry_engine_only():
    result = get_live_telemetry({"metric": "engine"})
    assert result["success"] is True
    assert "engine" in result["state"]["telemetry"]
    assert "temperature" not in result["state"]["telemetry"]


def test_get_fault_codes_none():
    _fresh_sim()
    result = get_fault_codes({})
    assert result["success"] is True
    assert result["state"]["active_dtcs"] == []
    assert "No active" in result["message"]


def test_inject_and_get_fault():
    fresh = _fresh_sim()
    inject_fault({"code": "P0301"})
    result = get_fault_codes({})
    assert result["success"] is True
    codes = [d["code"] for d in result["state"]["active_dtcs"]]
    assert "P0301" in codes
    assert result["state"]["mil_on"] is True


def test_clear_fault_codes():
    fresh = _fresh_sim()
    fresh.inject_fault("P0301")
    result = clear_fault_codes({})
    assert result["success"] is True
    assert result["state"]["active_dtcs"] == []
    assert result["state"]["mil_on"] is False


def test_inject_fault_missing_code():
    result = inject_fault({})
    assert result["success"] is False


def test_set_scenario_valid():
    result = set_scenario({"scenario": "highway"})
    assert result["success"] is True
    assert result["state"]["scenario"] == "highway"


def test_set_scenario_invalid():
    result = set_scenario({"scenario": "warp_drive"})
    assert result["success"] is False
```

- [ ] **Step 2: Run to confirm failure**

```
cd backend
.venv\Scripts\python.exe -m pytest tests/test_can_simulator.py -k "telemetry or fault or scenario" -v
```

Expected: ImportError (can_tools doesn't exist yet)

- [ ] **Step 3: Create `backend/app/tools/can_tools.py`**

```python
"""CAN bus diagnostic tools — read live telemetry and manage fault codes."""
from app.can.dtc_codes import lookup
from app.can.simulator import SCENARIOS, get_simulator


def get_live_telemetry(args: dict) -> dict:
    snap = get_simulator().get_snapshot()
    metric = args.get("metric", "all")

    groups = {
        "engine": {
            "rpm": snap["rpm"],
            "throttle_pos_pct": snap["throttle_pos_pct"],
            "engine_load_pct": snap["engine_load_pct"],
            "mass_air_flow_gs": snap["mass_air_flow_gs"],
            "intake_air_temp_c": snap["intake_air_temp_c"],
        },
        "temperature": {
            "coolant_temp_c": snap["coolant_temp_c"],
            "oil_temp_c": snap["oil_temp_c"],
        },
        "electrical": {
            "battery_voltage_v": snap["battery_voltage_v"],
        },
        "motion": {
            "speed_kmh": snap["speed_kmh"],
        },
        "fuel": {
            "short_term_fuel_trim_pct": snap["short_term_fuel_trim_pct"],
            "long_term_fuel_trim_pct": snap["long_term_fuel_trim_pct"],
            "o2_sensor_mv": snap["o2_sensor_mv"],
        },
    }

    data = {metric: groups[metric]} if metric in groups else groups
    lines = [
        f"RPM {snap['rpm']}, speed {snap['speed_kmh']} km/h",
        f"coolant {snap['coolant_temp_c']}C, oil {snap['oil_temp_c']}C",
        f"battery {snap['battery_voltage_v']}V",
        f"engine load {snap['engine_load_pct']}%",
        f"scenario: {snap['scenario']}",
    ]
    return {
        "success": True,
        "message": "; ".join(lines),
        "state": {"telemetry": data, "mil_on": snap["mil_on"]},
    }


def get_fault_codes(args: dict) -> dict:
    snap = get_simulator().get_snapshot()
    dtcs = snap["active_dtcs"]
    if not dtcs:
        return {
            "success": True,
            "message": "No active fault codes. MIL (check engine light) is off.",
            "state": {"active_dtcs": [], "mil_on": False},
        }
    enriched = [{"code": c, **lookup(c)} for c in dtcs]
    descriptions = "; ".join(
        f"{e['code']} ({e['description']}, {e['severity']})" for e in enriched
    )
    return {
        "success": True,
        "message": f"{len(dtcs)} active fault code(s): {descriptions}",
        "state": {"active_dtcs": enriched, "mil_on": snap["mil_on"]},
    }


def clear_fault_codes(args: dict) -> dict:
    get_simulator().clear_faults()
    return {
        "success": True,
        "message": "All fault codes cleared. MIL (check engine light) is now off.",
        "state": {"active_dtcs": [], "mil_on": False},
    }


def inject_fault(args: dict) -> dict:
    code = args.get("code", "").upper()
    if not code:
        return {"success": False, "message": "No fault code provided."}
    get_simulator().inject_fault(code)
    info = lookup(code)
    return {
        "success": True,
        "message": f"Fault {code} ({info['description']}) injected. MIL is now on.",
        "state": {"injected": code, "mil_on": True},
    }


def set_scenario(args: dict) -> dict:
    scenario = args.get("scenario", "")
    if not get_simulator().set_scenario(scenario):
        return {
            "success": False,
            "message": f"Unknown scenario '{scenario}'. Valid: {', '.join(SCENARIOS)}",
        }
    return {
        "success": True,
        "message": f"CAN scenario set to '{scenario}'.",
        "state": {"scenario": scenario},
    }
```

- [ ] **Step 4: Run all tests**

```
cd backend
.venv\Scripts\python.exe -m pytest tests/test_can_simulator.py -v
```

Expected: All 19 tests PASSED

- [ ] **Step 5: Commit**

```
git add backend/app/tools/can_tools.py backend/tests/test_can_simulator.py
git commit -m "feat: add CAN diagnostic tools (telemetry, fault codes, scenarios)"
```

---

## Task 4: Wire Tools into the Registry

**Files:**
- Modify: `backend/app/tools/registry.py`

- [ ] **Step 1: Open `backend/app/tools/registry.py` and add the 5 new imports and entries**

At the top of the file, add after the existing imports:

```python
from app.tools.can_tools import (
    clear_fault_codes,
    get_fault_codes,
    get_live_telemetry,
    inject_fault,
    set_scenario,
)
```

Add these 5 entries to the `TOOLS` dict (after the `"emergency"` entry):

```python
    "get_live_telemetry": {
        "fn": get_live_telemetry,
        "description": "Read live CAN bus telemetry: RPM, speed, coolant temp, oil temp, battery voltage, engine load, fuel trim.",
        "parameters": {
            "metric": "all | engine | temperature | electrical | motion | fuel",
        },
    },
    "get_fault_codes": {
        "fn": get_fault_codes,
        "description": "Read active OBD-II fault codes (DTCs) and check engine light status.",
        "parameters": {},
    },
    "clear_fault_codes": {
        "fn": clear_fault_codes,
        "description": "Clear all active fault codes and turn off the check engine light (MIL).",
        "parameters": {},
    },
    "inject_fault": {
        "fn": inject_fault,
        "description": "Inject a specific OBD-II fault code for demo or testing purposes.",
        "parameters": {"code": "DTC code string, e.g. P0301"},
    },
    "set_scenario": {
        "fn": set_scenario,
        "description": "Change the CAN bus driving scenario: parked | idle | city | highway | overheating | battery_drain | misfire",
        "parameters": {"scenario": "parked | idle | city | highway | overheating | battery_drain | misfire"},
    },
```

- [ ] **Step 2: Verify the registry loads without error**

```
cd backend
.venv\Scripts\python.exe -c "from app.tools.registry import TOOLS, tool_catalog; print([t['name'] for t in tool_catalog()])"
```

Expected output includes: `get_live_telemetry`, `get_fault_codes`, `clear_fault_codes`, `inject_fault`, `set_scenario`

- [ ] **Step 3: Commit**

```
git add backend/app/tools/registry.py
git commit -m "feat: register 5 CAN bus tools in tool registry"
```

---

## Task 5: Add `can_diagnostics` Intent

**Files:**
- Modify: `backend/app/services/intent.py`
- Modify: `backend/app/agents/commander.py`

- [ ] **Step 1: Add `can_diagnostics` to the `INTENTS` list in `backend/app/services/intent.py`**

In the `INTENTS` list, add `"can_diagnostics"` after `"vehicle_status"`:

```python
INTENTS = [
    "climate_control",
    "window_control",
    "sunroof_control",
    "music_control",
    "navigation",
    "vehicle_status",
    "can_diagnostics",       # <-- add this
    "emergency",
    "knowledge_query",
    "preference_statement",
    "confirmation",
    "general_chat",
]
```

- [ ] **Step 2: Add the `can_diagnostics` rule to `_RULES` in `backend/app/services/intent.py`**

Add this rule after the `("vehicle_status", ...)` rule that checks for "my|current|the car's":

```python
    ("can_diagnostics", r"\b(fault code|dtc|obd|check engine|mil\b|p0\d{3}|"
                        r"rpm|coolant temp\w*|oil temp\w*|battery voltage|"
                        r"engine load|mass air|throttle pos\w*|live data|"
                        r"diagnostic|inject fault|clear (fault|dtc|code)|"
                        r"set scenario|driving scenario)\b"),
```

- [ ] **Step 3: Add `can_diagnostics` routing in `backend/app/agents/commander.py`**

In the `_ROUTES` dict, add after `"vehicle_status"`:

```python
    "can_diagnostics": "VehicleControlAgent",
```

In the `needs_tool` set inside the `analyze` function, add `"can_diagnostics"`:

```python
        "needs_tool": intent in (
            "climate_control", "window_control", "sunroof_control",
            "music_control", "navigation", "vehicle_status", "emergency",
            "can_diagnostics",
        ),
```

- [ ] **Step 4: Verify intent detection works**

```
cd backend
.venv\Scripts\python.exe -c "
from app.services.intent import detect_intent
tests = [
    'what are my fault codes',
    'is there a check engine light on',
    'what is my RPM right now',
    'show me live engine data',
    'clear all DTCs',
    'set scenario to overheating',
    'what is my coolant temperature',
]
for t in tests:
    intent, method = detect_intent(t)
    print(f'{method:5s} | {intent:20s} | {t}')
"
```

Expected: All print `can_diagnostics` as intent

- [ ] **Step 5: Commit**

```
git add backend/app/services/intent.py backend/app/agents/commander.py
git commit -m "feat: add can_diagnostics intent with keyword rules and commander routing"
```

---

## Task 6: API Endpoints for Dashboard

**Files:**
- Modify: `backend/app/api/routes.py`

- [ ] **Step 1: Add 3 CAN endpoints to `backend/app/api/routes.py`**

Add these imports at the top of the file after existing imports:

```python
from app.can.simulator import SCENARIOS, get_simulator
```

Add these route handlers at the end of the file (before any blank trailing lines):

```python
# -------------------------------------------------------------------- CAN bus
class CANScenarioRequest(BaseModel):
    scenario: str


class CANFaultRequest(BaseModel):
    code: str


@router.get("/can/status")
def can_status():
    """Live CAN bus telemetry snapshot — poll this for the dashboard gauge panel."""
    return {"can": get_simulator().get_snapshot()}


@router.post("/can/scenario")
def can_scenario(req: CANScenarioRequest):
    if req.scenario not in SCENARIOS:
        raise HTTPException(400, f"Unknown scenario. Valid: {SCENARIOS}")
    get_simulator().set_scenario(req.scenario)
    return {"scenario": req.scenario, "can": get_simulator().get_snapshot()}


@router.post("/can/fault")
def can_fault(req: CANFaultRequest):
    get_simulator().inject_fault(req.code.upper())
    return {"injected": req.code.upper(), "can": get_simulator().get_snapshot()}
```

- [ ] **Step 2: Test the endpoints against the running server**

(Backend must be running from Task startup. If not: `cd backend && .venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000`)

```
curl http://localhost:8000/can/status
curl -X POST http://localhost:8000/can/scenario -H "Content-Type: application/json" -d "{\"scenario\": \"highway\"}"
curl -X POST http://localhost:8000/can/fault -H "Content-Type: application/json" -d "{\"code\": \"P0301\"}"
curl http://localhost:8000/can/status
```

Expected:
- `/can/status` returns JSON with `rpm`, `coolant_temp_c`, `active_dtcs`, etc.
- `/can/scenario` returns `{"scenario": "highway", "can": {...}}`
- `/can/fault` returns snapshot with `"P0301"` in `active_dtcs`
- Second `/can/status` shows `"mil_on": true`

- [ ] **Step 3: Commit**

```
git add backend/app/api/routes.py
git commit -m "feat: add /can/status, /can/scenario, /can/fault API endpoints"
```

---

## Task 7: Start Simulator on FastAPI Startup

**Files:**
- Modify: `backend/app/main.py`

- [ ] **Step 1: Edit `backend/app/main.py` to start/stop the simulator**

Add import after existing imports:

```python
from app.can.simulator import get_simulator
```

In the `startup()` function, add one line at the end:

```python
@app.on_event("startup")
def startup() -> None:
    database.init_db()
    vehicle.ensure_defaults()
    chunks = ingest_knowledge_base()
    get_simulator().start()                          # <-- add this line
    logger.info("Startup complete. Knowledge base: %d chunks. Model: %s",
                chunks, settings.ollama_model)
```

Add a shutdown handler after the startup function:

```python
@app.on_event("shutdown")
def shutdown() -> None:
    get_simulator().stop()
```

- [ ] **Step 2: Restart the server and verify the simulator starts**

Stop the running server (Ctrl+C or kill the process), then:

```
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Wait 3 seconds, then:

```
curl http://localhost:8000/can/status
```

Expected: JSON response with `"uptime_seconds": 2` or higher (increasing each second)

- [ ] **Step 3: Verify live data changes over time**

```
curl http://localhost:8000/can/status
# wait 5 seconds
curl http://localhost:8000/can/status
```

Expected: `uptime_seconds` is 5 higher; `rpm`, `coolant_temp_c` values differ slightly (noise)

- [ ] **Step 4: Commit**

```
git add backend/app/main.py
git commit -m "feat: auto-start CAN bus simulator on FastAPI startup"
```

---

## Task 8: End-to-End Agent Chat Test

This task verifies the full pipeline: user asks a CAN question → intent → tool → response.

- [ ] **Step 1: Make sure server is running with simulator active**

```
curl http://localhost:8000/health
curl http://localhost:8000/can/status
```

Both should return 200 with data.

- [ ] **Step 2: Test live telemetry query via chat**

```
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"What is my RPM right now?\", \"session_id\": \"test1\"}"
```

Expected: Response JSON contains a `response` string mentioning RPM with a numeric value. `explain.intent` should be `"can_diagnostics"`.

- [ ] **Step 3: Test fault code query**

```
curl -X POST http://localhost:8000/can/fault \
  -H "Content-Type: application/json" \
  -d "{\"code\": \"P0301\"}"

curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"Do I have any fault codes?\", \"session_id\": \"test2\"}"
```

Expected: Response mentions `P0301`, cylinder 1 misfire, and includes advice about spark plugs.

- [ ] **Step 4: Test combined RAG + CAN (overheating scenario)**

```
curl -X POST http://localhost:8000/can/scenario \
  -H "Content-Type: application/json" \
  -d "{\"scenario\": \"overheating\"}"

# Wait 30 seconds for temp to rise above 108C, then:
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -d "{\"message\": \"My check engine light is on and I think the car is overheating. What should I do?\", \"session_id\": \"test3\"}"
```

Expected: Response mentions overheating, references coolant temperature, and provides actionable advice from knowledge base + live DTC data.

- [ ] **Step 5: Reset scenario for clean state**

```
curl -X POST http://localhost:8000/can/scenario \
  -H "Content-Type: application/json" \
  -d "{\"scenario\": \"idle\"}"
```

- [ ] **Step 6: Final commit**

```
git add .
git commit -m "test: verify end-to-end CAN diagnostics through chat pipeline"
```

---

## Self-Review

**Spec coverage check:**

| Requirement | Task |
|---|---|
| Background state machine with scenarios | Task 2 |
| Auto-trigger DTCs at thresholds | Task 2 |
| `get_live_telemetry` tool | Task 3 |
| `get_fault_codes` tool | Task 3 |
| `clear_fault_codes` tool | Task 3 |
| `inject_fault` tool | Task 3 |
| `set_scenario` tool | Task 3 |
| Tools in registry | Task 4 |
| `can_diagnostics` intent + rules | Task 5 |
| Commander routing | Task 5 |
| API endpoints for dashboard | Task 6 |
| Simulator starts on app startup | Task 7 |
| End-to-end agent verification | Task 8 |

**No placeholders found.** All code blocks are complete and self-contained.

**Type consistency:** `get_simulator()` returns `CANBusSimulator` consistently across Tasks 2, 3, 4, 6, 7. `get_snapshot()` returns `dict` used identically in tools and API routes.
