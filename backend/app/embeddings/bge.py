"""BAAI bge-small-en-v1.5 embeddings (lazy singleton).

One embedding path is used everywhere (RAG docs, RAG queries, memories) so
vectors are always comparable. BGE asks for an instruction prefix on the
*query* side only; documents are embedded raw. Vectors are L2-normalized
so cosine similarity == dot product inside Chroma.
"""
import logging

from app.config import settings

logger = logging.getLogger(__name__)

_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        logger.info("Loading embedding model %s ...", settings.embedding_model)
        _model = SentenceTransformer(settings.embedding_model)
    return _model


def embed_documents(texts: list[str]) -> list[list[float]]:
    vectors = get_model().encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return vectors.tolist()


def embed_query(text: str) -> list[float]:
    prefixed = settings.bge_query_prefix + text
    vector = get_model().encode([prefixed], normalize_embeddings=True, show_progress_bar=False)
    return vector[0].tolist()
