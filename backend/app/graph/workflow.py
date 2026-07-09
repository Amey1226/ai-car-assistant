"""LangGraph workflow assembly.

                            ┌─────────────┐
                            │  commander  │  intent + sentiment + routing
                            └──────┬──────┘
                            ┌──────▼──────┐
                            │memory_recall│  long-term memories (Chroma)
                            └──────┬──────┘
                  knowledge_query? │
                   ┌───────────────┴───────────────┐
            ┌──────▼──────┐                 ┌──────▼──────┐
            │  retrieve   │ hybrid RAG      │  reasoning  │ action plan
            └──────┬──────┘                 └──────┬──────┘
                   └───────────────►───────────────┤
                                       plan? ┌─────▼─────┐
                              ┌──────────────│  safety   │
                       ┌──────▼──────┐       └─────┬─────┘
                       │ tools       │  allow      │ confirm/block/no-plan
                       └──────┬──────┘             │
                              └───────►┌───────────▼─┐
                                       │   respond   │
                                       └──────┬──────┘
                                       ┌──────▼──────┐
                                       │   reflect   │
                                       └──────┬──────┘
                                       ┌──────▼──────┐
                                       │memory_update│
                                       └─────────────┘
"""
from langgraph.graph import END, StateGraph

from app.agents import session_store
from app.graph import nodes
from app.graph.state import AssistantState


def _after_commander(state: AssistantState) -> str:
    # Pure tool intents (AC, windows, music, etc.) use deterministic planning —
    # retrieved memories never change the plan, so skip the Chroma search.
    if state.get("needs_tool") and not state.get("needs_retrieval"):
        return "reasoning"
    return "memory_recall"


def _after_memory(state: AssistantState) -> str:
    return "retrieve" if state.get("needs_retrieval") else "reasoning"


def _after_reasoning(state: AssistantState) -> str:
    return "safety" if state.get("plan") else "respond"


def _after_safety(state: AssistantState) -> str:
    return "tools" if state.get("safety", {}).get("verdict") == "allow" else "respond"


def build_workflow():
    graph = StateGraph(AssistantState)

    graph.add_node("commander", nodes.commander_node)
    graph.add_node("memory_recall", nodes.memory_recall_node)
    graph.add_node("retrieve", nodes.retrieval_node)
    graph.add_node("reasoning", nodes.reasoning_node)
    graph.add_node("safety", nodes.safety_node)
    graph.add_node("tools", nodes.tool_execution_node)
    graph.add_node("respond", nodes.response_node)
    graph.add_node("reflect", nodes.reflection_node)
    graph.add_node("memory_update", nodes.memory_update_node)

    graph.set_entry_point("commander")
    graph.add_conditional_edges("commander", _after_commander,
                                {"memory_recall": "memory_recall", "reasoning": "reasoning"})
    graph.add_conditional_edges("memory_recall", _after_memory,
                                {"retrieve": "retrieve", "reasoning": "reasoning"})
    graph.add_edge("retrieve", "reasoning")
    graph.add_conditional_edges("reasoning", _after_reasoning,
                                {"safety": "safety", "respond": "respond"})
    graph.add_conditional_edges("safety", _after_safety,
                                {"tools": "tools", "respond": "respond"})
    graph.add_edge("tools", "respond")
    graph.add_edge("respond", "reflect")
    graph.add_edge("reflect", "memory_update")
    graph.add_edge("memory_update", END)

    return graph.compile()


_workflow = None


def get_workflow():
    global _workflow
    if _workflow is None:
        _workflow = build_workflow()
    return _workflow


def run_chat(user_id: str, session_id: str, message: str) -> dict:
    """Entry point used by the API. Runs the graph and packages the
    explainability payload."""
    result = get_workflow().invoke({
        "user_id": user_id,
        "session_id": session_id,
        "user_input": message,
        "trace": [],
    })

    explain = {
        "intent": result.get("intent"),
        "intent_method": result.get("intent_method"),
        "sentiment": result.get("sentiment"),
        "selected_agent": result.get("selected_agent"),
        "rewritten_query": result.get("rewritten_query"),
        "memories": result.get("memories", []),
        "documents": [
            {"source": d["source"], "rrf_score": d["rrf_score"], "found_by": d["found_by"],
             "preview": d["text"][:200]}
            for d in result.get("documents", [])
        ],
        "reasoning": result.get("reasoning"),
        "plan": result.get("plan", []),
        "safety": result.get("safety"),
        "tool_results": result.get("tool_results", []),
        "reflection_notes": result.get("reflection_notes", []),
        "learned": result.get("learned", []),
        "trace": result.get("trace", []),
    }
    session_store.set_last_trace(session_id, explain)
    return {"response": result.get("response", ""), "explain": explain}
