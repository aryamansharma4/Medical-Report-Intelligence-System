import json
from typing import Any, Optional

from langchain_core.tools import tool
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import crud
from backend.eda.patient_eda import compare_patient_reports, summarize_patient_measurements
from backend.ml.predictor import run_supported_prediction
from backend.rag.retriever import retrieve_medical_knowledge


class _CompareReportsInput(BaseModel):
    report_ids: list[int] = Field(
        default_factory=list,
        description="List of report IDs to compare. Leave empty to compare the two most recent reports.",
    )


class _RunMLPredictionInput(BaseModel):
    model_name: str = Field(..., description="Supported ML model name, e.g. 'diabetes_readmission'.")
    input_data_json: str = Field(
        ...,
        description="JSON object string of clinical feature values for the prediction.",
    )


def build_patient_tools(
    db: Session,
    patient_id: int,
    rag_retriever=retrieve_medical_knowledge,
    ml_predictor=run_supported_prediction,
) -> list:
    """Create LangChain tools bound to a specific patient_id to enforce strict data isolation."""

    @tool
    def get_patient_reports() -> list[dict[str, Any]]:
        """Retrieve the list of uploaded medical reports for the current patient."""
        reports = crud.list_patient_reports(db, patient_id=patient_id)
        return [
            {
                "report_id": r.id,
                "filename": r.original_filename,
                "file_type": r.file_type,
                "report_date": r.report_date.isoformat() if r.report_date else None,
                "processing_status": r.processing_status,
                "warnings": r.extraction_warnings,
            }
            for r in reports
        ]

    @tool
    def get_lab_values(test_name: Optional[str] = None) -> list[dict[str, Any]]:
        """Retrieve exact lab measurement values for the current patient from the database."""
        measurements = crud.get_patient_lab_values(db, patient_id=patient_id, test_name=test_name)
        return [
            {
                "report_id": m.report_id,
                "test_name": m.test_name,
                "test_value": m.test_value,
                "test_value_text": m.test_value_text,
                "unit": m.unit,
                "reference_range": m.reference_range,
                "abnormality_flag": m.abnormality_flag,
                "needs_verification": m.needs_verification,
            }
            for m in measurements
        ]

    @tool(args_schema=_CompareReportsInput)
    def compare_reports(report_ids: Optional[list[int]] = None) -> dict[str, Any]:
        """Compare two or more historical reports for the current patient and calculate changes."""
        try:
            ids = report_ids if report_ids else None
            return compare_patient_reports(db, patient_id=patient_id, report_ids=ids)
        except ValueError as exc:
            return {"error": str(exc)}

    @tool
    def run_eda(test_name: Optional[str] = None) -> dict[str, Any]:
        """Run exploratory data analysis (averages, min, max, trends, unusual values) on the patient's measurements."""
        try:
            return summarize_patient_measurements(db, patient_id=patient_id, test_name=test_name)
        except ValueError as exc:
            return {"error": str(exc)}

    @tool
    def search_medical_knowledge(query: str) -> dict[str, Any]:
        """Search trusted medical reference documents (MedlinePlus, etc.) using semantic vector search."""
        try:
            return rag_retriever(query)
        except Exception as exc:
            return {"available": False, "error": str(exc), "results": []}

    @tool(args_schema=_RunMLPredictionInput)
    def run_ml_prediction(model_name: str, input_data_json: str) -> dict[str, Any]:
        """Run a supported trained Scikit-learn ML prediction model when explicitly requested."""
        if ml_predictor is None:
            return {
                "available": False,
                "message": "No trained ML model is available yet for this prediction task.",
            }
        try:
            input_data = json.loads(input_data_json) if input_data_json else {}
        except json.JSONDecodeError as exc:
            return {"available": False, "error": f"Invalid JSON for input_data_json: {exc}"}
        return ml_predictor(model_name, input_data)

    return [
        get_patient_reports,
        get_lab_values,
        compare_reports,
        run_eda,
        search_medical_knowledge,
        run_ml_prediction,
    ]
