"""Re-ingest the knowledge base from scratch.

Usage (from backend/):  python -m scripts.ingest_kb
"""
import logging

from app.rag.ingest import ingest_knowledge_base

logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    count = ingest_knowledge_base(force=True)
    print(f"Ingested knowledge base: {count} chunks.")
