from pathlib import Path
from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.database import crud
from backend.database.connection import Base, get_db
from backend.ingestion.pipeline import ingest_multi_patient_dataset, ingest_patient_report
from backend.ingestion.validators import validate_upload
from backend.main import app


def _create_test_session_factory(tmp_path: Path):
    db_file = tmp_path / "test_ingestion.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def test_validate_upload_rules() -> None:
    assert validate_upload("report.PDF", 1024) == "pdf"
    assert validate_upload("labs.xlsx", 2048) == "xlsx"

    with pytest.raises(ValueError, match="Unsupported file type"):
        validate_upload("malware.exe", 512)

    with pytest.raises(ValueError, match="empty"):
        validate_upload("empty.pdf", 0)

    with pytest.raises(ValueError, match="maximum allowed size"):
        validate_upload("huge.pdf", 25 * 1024 * 1024)


def test_pdf_report_ingestion_and_normalization(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        patient = crud.create_patient(db, patient_code="PAT-PDF-1", full_name="Test Patient")

        # Build a real PDF in memory using PyMuPDF
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text(
            (72, 72),
            "Laboratory Report\n"
            "Date: 2026-11-20\n"
            "Haemoglobin: 11.4 g/dL (12.0 - 15.5)\n"
            "Fasting Glucose: 108 mg/dL (70 - 100)\n",
        )
        pdf_bytes = doc.tobytes()
        doc.close()

        result = ingest_patient_report(
            db=db,
            patient_id=patient.id,
            file_bytes=pdf_bytes,
            original_filename="lab_nov.pdf",
            upload_dir=str(tmp_path / "uploads"),
            processed_dir=str(tmp_path / "processed"),
        )

        assert result["measurements_count"] == 2
        assert result["report"].report_date.isoformat() == "2026-11-20"
        assert Path(result["processed_path"]).exists()

        labs = crud.get_patient_lab_values(db, patient.id)
        by_name = {m.test_name: m for m in labs}
        assert by_name["Haemoglobin"].abnormality_flag == "low"
        assert by_name["Fasting Glucose"].abnormality_flag == "high"
    finally:
        db.close()


def test_csv_ingestion_flags_missing_values_without_guessing(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        patient = crud.create_patient(db, patient_code="PAT-CSV-1")
        csv_bytes = (
            b"test_name,test_value,unit,reference_range\n"
            b"Haemoglobin,13.5,g/dL,12.0 - 15.5\n"
            b"WBC,,10^3/uL,4.0 - 11.0\n"
        )

        result = ingest_patient_report(
            db=db,
            patient_id=patient.id,
            file_bytes=csv_bytes,
            original_filename="labs.csv",
            upload_dir=str(tmp_path / "uploads"),
            processed_dir=str(tmp_path / "processed"),
        )

        assert result["measurements_count"] == 2
        assert result["report"].processing_status == "completed_with_warnings"
        labs = {m.test_name: m for m in crud.get_patient_lab_values(db, patient.id)}
        assert labs["Haemoglobin"].abnormality_flag == "normal"
        assert labs["Haemoglobin"].needs_verification is False
        assert labs["WBC"].test_value is None
        assert labs["WBC"].needs_verification is True
    finally:
        db.close()


def test_image_ocr_ingestion_with_mocked_tesseract(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        patient = crud.create_patient(db, patient_code="PAT-IMG-1")
        img_path = tmp_path / "scan.png"
        Image.new("RGB", (200, 100), color="white").save(img_path)
        img_bytes = img_path.read_bytes()

        with patch(
            "backend.ingestion.extractors.pytesseract.image_to_string",
            return_value="Date: 2026-12-01\nPlatelets: 220 10^3/uL (150 - 450)",
        ):
            result = ingest_patient_report(
                db=db,
                patient_id=patient.id,
                file_bytes=img_bytes,
                original_filename="scan.png",
                upload_dir=str(tmp_path / "uploads"),
                processed_dir=str(tmp_path / "processed"),
            )

        assert result["measurements_count"] == 1
        labs = crud.get_patient_lab_values(db, patient.id)
        assert labs[0].test_name == "Platelets"
        assert labs[0].abnormality_flag == "normal"
    finally:
        db.close()


def test_multi_patient_dataset_profiling(tmp_path: Path) -> None:
    csv_bytes = b"patient_id,glucose,age\n1,95,40\n2,,55\n"
    summary = ingest_multi_patient_dataset(
        file_bytes=csv_bytes,
        original_filename="cohort.csv",
        upload_dir=str(tmp_path / "uploads"),
        processed_dir=str(tmp_path / "processed"),
    )
    assert summary["row_count"] == 2
    assert summary["column_count"] == 3
    assert summary["missing_values"]["glucose"] == 1


def test_fastapi_patient_and_upload_endpoints(tmp_path: Path, monkeypatch) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    from backend.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "processed_dir", str(tmp_path / "processed"))
    app.dependency_overrides[get_db] = _override_get_db

    try:
        client = TestClient(app)
        p1 = client.post("/patients", json={"patient_code": "API-P1", "full_name": "Jane"}).json()
        p2 = client.post("/patients", json={"patient_code": "API-P2", "full_name": "John"}).json()

        csv_bytes = b"test_name,test_value,unit,reference_range\nHaemoglobin,14.2,g/dL,12.0 - 15.5\n"
        up_res = client.post(
            "/reports/upload",
            data={"patient_id": str(p1["id"]), "report_date": "2026-12-10"},
            files={"file": ("report.csv", csv_bytes, "text/csv")},
        )
        assert up_res.status_code == 201
        report_id = up_res.json()["report_id"]

        # Patient 1 can read measurements
        m_res = client.get(f"/patients/{p1['id']}/reports/{report_id}/measurements")
        assert m_res.status_code == 200
        assert len(m_res.json()) == 1

        # Patient 2 cannot access Patient 1's report
        iso_res = client.get(f"/patients/{p2['id']}/reports/{report_id}/measurements")
        assert iso_res.status_code == 404
    finally:
        app.dependency_overrides.clear()
