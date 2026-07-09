"""True hybrid search: BM25 (sparse) + BGE dense vectors, fused with
Reciprocal Rank Fusion.

RRF score for a document d:  score(d) = sum over retrievers r of
1 / (k + rank_r(d)),  with the standard k = 60. Rank-based fusion avoids
having to calibrate BM25 scores against cosine similarities.

Each returned doc records which retrievers found it and at what rank —
surfaced in the UI's explainability panel.
"""
import re

from rank_bm25 import BM25Okapi

from app.config import settings
from app.embeddings.bge import embed_query
from app.rag.ingest import get_kb_collection

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


class HybridRetriever:
    """Builds a BM25 index over the Chroma KB collection at startup and
    serves fused queries."""

    def __init__(self) -> None:
        self._ids: list[str] = []
        self._docs: list[str] = []
        self._metas: list[dict] = []
        self._bm25: BM25Okapi | None = None
        self.refresh()

    def refresh(self) -> None:
        collection = get_kb_collection()
        data = collection.get()
        self._ids = data["ids"]
        self._docs = data["documents"]
        self._metas = data["metadatas"]
        if self._docs:
            self._bm25 = BM25Okapi([_tokenize(d) for d in self._docs])

    # ----------------------------------------------------------- retrievers
    def _dense_ranking(self, query: str, pool: int) -> list[str]:
        results = get_kb_collection().query(
            query_embeddings=[embed_query(query)], n_results=min(pool, len(self._ids))
        )
        return results["ids"][0]

    def _sparse_ranking(self, query: str, pool: int) -> list[str]:
        scores = self._bm25.get_scores(_tokenize(query))
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [self._ids[i] for i in ranked[:pool] if scores[i] > 0]

    # ----------------------------------------------------------------- api
    def search(self, query: str, top_k: int | None = None) -> list[dict]:
        if not self._docs or self._bm25 is None:
            return []
        top_k = top_k or settings.retrieval_top_k
        pool = settings.candidate_pool

        rankings = {
            "dense": self._dense_ranking(query, pool),
            "bm25": self._sparse_ranking(query, pool),
        }

        fused: dict[str, dict] = {}
        for retriever, ranking in rankings.items():
            for rank, doc_id in enumerate(ranking, start=1):
                entry = fused.setdefault(doc_id, {"score": 0.0, "found_by": {}})
                entry["score"] += 1.0 / (settings.rrf_k + rank)
                entry["found_by"][retriever] = rank

        index = {doc_id: i for i, doc_id in enumerate(self._ids)}
        ordered = sorted(fused.items(), key=lambda kv: kv[1]["score"], reverse=True)

        results = []
        for doc_id, info in ordered[:top_k]:
            i = index[doc_id]
            results.append({
                "text": self._docs[i],
                "source": self._metas[i].get("source"),
                "rrf_score": round(info["score"], 5),
                "found_by": info["found_by"],   # e.g. {"dense": 2, "bm25": 1}
            })
        return results


_retriever: HybridRetriever | None = None


def get_retriever() -> HybridRetriever:
    global _retriever
    if _retriever is None:
        _retriever = HybridRetriever()
    return _retriever
