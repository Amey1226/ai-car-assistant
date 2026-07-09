"""REST API surface.

POST /chat              full agentic pipeline
POST /tool              direct tool execution (bypasses agents; for testing/UI)
POST /memory/store      store a long-term memory
POST /memory/retrieve   semantic memory search
POST /vehicle/action    raw vehicle state update (simulator controls)
GET  /vehicle/status    current vehicle + environment state
GET  /agents/state      last execution trace + agent catalog
"""
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents import session_store
from app.can import messages as msg
from app.can.bus import CANFrame, get_bus
from app.config import settings
from app.db import database
from app.graph.workflow import run_chat
from app.memory import long_term
from app.services import vehicle
from app.tools.registry import execute_tool, tool_catalog

router = APIRouter()


# ------------------------------------------------------------------ models
class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    user_id: str = settings.default_user_id
    session_id: str = "default"
    lat: float | None = None   # browser GPS, used for navigation tools
    lng: float | None = None


class ToolRequest(BaseModel):
    tool: str
    args: dict = {}
    user_id: str = settings.default_user_id


class MemoryStoreRequest(BaseModel):
    text: str = Field(min_length=1)
    kind: str = "fact"
    user_id: str = settings.default_user_id


class MemoryRetrieveRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = 4
    user_id: str = settings.default_user_id


class VehicleActionRequest(BaseModel):
    updates: dict


# ------------------------------------------------------------------- chat
@router.post("/chat")
def chat(req: ChatRequest):
    # Update vehicle location immediately so navigation tools use the
    # caller's real GPS coordinates rather than the stored default.
    if req.lat is not None and req.lng is not None:
        vehicle.update_state({"location": {"lat": req.lat, "lng": req.lng}})
    result = run_chat(req.user_id, req.session_id, req.message)
    return {
        "response": result["response"],
        "explain": result["explain"],
        "vehicle_state": vehicle.get_state(),
    }


# ------------------------------------------------------------------- tools
@router.post("/tool")
def call_tool(req: ToolRequest):
    result = execute_tool(req.tool, req.args, req.user_id)
    return {"result": result, "vehicle_state": vehicle.get_state()}


@router.get("/tools")
def list_tools():
    return {"tools": tool_catalog()}


# ------------------------------------------------------------------ memory
@router.post("/memory/store")
def memory_store(req: MemoryStoreRequest):
    if req.kind not in long_term.MEMORY_KINDS:
        raise HTTPException(400, f"kind must be one of {long_term.MEMORY_KINDS}")
    memory_id = long_term.add_memory(req.user_id, req.text, req.kind)
    return {"id": memory_id, "stored": True}


@router.post("/memory/retrieve")
def memory_retrieve(req: MemoryRetrieveRequest):
    return {"memories": long_term.search_memories(req.user_id, req.query, req.top_k)}


@router.get("/memory/all")
def memory_all(user_id: str = settings.default_user_id):
    return {"memories": long_term.all_memories(user_id),
            "preferences": database.get_preferences(user_id)}


# ----------------------------------------------------------------- vehicle
@router.get("/vehicle/status")
def vehicle_status():
    return {"vehicle_state": vehicle.get_state()}


@router.post("/vehicle/action")
def vehicle_action(req: VehicleActionRequest):
    """Simulator endpoint: lets the dashboard change weather, speed, etc.
    to demo context-aware reasoning and safety rules."""
    allowed = set(vehicle.DEFAULT_STATE)
    unknown = set(req.updates) - allowed
    if unknown:
        raise HTTPException(400, f"Unknown state keys: {sorted(unknown)}")
    return {"vehicle_state": vehicle.update_state(req.updates)}


# ------------------------------------------------------------------ agents
@router.get("/agents/state")
def agents_state(session_id: str = "default"):
    return {
        "agents": [
            {"name": "CommanderAgent", "role": "Intent detection, sentiment, routing"},
            {"name": "MemoryAgent", "role": "Long-term memory recall and learning"},
            {"name": "RetrievalAgent", "role": "Query rewriting + hybrid RAG search"},
            {"name": "ReasoningAgent", "role": "Context-aware action planning"},
            {"name": "SafetyAgent", "role": "Plan review, confirmation, blocking"},
            {"name": "VehicleControlAgent", "role": "Tool execution"},
            {"name": "ReflectionAgent", "role": "Response verification and repair"},
        ],
        "last_trace": session_store.get_last_trace(session_id),
    }


# --------------------------------------------------------------- can bus
@router.get("/can/log")
def can_log_endpoint(limit: int = 50):
    """Return the most recent CAN frames from the log table."""
    if limit < 1 or limit > 500:
        raise HTTPException(400, "limit must be between 1 and 500")
    return {"frames": database.get_can_log(limit)}


@router.get("/can/status")
def can_status_endpoint():
    """Trigger a BROADCAST frame so all ECUs publish their current state,
    then return the last 20 frames from the log."""
    get_bus().send(CANFrame(msg.BROADCAST, msg.encode_broadcast("status")))
    time.sleep(0.05)
    return {"bus": "active", "recent_frames": database.get_can_log(20)}
