"""Shared state flowing through the LangGraph workflow.

Every node reads what it needs and returns a partial update. The `trace`
list is the backbone of explainability: each agent appends a structured
entry, and the API returns the whole trace with every /chat response.
"""
import operator
from typing import Annotated, TypedDict


class AssistantState(TypedDict, total=False):
    # request
    user_id: str
    session_id: str
    user_input: str

    # commander analysis
    intent: str                        # primary intent (first detected)
    intents: list[str]                 # all detected intents for this turn
    intent_method: str
    sentiment: str
    selected_agent: str
    confirmation: str | None          # approved | rejected | None
    needs_retrieval: bool
    needs_tool: bool

    # context
    history: list[dict]
    memories: list[dict]
    rewritten_query: str
    documents: list[dict]

    # planning & execution
    plan: list[dict]
    reasoning: str
    safety: dict
    tool_results: list[dict]

    # output
    response: str
    reflection_notes: list[str]
    learned: list[str]

    # explainability — appended to by every node
    trace: Annotated[list[dict], operator.add]
