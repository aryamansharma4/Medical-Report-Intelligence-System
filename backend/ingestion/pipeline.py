import json
from datetime import date
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import crud
from backend.ingestion.extractors import (
    extract_dataframe_from_tabular,
    extract_text_from_image,
    extract_text_from_pdf,
)
from backend.ingestion.parser import (
    extract_report_date_from_text,
    parse_measurements_from_dataframe,
    parse_measurements_from_text,
)
from backend.ingestion.validators import save_uploaded_file, validate_upload


def _write_processed_json(payload: dict[str, Any], stem: str, processed_dir: str) -> Path:
    target_dir = Path(processed_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    out_path = target_dir / f"{stem}.json"
    out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return out_path


def ingest_patient_report(
    db: Session,
    patient_id: int,
    file_bytes: bytes,
    original_filename: str,
    report_date: Optional[date] = None,
    upload_dir: Optional[str] = None,
    processed_dir: Optional[str] = None,
) -> dict[str, Any]:
    """Validate, extract, normalize, and persist an individual patient medical report."""
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise ValueError(f"Patient with id={patient_id} not found.")

    file_type = validate_upload(original_filename, len(file_bytes))
    saved_path = save_uploaded_file(file_bytes, original_filename, upload_dir or settings.upload_dir)

    warnings: list[str] = []
    extracted_text: Optional[str] = None
    measurements: list[dict[str, Any]] = []

    if file_type == "pdf":
        extracted_text, ext_warnings = extract_text_from_pdf(saved_path)
        warnings.extend(ext_warnings)
        measurements, parse_warnings = parse_measurements_from_text(extracted_text)
        warnings.extend(parse_warnings)
    elif file_type in {"jpg", "jpeg", "png"}:
        extracted_text, ext_warnings = extract_text_from_image(saved_path)
        warnings.extend(ext_warnings)
        measurements, parse_warnings = parse_measurements_from_text(extracted_text)
        warnings.extend(parse_warnings)
    elif file_type in {"csv", "xls", "xlsx"}:
        df, ext_warnings = extract_dataframe_from_tabular(saved_path, file_type)
        warnings.extend(ext_warnings)
        measurements, parse_warnings = parse_measurements_from_dataframe(df)
        warnings.extend(parse_warnings)

    resolved_date = report_date
    if resolved_date is None and extracted_text:
        resolved_date = extract_report_date_from_text(extracted_text)
        if resolved_date is None:
            warnings.append("Report date could not be detected; please verify.")

    status = "completed_with_warnings" if warnings else "completed"
    report = crud.create_report(
        db,
        patient_id=patient_id,
        original_filename=original_filename,
        stored_path=str(saved_path),
        file_type=file_type,
        report_date=resolved_date,
        processing_status=status,
        extraction_warnings=warnings or None,
    )

    stored_measurements = []
    for item in measurements:
        m = crud.add_lab_measurement(
            db,
            report_id=report.id,
            patient_id=patient_id,
            test_name=item["test_name"],
            test_value=item["test_value"],
            test_value_text=item["test_value_text"],
            unit=item["unit"],
            reference_range=item["reference_range"],
            abnormality_flag=item["abnormality_flag"],
            needs_verification=item["needs_verification"],
        )
        stored_measurements.append(m)

    processed_payload = {
        "report_id": report.id,
        "patient_id": patient_id,
        "original_filename": original_filename,
        "file_type": file_type,
        "report_date": resolved_date.isoformat() if resolved_date else None,
        "processing_status": status,
        "warnings": warnings,
        "measurements": measurements,
    }
    processed_path = _write_processed_json(
        processed_payload, f"report_{report.id}_{saved_path.stem}", processed_dir or settings.processed_dir
    )

    return {
        "report": report,
        "measurements_count": len(stored_measurements),
        "warnings": warnings,
        "processed_path": str(processed_path),
    }


def ingest_medical_reference(
    db: Session,
    file_bytes: bytes,
    original_filename: str,
    title: str,
    source: str,
    source_url: Optional[str] = None,
    upload_dir: Optional[str] = None,
    processed_dir: Optional[str] = None,
) -> dict[str, Any]:
    """Ingest a general medical reference document (PDF/CSV) for downstream RAG indexing."""
    file_type = validate_upload(original_filename, len(file_bytes))
    saved_path = save_uploaded_file(file_bytes, original_filename, upload_dir or settings.upload_dir)

    warnings: list[str] = []
    if file_type == "pdf":
        text, ext_warnings = extract_text_from_pdf(saved_path)
        warnings.extend(ext_warnings)
    elif file_type in {"jpg", "jpeg", "png"}:
        text, ext_warnings = extract_text_from_image(saved_path)
        warnings.extend(ext_warnings)
    else:
        df, ext_warnings = extract_dataframe_from_tabular(saved_path, file_type)
        warnings.extend(ext_warnings)
        text = df.to_csv(index=False)

    doc = crud.create_medical_document(
        db,
        title=title,
        source=source,
        source_url=source_url,
        document_type="reference",
        metadata_json={"original_filename": original_filename, "file_type": file_type},
    )

    processed_path = _write_processed_json(
        {"document_id": doc.id, "title": title, "source": source, "text": text, "warnings": warnings},
        f"reference_{doc.id}_{saved_path.stem}",
        processed_dir or settings.processed_dir,
    )
    return {"document": doc, "warnings": warnings, "processed_path": str(processed_path)}


def ingest_multi_patient_dataset(
    file_bytes: bytes,
    original_filename: str,
    upload_dir: Optional[str] = None,
    processed_dir: Optional[str] = None,
) -> dict[str, Any]:
    """Validate and profile a structured multi-patient CSV/Excel dataset."""
    file_type = validate_upload(original_filename, len(file_bytes))
    if file_type not in {"csv", "xls", "xlsx"}:
        raise ValueError("Multi-patient datasets must be CSV, XLS, or XLSX files.")

    saved_path = save_uploaded_file(file_bytes, original_filename, upload_dir or settings.upload_dir)
    df, warnings = extract_dataframe_from_tabular(saved_path, file_type)

    summary = {
        "original_filename": original_filename,
        "stored_path": str(saved_path),
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": list(df.columns),
        "missing_values": {col: int(df[col].isna().sum()) for col in df.columns},
        "warnings": warnings,
    }
    processed_path = _write_processed_json(
        summary, f"dataset_{saved_path.stem}", processed_dir or settings.processed_dir
    )
    summary["processed_path"] = str(processed_path)
    return summary
