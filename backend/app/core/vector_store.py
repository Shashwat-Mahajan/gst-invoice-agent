"""
Thin wrapper around the ChromaDB client. Used starting Phase 3 (duplicate
detection) and Phase 4 (bank/PO matching) for embedding-based similarity
scoring — vendor-name fuzzy matching, near-duplicate detection.

Not used in Phase 0/1; this file just establishes the connection point so
later phases don't have to touch docker-compose or config again.
"""

import chromadb

from app.core.config import settings


def get_chroma_client():
    return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)
