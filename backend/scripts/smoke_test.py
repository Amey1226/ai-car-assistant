"""End-to-end smoke test of the deterministic core (no Ollama required —
every LLM call falls back gracefully).

Usage (from backend/):  python -m scripts.smoke_test
"""
import sys

from app.db import database
from app.services import vehicle


def check(name: str, condition: bool, detail: str = "") -> bool:
    print(f"  {'PASS' if condition else 'FAIL'}  {name}" + (f"  [{detail}]" if detail and not condition else ""))
    return condition


def main() -> int:
    database.init_db()
    vehicle.ensure_defaults()
    ok = True

    # ---------------------------------------------------------- intent rules
    from app.services.intent import _RULES  # noqa: F401  (import sanity)
    import re
    def rule_intent(text):
        for intent, pattern in _RULES:
            if re.search(pattern, text.lower()):
                return intent
        return "general_chat"

    print("Intent rules:")
    cases = {
        "It's really hot in here": "climate_control",
        "It is hot outside": "climate_control",
        "Open the windows": "window_control",
        "How do I reset a window?": "knowledge_query",
        "What does the TPMS warning light mean?": "knowledge_query",
        "Play some jazz": "music_control",
        "I prefer the cabin at 21 degrees": "preference_statement",
        "Take me to the airport": "navigation",
        "What's my tire pressure?": "vehicle_status",
        "There's been an accident, help me": "emergency",
    }
    for text, expected in cases.items():
        got = rule_intent(text)
        ok &= check(f"{text!r} -> {expected}", got == expected, f"got {got}")

    # ----------------------------------------------------------- planning
    print("Reasoning planner:")
    from app.agents.reasoning_agent import plan_actions
    plan, _ = plan_actions("It's really hot in here", "climate_control", "driver_1")
    ok &= check("hot -> climate plan with set_temperature",
                any(s["args"].get("action") == "set_temperature" for s in plan))
    plan, _ = plan_actions("Open the windows", "window_control", "driver_1")
    ok &= check("open windows plan", plan[0] == {"tool": "window_control",
                "args": {"action": "open", "position": "all"}}, str(plan))
    vehicle.update_state({"ac_on": True})
    plan, _ = plan_actions("Open the windows", "window_control", "driver_1")
    ok &= check("open windows while AC on -> AC turned off",
                any(s["tool"] == "climate_control" and s["args"]["action"] == "off"
                    for s in plan), str(plan))

    # ------------------------------------------------------------- safety
    print("Safety agent:")
    from app.agents.safety_agent import review_plan
    vehicle.update_state({"environment": {"weather": "rain", "outside_temp_c": 20}})
    verdict = review_plan([{"tool": "window_control", "args": {"action": "open", "position": "all"}}])
    ok &= check("open windows in rain -> confirm", verdict["verdict"] == "confirm", str(verdict))
    verdict = review_plan([{"tool": "emergency", "args": {"action": "assistance"}}])
    ok &= check("emergency always allowed", verdict["verdict"] == "allow")
    vehicle.update_state({"environment": {"weather": "clear", "outside_temp_c": 31}})

    # ------------------------------------------------------------ tools
    print("Tools:")
    from app.tools.registry import execute_tool
    result = execute_tool("climate_control", {"action": "set_temperature", "temperature": 22}, "driver_1")
    ok &= check("set temperature 22", result["success"])
    result = execute_tool("climate_control", {"action": "set_temperature", "temperature": 99}, "driver_1")
    ok &= check("temperature 99 rejected", not result["success"])

    # --------------------------------------------------- RAG + hybrid search
    print("Hybrid retrieval (downloads BGE model on first run):")
    from app.rag.ingest import ingest_knowledge_base
    count = ingest_knowledge_base()
    ok &= check(f"knowledge base ingested ({count} chunks)", count > 10)
    from app.rag.hybrid import get_retriever
    docs = get_retriever().search("TPMS warning light meaning")
    ok &= check("TPMS query retrieves troubleshooting doc",
                any(d["source"] == "troubleshooting.md" for d in docs),
                str([d["source"] for d in docs]))
    ok &= check("results carry RRF metadata",
                all("rrf_score" in d and "found_by" in d for d in docs))

    # ------------------------------------------------------ long-term memory
    print("Long-term memory:")
    from app.memory import long_term
    long_term.add_memory("driver_1", "Driver's preferred cabin temperature is 21C.", "preference")
    memories = long_term.search_memories("driver_1", "what temperature do I like?")
    ok &= check("memory recalled semantically",
                any("21C" in m["text"] for m in memories), str(memories))

    # ----------------------------------------------- full graph (no Ollama)
    print("Full LangGraph run (LLM falls back if Ollama is offline):")
    from app.graph.workflow import run_chat
    result = run_chat("driver_1", "smoke_session", "It's really hot in here")
    ok &= check("graph produced a response", bool(result["response"]))
    ok &= check("explainability trace present", len(result["explain"]["trace"]) >= 5)
    ok &= check("tools executed", len(result["explain"]["tool_results"]) >= 1)

    vehicle.update_state({"environment": {"weather": "rain", "outside_temp_c": 20}})
    result = run_chat("driver_1", "smoke_session", "Open the windows")
    ok &= check("rain -> confirmation question",
                result["explain"]["safety"]["verdict"] == "confirm", str(result["explain"]["safety"]))
    result = run_chat("driver_1", "smoke_session", "yes, go ahead")
    ok &= check("confirmation resumes parked plan",
                any(t["tool"] == "window_control" for t in result["explain"]["tool_results"]),
                str(result["explain"]["tool_results"]))
    vehicle.update_state({"environment": {"weather": "clear", "outside_temp_c": 31}})

    print("\n" + ("ALL CHECKS PASSED" if ok else "SOME CHECKS FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
