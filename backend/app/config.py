"""Central configuration for the AI Car Assistant backend."""
from pathlib import Path

from pydantic_settings import BaseSettings

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    # --- LLM (local SLM via Ollama) ---
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "phi3:mini"          # swap for "tinyllama" or "gemma:2b"
    llm_temperature: float = 0.2             # low temp = more deterministic SLM
    llm_timeout_seconds: int = 60

    # --- Embeddings ---
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    # BGE models recommend a query instruction prefix for retrieval
    bge_query_prefix: str = "Represent this sentence for searching relevant passages: "

    # --- Storage paths ---
    data_dir: Path = BACKEND_DIR / "data"
    knowledge_base_dir: Path = BACKEND_DIR / "data" / "knowledge_base"
    chroma_dir: Path = BACKEND_DIR / "data" / "chroma"
    sqlite_path: Path = BACKEND_DIR / "data" / "car_assistant.db"

    # --- Retrieval ---
    chunk_size: int = 600
    chunk_overlap: int = 80
    retrieval_top_k: int = 4                  # final docs injected into context
    candidate_pool: int = 10                  # per-retriever candidates before RRF
    rrf_k: int = 60                           # standard RRF constant

    # --- Memory ---
    memory_top_k: int = 4
    short_term_window: int = 8                # recent turns kept in context
    summarize_every_n_turns: int = 10

    # --- External APIs ---
    google_places_api_key: str = ""

    # --- App ---
    default_user_id: str = "driver_1"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    class Config:
        env_prefix = "CAR_ASSISTANT_"
        env_file = ".env"


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.chroma_dir.mkdir(parents=True, exist_ok=True)
