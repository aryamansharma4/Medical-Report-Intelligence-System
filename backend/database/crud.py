from datetime import date
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database.models import (
    DocumentChunk,
    LabMeasurement,
    MedicalDocument,
    Patient,
    Report,
)


# --- Patient CRUD ---


def create_patient(
    db: Session,
    patient_code: str,
    full_name: Optional[str] = None,
    age: Optional[int] = None,
    sex: Optional[str] = None,
    is_synthetic: bool = False,
) -> Patient:
    patient = Patient(
        patient_code=patient_code,
        full_name=full_name,
        age=age,
        sex=sex,
        is_synthetic=is_synthetic,
    )
    db.add(patient)
    db.commit()
    db.refresh(patient)
    return patient


def get_patient(db: Session, patient_id: int) -> Optional[Patient]:
    return db.get(Patient, patient_id)


def get_patient_by_code(db: Session, patient_code: str) -> Optional[Patient]:
    stmt = select(Patient).where(Patient.patient_code == patient_code)
    return db.scalar(stmt)


def list_patients(db: Session, include_synthetic: bool = True) -> list[Patient]:
    stmt = select(Patient)
    if not include_synthetic:
        stmt = stmt.where(Patient.is_synthetic.is_(False))
    stmt = stmt.order_by(Patient.id.asc())
    return list(db.scalars(stmt).all())


# --- Report CRUD (patient-isolated) ---


def create_report(
    db: Session,
    patient_id: int,
    original_filename: str,
    stored_path: str,
    file_type: str,
    report_date: Optional[date] = None,
    processing_status: str = "pending",
    extraction_warnings: Optional[list] = None,
) -> Report:
    report = Report(
        patient_id=patient_id,
        original_filename=original_filename,
        stored_path=stored_path,
        file_type=file_type,
        report_date=report_date,
        processing_status=processing_status,
        extraction_warnings=extraction_warnings,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def get_report(db: Session, report_id: int, patient_id: int) -> Optional[Report]:
    """Retrieve a report only if it belongs to the specified patient."""
    stmt = select(Report).where(Report.id == report_id, Report.patient_id == patient_id)
    return db.scalar(stmt)


def list_patient_reports(db: Session, patient_id: int) -> list[Report]:
    stmt = (
        select(Report)
        .where(Report.patient_id == patient_id)
        .order_by(Report.report_date.desc(), Report.upload_date.desc())
    )
    return list(db.scalars(stmt).all())


# --- Lab Measurement CRUD (patient-isolated) ---


def add_lab_measurement(
    db: Session,
    report_id: int,
    patient_id: int,
    test_name: str,
    test_value: Optional[float] = None,
    test_value_text: Optional[str] = None,
    unit: Optional[str] = None,
    reference_range: Optional[str] = None,
    abnormality_flag: Optional[str] = None,
    needs_verification: bool = False,
) -> LabMeasurement:
    measurement = LabMeasurement(
        report_id=report_id,
        patient_id=patient_id,
        test_name=test_name,
        test_value=test_value,
        test_value_text=test_value_text,
        unit=unit,
        reference_range=reference_range,
        abnormality_flag=abnormality_flag,
        needs_verification=needs_verification,
    )
    db.add(measurement)
    db.commit()
    db.refresh(measurement)
    return measurement


def get_patient_lab_values(
    db: Session,
    patient_id: int,
    test_name: Optional[str] = None,
) -> list[LabMeasurement]:
    """Retrieve lab measurements strictly isolated to patient_id."""
    stmt = select(LabMeasurement).where(LabMeasurement.patient_id == patient_id)
    if test_name:
        stmt = stmt.where(LabMeasurement.test_name.ilike(f"%{test_name}%"))
    stmt = stmt.order_by(LabMeasurement.id.asc())
    return list(db.scalars(stmt).all())


# --- Medical Document & Chunk CRUD (RAG metadata) ---


def create_medical_document(
    db: Session,
    title: str,
    source: str,
    document_type: str,
    source_url: Optional[str] = None,
    metadata_json: Optional[dict] = None,
) -> MedicalDocument:
    doc = MedicalDocument(
        title=title,
        source=source,
        source_url=source_url,
        document_type=document_type,
        metadata_json=metadata_json,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def add_document_chunk(
    db: Session,
    document_id: int,
    chunk_index: int,
    chunk_text: str,
    chroma_id: str,
    metadata_json: Optional[dict] = None,
) -> DocumentChunk:
    chunk = DocumentChunk(
        document_id=document_id,
        chunk_index=chunk_index,
        chunk_text=chunk_text,
        chroma_id=chroma_id,
        metadata_json=metadata_json,
    )
    db.add(chunk)
    db.commit()
    db.refresh(chunk)
    return chunk
