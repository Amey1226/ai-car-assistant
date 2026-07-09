"""In-process per-session state that doesn't belong in the DB:
pending actions awaiting user confirmation, and the last execution trace
served on GET /agents/state."""

_pending_actions: dict[str, dict] = {}
_last_trace: dict[str, dict] = {}


def set_pending(session_id: str, plan: list[dict], summary: str) -> None:
    _pending_actions[session_id] = {"plan": plan, "summary": summary}


def pop_pending(session_id: str) -> dict | None:
    return _pending_actions.pop(session_id, None)


def peek_pending(session_id: str) -> dict | None:
    return _pending_actions.get(session_id)


def set_last_trace(session_id: str, trace: dict) -> None:
    _last_trace[session_id] = trace


def get_last_trace(session_id: str) -> dict | None:
    return _last_trace.get(session_id)
