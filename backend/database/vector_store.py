from pathlib import Path
from typing import Any, Optional

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection

from backend.config import settings


def get_chroma_client(persist_directory: Optional[str] = None) -> ClientAPI:
    """Return a persistent ChromaDB client stored under storage/chroma/."""
    target_dir = Path(persist_directory or settings.chroma_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(target_dir))


def get_medical_collection(
    client: Optional[ClientAPI] = None,
    collection_name: Optional[str] = None,
) -> Collection:
    """Get or create the ChromaDB collection for medical knowledge chunks."""
    chroma_client = client or get_chroma_client()
    name = collection_name or settings.chroma_collection_name
    return chroma_client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def upsert_chunks_to_chroma(
    ids: list[str],
    documents: list[str],
    embeddings: list[list[float]],
    metadatas: Optional[list[dict[str, Any]]] = None,
    collection: Optional[Collection] = None,
) -> None:
    """Store text chunks and pre-computed embeddings into ChromaDB."""
    target_collection = collection or get_medical_collection()
    target_collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )


def query_chroma(
    query_embedding: list[float],
    n_results: int = 5,
    collection: Optional[Collection] = None,
) -> dict[str, Any]:
    """Run cosine similarity search against ChromaDB using a query embedding."""
    target_collection = collection or get_medical_collection()
    return target_collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
    )
