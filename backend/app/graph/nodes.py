"""LangGraph nodes. Each node delegates to a specialized agent and appends
a trace entry, so the full decision path is observable per request.

Pipeline:
  commander -> memory_recall -> [retrieve?] -> reasoning -> [safety -> tools?]
            -> respond -> reflect -> memory_update
"""
import threading

from app.agents import (
    commander,
    memory_agent,
    reasoning_agent,
    reflection_agent,
    retrieval_agent,
    safety_agent,
    session_store,
    vehicle_agent,
)
from app.db import database
from app.graph.state import AssistantState
from app.llm.client import generate
from app.memory import short_term
from app.services import vehicle
from app.services.intent import _TOOL_INTENTS
from app.services.sentiment import TONE_GUIDANCE


def _trace(agent: str, action: str, detail) -> dict:
    return {"agent": agent, "action": action, "detail": detail}


# ------------------------------------------------------------- 1. commander
def commander_node(state: AssistantState) -> dict:
    analysis = commander.analyze(state["user_input"], state["session_id"])
    history = short_term.get_history(state["session_id"])
    database.log_agent(state["session_id"], commander.AGENT_NAME, "route",
                       f"intent={analysis['intent']} -> {analysis['selected_agent']}")
    return {
        **analysis,
        "history": history,
        "trace": [_trace(commander.AGENT_NAME, "intent_detection", {
            "intent": analysis["intent"],
            "method": analysis["intent_method"],
            "sentiment": analysis["sentiment"],
            "routed_to": analysis["selected_agent"],
        })],
    }


# ---------------------------------------------------------- 2. memory recall
def memory_recall_node(state: AssistantState) -> dict:
    memories = memory_agent.recall(state["user_id"], state["user_input"])
    return {
        "memories": memories,
        "trace": [_trace(memory_agent.AGENT_NAME, "memory_retrieval",
                         {"query": state["user_input"], "memories": memories})],
    }


# -------------------------------------------------------------- 3. retrieval
def retrieval_node(state: AssistantState) -> dict:
    query = retrieval_agent.rewrite_query(state["user_input"], state.get("history", []))
    documents = retrieval_agent.retrieve(query)
    return {
        "rewritten_query": query,
        "documents": documents,
        "trace": [_trace(retrieval_agent.AGENT_NAME, "hybrid_search", {
            "original_query": state["user_input"],
            "rewritten_query": query,
            "documents": [
                {"source": d["source"], "rrf_score": d["rrf_score"],
                 "found_by": d["found_by"], "preview": d["text"][:160]}
                for d in documents
            ],
        })],
    }


# -------------------------------------------------------------- 4. reasoning
def reasoning_node(state: AssistantState) -> dict:
    session_id = state["session_id"]

    # Confirmation turns resume or cancel a plan parked by the Safety Agent.
    if state.get("confirmation") == "approved":
        pending = session_store.pop_pending(session_id)
        if pending:
            return {
                "plan": pending["plan"],
                "reasoning": "Driver confirmed the previously held action.",
                "safety": {"verdict": "allow", "reason": "Driver explicitly confirmed."},
                "trace": [_trace(reasoning_agent.AGENT_NAME, "resume_pending_plan",
                                 {"plan": pending["plan"]})],
            }
    if state.get("confirmation") == "rejected":
        session_store.pop_pending(session_id)
        return {
            "plan": [],
            "reasoning": "Driver cancelled the pending action.",
            "response": "Okay, I've cancelled that — nothing was changed.",
            "trace": [_trace(reasoning_agent.AGENT_NAME, "cancel_pending_plan", {})],
        }

    if not state.get("needs_tool"):
        return {"plan": [],
                "reasoning": "Informational turn — no vehicle action planned.",
                "trace": [_trace(reasoning_agent.AGENT_NAME, "plan", {"plan": []})]}

    # Multi-intent: plan for every tool-intent and merge into one flat list.
    tool_intents = [i for i in (state.get("intents") or [state.get("intent")])
                    if i in _TOOL_INTENTS]
    merged_plan: list[dict] = []
    merged_rationale: list[str] = []
    for i in tool_intents:
        plan, rationale = reasoning_agent.plan_actions(
            state["user_input"], i, state["user_id"]
        )
        merged_plan.extend(plan)
        merged_rationale.append(rationale)

    return {
        "plan": merged_plan,
        "reasoning": " | ".join(merged_rationale),
        "trace": [_trace(reasoning_agent.AGENT_NAME, "plan",
                         {"intents": tool_intents, "plan": merged_plan,
                          "rationale": " | ".join(merged_rationale)})],
    }


# ----------------------------------------------------------------- 5. safety
def safety_node(state: AssistantState) -> dict:
    # Already approved via confirmation flow.
    if state.get("safety", {}).get("verdict") == "allow":
        return {"trace": [_trace(safety_agent.AGENT_NAME, "review",
                                 {"verdict": "allow", "reason": "pre-approved"})]}

    verdict = safety_agent.review_plan(state.get("plan", []))
    updates: dict = {"safety": verdict,
                     "trace": [_trace(safety_agent.AGENT_NAME, "review", verdict)]}
    if verdict["verdict"] == "confirm":
        session_store.set_pending(state["session_id"], state["plan"], verdict["reason"])
        updates["response"] = verdict["question"]
    elif verdict["verdict"] == "block":
        updates["response"] = f"I can't do that right now: {verdict['reason']}"
    return updates


