"""Long-term memory store backed by ChromaDB.

Each memory is a short natural-language fact about the user (preferences,
habits, places, conversation summaries) embedded with BGE and scoped by
user_id metadata. Retrieval is semantic: the current user message is the
query, and the top matches are injected into the prompt.
"""
import uuid
from datetime import datetime, timezone

import chromadb

from app.config import settings
from app.embeddings.bge import embed_documents, embed_query

MEMORY_KINDS = ("preference", "habit", "place", "summary", "fact")

_client: chromadb.ClientAPI | None = None
_collection = None


def _get_collection():
    global _client, _collection
    if _collection is None:
        _client = chromadb.PersistentClient(path=str(settings.chroma_dir))
        _collection = _client.get_or_create_collection(
            name="user_memories", metadata={"hnsw:space": "cosine"}
        )
    return _collection


def add_memory(user_id: str, text: str, kind: str = "fact") -> str:
    """Store a memory; near-duplicate facts are updated instead of piling up."""
    collection = _get_collection()
    vector = embed_documents([text])[0]

    # Dedup: if an existing memory of the same kind is extremely close,
    # overwrite it (preferences drift; we keep the latest version).
    existing = collection.query(
        query_embeddings=[vector], n_results=1,
        where={"$and": [{"user_id": user_id}, {"kind": kind}]},
    )
    ids = existing.get("ids", [[]])[0]
    distances = existing.get("distances", [[]])[0]
    memory_id = ids[0] if ids and distances and distances[0] < 0.15 else str(uuid.uuid4())

    collection.upsert(
        ids=[memory_id],
        documents=[text],
        embeddings=[vector],
        metadatas=[{
            "user_id": user_id,
            "kind": kind,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }],
    )
    return memory_id


def search_memories(user_id: str, query: str, top_k: int | None = None) -> list[dict]:
    collection = _get_collection()
    if collection.count() == 0:
        return []
    results = collection.query(
        query_embeddings=[embed_query(query)],
        n_results=top_k or settings.memory_top_k,
        where={"user_id": user_id},
    )
    docs = results.get("documents", [[]])[0]
    metas = results.get("metadatas", [[]])[0]
    dists = results.get("distances", [[]])[0]
    return [
        {"text": doc, "kind": meta.get("kind"), "relevance": round(1 - dist, 3)}
        for doc, meta, dist in zip(docs, metas, dists)
        if 1 - dist > 0.3  # drop noise: unrelated memories hurt SLM prompts
    ]


def all_memories(user_id: str) -> list[dict]:
    collection = _get_collection()
    results = collection.get(where={"user_id": user_id})
    return [
        {"id": mid, "text": doc, "kind": meta.get("kind"), "created_at": meta.get("created_at")}
        for mid, doc, meta in zip(results["ids"], results["documents"], results["metadatas"])
    ]
