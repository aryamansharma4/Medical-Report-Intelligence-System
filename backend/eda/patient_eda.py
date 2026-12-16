from collections import defaultdict
from typing import Any, Optional

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import crud
from backend.database.models import LabMeasurement, Report


def _measurement_rows_for_patient(
    db: Session,
    patient_id: int,
    test_name: Optional[str] = None,
    report_ids: Optional[list[int]] = None,
) -> list[tuple[LabMeasurement, Report]]:
    stmt = (
        select(LabMeasurement, Report)
        .join(Report, LabMeasurement.report_id == Report.id)
        .where(LabMeasurement.patient_id == patient_id)
    )
    if test_name:
        stmt = stmt.where(LabMeasurement.test_name.ilike(f"%{test_name}%"))
    if report_ids:
        stmt = stmt.where(Report.id.in_(report_ids))

    stmt = stmt.order_by(Report.report_date.asc(), Report.upload_date.asc(), LabMeasurement.id.asc())
    return list(db.execute(stmt).all())


def summarize_patient_measurements(
    db: Session,
    patient_id: int,
    test_name: Optional[str] = None,
) -> dict[str, Any]:
    """Compute summary statistics, trends, and chart-ready series for a patient."""
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise ValueError(f"Patient with id={patient_id} not found.")

    rows = _measurement_rows_for_patient(db, patient_id=patient_id, test_name=test_name)
    if not rows:
        return {
            "patient_id": patient_id,
            "tests": {},
            "unusual_values": [],
            "missing_value_count": 0,
            "disclaimer": "Exploratory statistics only; not a medical diagnosis.",
        }

    records = []
    for m, r in rows:
        date_label = r.report_date.isoformat() if r.report_date else r.upload_date.date().isoformat()
        records.append(
            {
                "measurement_id": m.id,
                "report_id": r.id,
                "date": date_label,
                "test_name": m.test_name,
                "test_value": m.test_value,
                "unit": m.unit,
                "abnormality_flag": m.abnormality_flag,
                "needs_verification": m.needs_verification,
            }
        )

    df = pd.DataFrame(records)
    missing_count = int(df["test_value"].isna().sum())

    tests_summary: dict[str, Any] = {}
    unusual_values: list[dict[str, Any]] = []

    for name, group in df.groupby("test_name", sort=True):
        numeric = group["test_value"].dropna().astype(float)
        unit = next((u for u in group["unit"] if pd.notna(u) and u), None)

        stats: dict[str, Any] = {
            "count": int(len(group)),
            "numeric_count": int(len(numeric)),
            "missing_count": int(group["test_value"].isna().sum()),
            "unit": unit,
            "mean": round(float(numeric.mean()), 4) if not numeric.empty else None,
            "min": round(float(numeric.min()), 4) if not numeric.empty else None,
            "max": round(float(numeric.max()), 4) if not numeric.empty else None,
            "latest_value": round(float(numeric.iloc[-1]), 4) if not numeric.empty else None,
            "latest_date": str(group["date"].iloc[-1]),
            "chart_series": {
                "labels": group["date"].tolist(),
                "values": [None if pd.isna(v) else float(v) for v in group["test_value"].tolist()],
                "flags": [None if pd.isna(f) else str(f) for f in group["abnormality_flag"].tolist()],
            },
        }
        tests_summary[str(name)] = stats

        for _, row in group.iterrows():
            if row["abnormality_flag"] in {"low", "high"}:
                unusual_values.append(
                    {
                        "test_name": str(name),
                        "report_id": int(row["report_id"]),
                        "date": str(row["date"]),
                        "value": None if pd.isna(row["test_value"]) else float(row["test_value"]),
                        "unit": row["unit"],
                        "flag": str(row["abnormality_flag"]),
                    }
                )

    return {
        "patient_id": patient_id,
        "tests": tests_summary,
        "unusual_values": unusual_values,
        "missing_value_count": missing_count,
        "disclaimer": "Exploratory statistics only; not a medical diagnosis.",
    }


def compare_patient_reports(
    db: Session,
    patient_id: int,
    report_ids: Optional[list[int]] = None,
) -> dict[str, Any]:
    """Compare two or more historical reports for the same patient."""
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise ValueError(f"Patient with id={patient_id} not found.")

    if not report_ids:
        all_reports = crud.list_patient_reports(db, patient_id)
        if len(all_reports) < 2:
            raise ValueError("At least two reports are required for comparison.")
        # list_patient_reports is newest-first; take the two most recent chronologically
        selected_reports = list(reversed(all_reports[:2]))
        report_ids = [r.id for r in selected_reports]
    else:
        selected_reports = []
        for rid in report_ids:
            rep = crud.get_report(db, report_id=rid, patient_id=patient_id)
            if not rep:
                raise ValueError(f"Report id={rid} not found for patient id={patient_id}.")
            selected_reports.append(rep)
        if len(selected_reports) < 2:
            raise ValueError("At least two report IDs are required for comparison.")

    rows = _measurement_rows_for_patient(db, patient_id=patient_id, report_ids=report_ids)
    by_test: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for m, r in rows:
        by_test[m.test_name].append(
            {
                "report_id": r.id,
                "date": r.report_date.isoformat() if r.report_date else r.upload_date.date().isoformat(),
                "value": m.test_value,
                "unit": m.unit,
                "abnormality_flag": m.abnormality_flag,
            }
        )

    comparisons: list[dict[str, Any]] = []
    for test_name, entries in sorted(by_test.items()):
        numeric_entries = [e for e in entries if e["value"] is not None]
        delta = None
        pct_change = None
        trend = "insufficient_data"

        if len(numeric_entries) >= 2:
            first_val = float(numeric_entries[0]["value"])
            last_val = float(numeric_entries[-1]["value"])
            delta = round(last_val - first_val, 4)
            if not np.isclose(first_val, 0.0):
                pct_change = round(((last_val - first_val) / abs(first_val)) * 100.0, 2)
            if delta > 0:
                trend = "increased"
            elif delta < 0:
                trend = "decreased"
            else:
                trend = "unchanged"

        comparisons.append(
            {
                "test_name": test_name,
                "unit": entries[-1]["unit"],
                "entries": entries,
                "delta": delta,
                "percent_change": pct_change,
                "trend": trend,
            }
        )

    return {
        "patient_id": patient_id,
        "report_ids": [r.id for r in selected_reports],
        "comparisons": comparisons,
        "disclaimer": "Comparison shows numerical changes only; consult a clinician for interpretation.",
    }
