"""FastAPI application entry point.

Run:  uvicorn app.main:app --reload --port 8000
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import settings
from app.db import database
from app.mcp.server import mcp as mcp_server
from app.rag.ingest import ingest_knowledge_base
from app.services import vehicle
from app.can.bus import get_bus
from app.can.ecus import initialize_ecus
from app.can.monitor import initialize_monitor

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI Car Assistant",
    description="Local agentic car assistant: LangGraph + Ollama SLM + hybrid RAG "
                "+ long-term memory.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.mount("/mcp", mcp_server.sse_app())


@app.on_event("startup")
def startup() -> None:
    database.init_db()
    vehicle.ensure_defaults()
    chunks = ingest_knowledge_base()
    bus = get_bus()
    initialize_monitor()
    app.state.can_ecus = initialize_ecus(bus)
    logger.info("CAN bus active — %d ECUs online.", len(app.state.can_ecus))
    logger.info("Startup complete. Knowledge base: %d chunks. Model: %s",
                chunks, settings.ollama_model)


@app.get("/health")
def health():
    return {"status": "ok", "model": settings.ollama_model}
