"""Vehicle Control Agent: executes a safety-approved plan through the
tool registry, in order, collecting per-step results."""
from app.tools.registry import execute_tool

AGENT_NAME = "VehicleControlAgent"


def execute_plan(plan: list[dict], user_id: str) -> list[dict]:
    results = []
    for step in plan:
        result = execute_tool(step["tool"], step["args"], user_id)
        results.append({"tool": step["tool"], "args": step["args"], "result": result})
        if not result.get("success"):
            break  # don't continue a multi-step plan after a failure
    return results
