from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.connection import get_db
from backend.ingestion.pipeline import ingest_multi_patient_dataset, ingest_patient_report

router = APIRouter(tags=["Patients & Reports"])


class PatientCreate(BaseModel):
    patient_code: str
    full_name: Optional[str] = None
    age: Optional[int] = None
    sex: Optional[str] = None
    is_synthetic: bool = False


@router.post("/patients", status_code=status.HTTP_201_CREATED)
def create_patient_endpoint(payload: PatientCreate, db: Session = Depends(get_db)):
    existing = crud.get_patient_by_code(db, payload.patient_code)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Patient with code '{payload.patient_code}' already exists.",
        )
    patient = crud.create_patient(
        db,
        patient_code=payload.patient_code,
        full_name=payload.full_name,
        age=payload.age,
        sex=payload.sex,
        is_synthetic=payload.is_synthetic,
    )
    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "full_name": patient.full_name,
        "age": patient.age,
        "sex": patient.sex,
        "is_synthetic": patient.is_synthetic,
        "created_at": patient.created_at,
    }


@router.get("/patients")
def list_patients_endpoint(include_synthetic: bool = True, db: Session = Depends(get_db)):
    patients = crud.list_patients(db, include_synthetic=include_synthetic)
    return [
        {
            "id": p.id,
            "patient_code": p.patient_code,
            "full_name": p.full_name,
            "age": p.age,
            "sex": p.sex,
            "is_synthetic": p.is_synthetic,
            "created_at": p.created_at,
        }
        for p in patients
    ]


@router.get("/patients/{patient_id}")
def get_patient_endpoint(patient_id: int, db: Session = Depends(get_db)):
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return {
        "id": patient.id,
        "patient_code": patient.patient_code,
        "full_name": patient.full_name,
        "age": patient.age,
        "sex": patient.sex,
        "is_synthetic": patient.is_synthetic,
        "created_at": patient.created_at,
    }


@router.post("/reports/upload", status_code=status.HTTP_201_CREATED)
async def upload_report_endpoint(
    patient_id: int = Form(...),
    report_date: Optional[date] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    file_bytes = await file.read()
    try:
        result = ingest_patient_report(
            db=db,
            patient_id=patient_id,
            file_bytes=file_bytes,
            original_filename=file.filename or "",
            report_date=report_date,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    report = result["report"]
    return {
        "report_id": report.id,
        "patient_id": report.patient_id,
        "original_filename": report.original_filename,
        "file_type": report.file_type,
        "report_date": report.report_date,
        "processing_status": report.processing_status,
        "measurements_count": result["measurements_count"],
        "warnings": result["warnings"],
    }


@router.get("/patients/{patient_id}/reports")
def list_patient_reports_endpoint(patient_id: int, db: Session = Depends(get_db)):
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    reports = crud.list_patient_reports(db, patient_id)
    return [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "original_filename": r.original_filename,
            "file_type": r.file_type,
            "upload_date": r.upload_date,
            "report_date": r.report_date,
            "processing_status": r.processing_status,
            "extraction_warnings": r.extraction_warnings,
        }
        for r in reports
    ]


@router.get("/patients/{patient_id}/reports/{report_id}/measurements")
def get_report_measurements_endpoint(
    patient_id: int,
    report_id: int,
    db: Session = Depends(get_db),
):
    report = crud.get_report(db, report_id=report_id, patient_id=patient_id)
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report not found for this patient.",
        )
    return [
        {
            "id": m.id,
            "report_id": m.report_id,
            "patient_id": m.patient_id,
            "test_name": m.test_name,
            "test_value": m.test_value,
            "test_value_text": m.test_value_text,
            "unit": m.unit,
            "reference_range": m.reference_range,
            "abnormality_flag": m.abnormality_flag,
            "needs_verification": m.needs_verification,
        }
        for m in report.measurements
    ]


@router.post("/datasets/upload", status_code=status.HTTP_201_CREATED)
async def upload_dataset_endpoint(file: UploadFile = File(...)):
    file_bytes = await file.read()
    try:
        summary = ingest_multi_patient_dataset(
            file_bytes=file_bytes,
            original_filename=file.filename or "",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return summary
