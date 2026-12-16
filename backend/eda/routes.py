from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.config import BASE_DIR
from backend.database.connection import get_db
from backend.eda.dataset_eda import analyze_tabular_dataset
from backend.eda.patient_eda import compare_patient_reports, summarize_patient_measurements

router = APIRouter(tags=["EDA & Analytics"])


class DatasetAnalyzeRequest(BaseModel):
    file_path: str
    columns: Optional[list[str]] = None
    bins: int = 10


def _resolve_safe_dataset_path(raw_path: str) -> Path:
    candidate = Path(raw_path)
    if not candidate.is_absolute():
        candidate = (BASE_DIR / candidate).resolve()
    else:
        candidate = candidate.resolve()

    allowed_roots = [(BASE_DIR / "data").resolve(), (BASE_DIR / "storage").resolve()]
    if not any(candidate == root or root in candidate.parents for root in allowed_roots):
        raise ValueError("Dataset path must reside inside the project's data/ or storage/ directory.")
    return candidate


@router.get("/patients/{patient_id}/eda")
def patient_eda_endpoint(
    patient_id: int,
    test_name: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    try:
        return summarize_patient_measurements(db, patient_id=patient_id, test_name=test_name)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/patients/{patient_id}/reports/compare")
def compare_reports_endpoint(
    patient_id: int,
    report_ids: Optional[list[int]] = Query(None),
    db: Session = Depends(get_db),
):
    try:
        return compare_patient_reports(db, patient_id=patient_id, report_ids=report_ids)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/datasets/analyze")
def analyze_dataset_endpoint(payload: DatasetAnalyzeRequest):
    try:
        safe_path = _resolve_safe_dataset_path(payload.file_path)
        return analyze_tabular_dataset(safe_path, columns=payload.columns, bins=payload.bins)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