# ------------------------------------------------------------------ 6. tools
def tool_execution_node(state: AssistantState) -> dict:
    results = vehicle_agent.execute_plan(state["plan"], state["user_id"])
    learned = []
    for step in results:
        if step["result"].get("success"):
            learned += memory_agent.learn_from_tool_use(
                state["user_id"], step["tool"], step["args"]
            )
    return {
        "tool_results": results,
        "learned": learned,
        "trace": [_trace(vehicle_agent.AGENT_NAME, "execute_tools",
                         {"results": results, "learned_preferences": learned})],
    }


# --------------------------------------------------------------- 7. respond
_RESPONSE_SYSTEM = (
    "You are an in-car voice assistant for a smart car. "
    "You can: control AC/climate, windows, sunroof, and music; set navigation routes; "
    "report live vehicle status (fuel, battery, tires, engine); and answer questions "
    "from the owner's manual. "
    "If the driver asks about anything unrelated to the car or driving, respond exactly: "
    "'That's outside my expertise — I'm focused on your vehicle.' "
    "Answer in 1-3 short sentences. Never invent vehicle data. {tone}"
)

_CHAT_FALLBACKS: dict[str, str] = {
    "knowledge_query": (
        "I couldn't find that in the vehicle manual. "
        "Try asking about maintenance schedules, warning lights, or specific vehicle features."
    ),
    "preference_statement": "Got it, I'll keep that preference in mind for future trips.",
    "general_chat": (
        "I'm focused on your car — ask me about climate control, windows, "
        "music, navigation, or your vehicle status."
    ),
}
_DEFAULT_CHAT_FALLBACK = (
    "I'm here to help with your car — climate, windows, music, navigation, or vehicle questions."
)


def _grounded(candidate: str, factual: str) -> bool:
    """Accept the SLM's rephrasing only if it actually talks about what
    happened. TinyLlama sometimes emits meta-text ('Thank you for
    confirming...'); a simple keyword-overlap gate catches that and we fall
    back to the deterministic confirmation instead."""
    keywords = {w.lower().strip(".,:;!?") for w in factual.split() if len(w) > 4}
    if not keywords or len(candidate) > 400:
        return len(candidate) <= 400
    text = candidate.lower()
    return any(k in text for k in keywords)


def response_node(state: AssistantState) -> dict:
    # Safety confirm/block already produced the exact response to send.
    if state.get("response"):
        return {"trace": [_trace("ResponseGenerator", "generate",
                                 {"mode": "safety_message"})]}

    sentiment = state.get("sentiment", "neutral")
    tone = TONE_GUIDANCE.get(sentiment, TONE_GUIDANCE["neutral"])
    tool_results = state.get("tool_results", [])

    if tool_results:
        # Use the deterministic tool message directly — SLM rephrasing of
        # action confirmations causes hallucination (e.g. "opened" vs "closed").
        factual = " ".join(r["result"].get("message", "") for r in tool_results)
        response = factual
        mode = "tool_confirmation"
    elif state.get("documents"):
        context = "\n\n".join(f"[{d['source']}] {d['text']}" for d in state["documents"])
        memories = "\n".join(m["text"] for m in state.get("memories", []))
        prompt = (f"Manual excerpts:\n{context}\n\n"
                  + (f"Known driver facts:\n{memories}\n\n" if memories else "")
                  + f"Driver's question: {state.get('rewritten_query', state['user_input'])}")
        top = state["documents"][0]
        fallback = (f"From {top['source']}: {top['text'][:350]}")
        response = generate(_RESPONSE_SYSTEM.format(tone=tone), prompt, fallback=fallback)
        # Small models tend to echo the whole context back, often garbling
        # facts on the way. A verbose answer is a strong garbling signal —
        # the verbatim manual excerpt is safer and always accurate.
        if len(response) > 600:
            response = fallback
        mode = "rag_answer"
    else:
        memories = "\n".join(m["text"] for m in state.get("memories", []))
        history = short_term.format_history(state.get("history", []))
        intent = state.get("intent", "general_chat")
        prompt = (
            (f"Known driver facts:\n{memories}\n\n" if memories else "")
            + f"Recent conversation:\n{history}\n\n"
            + f"Driver intent: {intent}\n"
            + f"Driver says: {state['user_input']}"
        )
        fallback = _CHAT_FALLBACKS.get(intent, _DEFAULT_CHAT_FALLBACK)
        response = generate(_RESPONSE_SYSTEM.format(tone=tone), prompt, fallback=fallback)
        if len(response) > 400:
            response = fallback
        mode = "chat"

    return {"response": response.strip(),
            "trace": [_trace("ResponseGenerator", "generate",
                             {"mode": mode, "tone": sentiment})]}


# --------------------------------------------------------------- 8. reflect
def reflection_node(state: AssistantState) -> dict:
    response, notes = reflection_agent.review_response(
        state.get("response", ""),
        state.get("tool_results", []),
        state.get("safety", {}).get("verdict", "allow"),
    )
    return {"response": response,
            "reflection_notes": notes,
            "trace": [_trace(reflection_agent.AGENT_NAME, "review", {"notes": notes})]}


# --------------------------------------------------------- 9. memory update
def memory_update_node(state: AssistantState) -> dict:
    user_id, session_id = state["user_id"], state["session_id"]
    # Save messages synchronously — next turn's history reads from SQLite.
    database.save_message(user_id, session_id, "user", state["user_input"])
    database.save_message(user_id, session_id, "assistant", state.get("response", ""))

    # Preference learning and summarization write to Chroma and are not
    # needed by the current response — run them in the background.
    def _learn():
        memory_agent.learn_from_message(user_id, state["user_input"])
        memory_agent.maybe_summarize(user_id, session_id)

    threading.Thread(target=_learn, daemon=True).start()

    return {"learned": state.get("learned") or [],
            "trace": [_trace(memory_agent.AGENT_NAME, "memory_update",
                             {"stored_preferences": "async"})]}
