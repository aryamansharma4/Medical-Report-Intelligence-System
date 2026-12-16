from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.database.connection import Base
from backend.database import crud
from backend.database.vector_store import (
    get_chroma_client,
    get_medical_collection,
    query_chroma,
    upsert_chunks_to_chroma,
)


def _create_test_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "test_medical.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return TestingSession()


def test_patient_report_lab_crud_and_isolation(tmp_path: Path) -> None:
    """Verify CRUD across Patients, Reports, LabMeasurements and strict patient isolation."""
    db = _create_test_session(tmp_path)
    try:
        p1 = crud.create_patient(db, patient_code="PAT-001", full_name="Alice", age=34, sex="F")
        p2 = crud.create_patient(
            db, patient_code="PAT-SYN-1", full_name="Synthetic Bob", age=45, sex="M", is_synthetic=True
        )

        assert crud.get_patient_by_code(db, "PAT-001").id == p1.id
        assert len(crud.list_patients(db, include_synthetic=False)) == 1
        assert len(crud.list_patients(db, include_synthetic=True)) == 2

        r1 = crud.create_report(
            db,
            patient_id=p1.id,
            original_filename="cbc_jan.pdf",
            stored_path="storage/uploads/cbc_jan.pdf",
            file_type="pdf",
            report_date=date(2026, 1, 15),
            processing_status="completed",
        )
        r2 = crud.create_report(
            db,
            patient_id=p2.id,
            original_filename="cbc_feb.pdf",
            stored_path="storage/uploads/cbc_feb.pdf",
            file_type="pdf",
            report_date=date(2026, 2, 10),
            processing_status="completed",
        )

        crud.add_lab_measurement(
            db,
            report_id=r1.id,
            patient_id=p1.id,
            test_name="Haemoglobin",
            test_value=11.4,
            unit="g/dL",
            reference_range="12.0 - 15.5",
            abnormality_flag="low",
        )
        crud.add_lab_measurement(
            db,
            report_id=r2.id,
            patient_id=p2.id,
            test_name="Haemoglobin",
            test_value=14.8,
            unit="g/dL",
            reference_range="13.5 - 17.5",
            abnormality_flag="normal",
        )

        # Patient isolation checks
        assert crud.get_report(db, report_id=r1.id, patient_id=p1.id) is not None
        assert crud.get_report(db, report_id=r1.id, patient_id=p2.id) is None

        p1_labs = crud.get_patient_lab_values(db, patient_id=p1.id, test_name="Haemoglobin")
        assert len(p1_labs) == 1
        assert p1_labs[0].test_value == 11.4
    finally:
        db.close()


def test_medical_document_and_chromadb_roundtrip(tmp_path: Path) -> None:
    """Verify MedicalDocument/DocumentChunk SQLite metadata and ChromaDB vector similarity search."""
    db = _create_test_session(tmp_path)
    try:
        doc = crud.create_medical_document(
            db,
            title="Anemia Overview",
            source="MedlinePlus",
            source_url="https://medlineplus.gov/anemia.html",
            document_type="reference",
        )
        chunk = crud.add_document_chunk(
            db,
            document_id=doc.id,
            chunk_index=0,
            chunk_text="Low haemoglobin levels can indicate anemia and reduced oxygen transport.",
            chroma_id="doc1_chunk0",
            metadata_json={"source": "MedlinePlus"},
        )
        assert chunk.chroma_id == "doc1_chunk0"
    finally:
        db.close()

    # ChromaDB persistent roundtrip
    client = get_chroma_client(str(tmp_path / "chroma"))
    collection = get_medical_collection(client=client, collection_name="test_med_knowledge")
    upsert_chunks_to_chroma(
        ids=["doc1_chunk0", "doc2_chunk0"],
        documents=[
            "Low haemoglobin levels can indicate anemia.",
            "Elevated fasting blood glucose may suggest diabetes risk.",
        ],
        embeddings=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        metadatas=[{"source": "MedlinePlus"}, {"source": "WHO"}],
        collection=collection,
    )

    results = query_chroma(query_embedding=[0.95, 0.05, 0.0], n_results=1, collection=collection)
    assert results["ids"][0][0] == "doc1_chunk0"
    assert results["metadatas"][0][0]["source"] == "MedlinePlus"
