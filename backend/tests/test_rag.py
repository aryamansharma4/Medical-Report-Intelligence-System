from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.config import BASE_DIR
from backend.database.connection import Base
from backend.database.vector_store import get_chroma_client, get_medical_collection
from backend.rag.chunker import chunk_text
from backend.rag.embeddings import get_embedding_client
from backend.rag.medlineplus_loader import load_medlineplus_topics
from backend.rag.retriever import index_medical_documents, retrieve_medical_knowledge


class _KeywordMockEmbedder:
    """Deterministic 3D embedder for offline unit tests (anemia, glucose, blood pressure)."""

    def _vec(self, text: str) -> list[float]:
        lower = text.lower()
        return [
            1.0 if ("anemia" in lower or "haemoglobin" in lower or "hemoglobin" in lower) else 0.05,
            1.0 if ("glucose" in lower or "diabetes" in lower) else 0.05,
            1.0 if ("blood pressure" in lower or "hypertension" in lower) else 0.05,
        ]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


def _create_test_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "test_rag.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)()


def test_embedding_client_requires_api_key() -> None:
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_embedding_client(api_key="")


def test_chunk_text_splits_long_passage() -> None:
    text = "Haemoglobin carries oxygen in red blood cells. " * 40
    chunks = chunk_text(text, chunk_size=300, chunk_overlap=50)
    assert len(chunks) > 1
    assert all(len(c) <= 300 for c in chunks)


def test_real_medlineplus_xml_loader_if_present() -> None:
    xml_files = list((BASE_DIR / "data" / "raw" / "medical_reports").glob("mplus_topics_*.xml"))
    if not xml_files:
        return
    topics = load_medlineplus_topics(xml_files[0], limit=5)
    assert len(topics) == 5
    assert all(t["source"] == "MedlinePlus" and t["text"] for t in topics)


def test_rag_indexing_and_retrieval_with_chromadb(tmp_path: Path) -> None:
    db = _create_test_session(tmp_path)
    client = get_chroma_client(str(tmp_path / "chroma"))
    collection = get_medical_collection(client=client, collection_name="test_rag_collection")
    embedder = _KeywordMockEmbedder()

    try:
        # Empty collection returns available=False cleanly
        empty_res = retrieve_medical_knowledge(
            "What is anemia?", embedder=embedder, collection=collection
        )
        assert empty_res["available"] is False
        assert empty_res["results"] == []

        docs = [
            {
                "title": "Anemia",
                "source": "MedlinePlus",
                "source_url": "https://medlineplus.gov/anemia.html",
                "document_type": "health_topic",
                "text": "Anemia occurs when your blood has lower than normal haemoglobin or red blood cells.",
            },
            {
                "title": "Diabetes",
                "source": "MedlinePlus",
                "source_url": "https://medlineplus.gov/diabetes.html",
                "document_type": "health_topic",
                "text": "Diabetes is a condition where blood glucose levels are too high.",
            },
        ]

        idx_summary = index_medical_documents(
            db=db, documents=docs, embedder=embedder, collection=collection
        )
        assert idx_summary["documents_indexed"] == 2
        assert idx_summary["chunks_indexed"] == 2

        res = retrieve_medical_knowledge(
            "What does low haemoglobin mean?", n_results=1, embedder=embedder, collection=collection
        )
        assert res["available"] is True
        assert len(res["results"]) == 1
        assert res["results"][0]["title"] == "Anemia"
        assert res["results"][0]["source"] == "MedlinePlus"
        assert res["results"][0]["source_url"] == "https://medlineplus.gov/anemia.html"
    finally:
        db.close()
