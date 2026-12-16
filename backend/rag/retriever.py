from typing import Any, Optional

from chromadb.api.models.Collection import Collection
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.vector_store import get_medical_collection, query_chroma, upsert_chunks_to_chroma
from backend.rag.chunker import chunk_text
from backend.rag.embeddings import EmbeddingProvider, embed_query, embed_texts


def index_medical_documents(
    db: Session,
    documents: list[dict[str, Any]],
    embedder: Optional[EmbeddingProvider] = None,
    collection: Optional[Collection] = None,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> dict[str, int]:
    """Chunk, embed, and store medical reference documents in SQLite and ChromaDB."""
    target_collection = collection or get_medical_collection()
    docs_indexed = 0
    chunks_indexed = 0

    for doc_data in documents:
        title = doc_data["title"]
        source = doc_data.get("source", "Unknown")
        source_url = doc_data.get("source_url")
        document_type = doc_data.get("document_type", "reference")
        text = doc_data.get("text", "")

        chunks = chunk_text(text, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        if not chunks:
            continue

        doc_record = crud.create_medical_document(
            db,
            title=title,
            source=source,
            source_url=source_url,
            document_type=document_type,
            metadata_json={"date_created": doc_data.get("date_created")},
        )

        embeddings = embed_texts(chunks, embedder=embedder)
        ids: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for idx, chunk in enumerate(chunks):
            chroma_id = f"doc_{doc_record.id}_chunk_{idx}"
            meta = {
                "document_id": doc_record.id,
                "title": title,
                "source": source,
                "source_url": source_url or "",
                "document_type": document_type,
                "chunk_index": idx,
            }
            crud.add_document_chunk(
                db,
                document_id=doc_record.id,
                chunk_index=idx,
                chunk_text=chunk,
                chroma_id=chroma_id,
                metadata_json=meta,
            )
            ids.append(chroma_id)
            metadatas.append(meta)

        upsert_chunks_to_chroma(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
            collection=target_collection,
        )
        docs_indexed += 1
        chunks_indexed += len(chunks)

    return {"documents_indexed": docs_indexed, "chunks_indexed": chunks_indexed}


def retrieve_medical_knowledge(
    query: str,
    n_results: int = 4,
    embedder: Optional[EmbeddingProvider] = None,
    collection: Optional[Collection] = None,
) -> dict[str, Any]:
    """Retrieve relevant medical reference chunks and source metadata from ChromaDB."""
    target_collection = collection or get_medical_collection()
    if target_collection.count() == 0:
        return {
            "query": query,
            "available": False,
            "message": "Medical knowledge base is currently empty. Index reference documents first.",
            "results": [],
        }

    q_vec = embed_query(query, embedder=embedder)
    raw = query_chroma(
        query_embedding=q_vec,
        n_results=min(n_results, target_collection.count()),
        collection=target_collection,
    )

    docs = raw.get("documents", [[]])[0]
    metas = raw.get("metadatas", [[]])[0]
    distances = raw.get("distances", [[]])[0]

    results = []
    for text, meta, dist in zip(docs, metas, distances):
        results.append(
            {
                "chunk_text": text,
                "title": meta.get("title"),
                "source": meta.get("source"),
                "source_url": meta.get("source_url") or None,
                "document_type": meta.get("document_type"),
                "chunk_index": meta.get("chunk_index"),
                "distance": round(float(dist), 4),
            }
        )

    return {
        "query": query,
        "available": bool(results),
        "results": results,
    }
