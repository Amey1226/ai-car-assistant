"""Knowledge-base ingestion pipeline.

Document loading -> markdown-aware chunking -> BGE embedding -> Chroma.

Chunks live in the "knowledge_base" Chroma collection, which is the single
source of truth: the BM25 index in hybrid.py is rebuilt from this same
collection so sparse and dense search never drift apart.
"""
import hashlib
import logging

import chromadb
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings

logger = logging.getLogger(__name__)

_client: chromadb.ClientAPI | None = None
_collection = None


def get_kb_collection():
    global _client, _collection
    if _collection is None:
        _client = chromadb.PersistentClient(path=str(settings.chroma_dir))
        _collection = _client.get_or_create_collection(
            name="knowledge_base", metadata={"hnsw:space": "cosine"}
        )
    return _collection


def ingest_knowledge_base(force: bool = False) -> int:
    """Idempotent: chunk ids are content hashes, so re-running only adds
    new/changed content. Returns the number of chunks in the collection."""
    from app.embeddings.bge import embed_documents  # lazy: model load is slow

    collection = get_kb_collection()
    if collection.count() > 0 and not force:
        logger.info("Knowledge base already ingested (%d chunks).", collection.count())
        return collection.count()

    files = sorted(settings.knowledge_base_dir.glob("*.md"))
    if not files:
        logger.warning("No knowledge base files in %s", settings.knowledge_base_dir)
        return 0

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n## ", "\n### ", "\n\n", "\n", " "],
    )

    ids, documents, metadatas = [], [], []
    for path in files:
        text = path.read_text(encoding="utf-8")
        for i, chunk in enumerate(splitter.split_text(text)):
            chunk_id = hashlib.sha1(f"{path.name}:{chunk}".encode()).hexdigest()
            ids.append(chunk_id)
            documents.append(chunk)
            metadatas.append({"source": path.name, "chunk_index": i})

    logger.info("Embedding %d chunks from %d documents ...", len(documents), len(files))
    embeddings = embed_documents(documents)
    collection.upsert(ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas)
    logger.info("Knowledge base ready: %d chunks.", collection.count())
    return collection.count()
