"""Retrieval Agent: query rewriting + hybrid RAG search.

Query rewriting resolves pronouns/ellipsis using recent history ("how do I
fix it?" -> "how do I fix the TPMS warning light?"). The SLM rewrite is
validated; if it fails or balloons, the original query is used.
"""
from app.llm.client import generate
from app.memory.short_term import format_history
from app.rag.hybrid import get_retriever

AGENT_NAME = "RetrievalAgent"

_REWRITE_SYSTEM = (
    "Rewrite the user's last message as one standalone search query about a car, "
    "resolving any pronouns using the conversation. Reply with the query only."
)


def rewrite_query(user_input: str, history: list[dict]) -> str:
    if not history:
        return user_input
    # Only rewrite when the message looks context-dependent; saves an SLM
    # round-trip on self-contained questions.
    lowered = user_input.lower()
    if not any(token in lowered for token in (" it", " that", " this", " them", " one")):
        return user_input

    prompt = f"Conversation:\n{format_history(history)}\n\nLast message: {user_input}"
    rewritten = generate(_REWRITE_SYSTEM, prompt, fallback=user_input).strip().strip('"')
    if 0 < len(rewritten) <= 4 * len(user_input):
        return rewritten
    return user_input


def retrieve(query: str) -> list[dict]:
    return get_retriever().search(query)
