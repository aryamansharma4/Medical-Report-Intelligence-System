from pathlib import Path

import pandas as pd
import pytest

from backend.config import BASE_DIR
from backend.ml.predictor import run_supported_prediction
from backend.ml.readmission_model import (
    ALL_FEATURES,
    predict_readmission,
    preprocess_diabetes_data,
    train_readmission_model,
)


def test_preprocess_diabetes_data_missing_columns() -> None:
    df = pd.DataFrame({"time_in_hospital": [3], "readmitted": ["NO"]})
    with pytest.raises(ValueError, match="missing required columns"):
        preprocess_diabetes_data(df)


def test_train_evaluate_save_and_predict_synthetic_cohort(tmp_path: Path) -> None:
    rows = []
    for i in range(40):
        is_pos = i % 4 == 0
        rows.append(
            {
                "time_in_hospital": 8 if is_pos else 2,
                "num_lab_procedures": 55 if is_pos else 25,
                "num_procedures": 2 if is_pos else 0,
                "num_medications": 20 if is_pos else 8,
                "number_outpatient": 1 if is_pos else 0,
                "number_emergency": 2 if is_pos else 0,
                "number_inpatient": 3 if is_pos else 0,
                "number_diagnoses": 9 if is_pos else 4,
                "age": "[70-80)" if is_pos else "[40-50)",
                "gender": "Female" if i % 2 == 0 else "Male",
                "max_glu_serum": ">200" if is_pos else "None",
                "A1Cresult": ">8" if is_pos else "Norm",
                "insulin": "Up" if is_pos else "No",
                "change": "Ch" if is_pos else "No",
                "diabetesMed": "Yes",
                "readmitted": "<30" if is_pos else "NO",
            }
        )

    csv_path = tmp_path / "synthetic_diabetes.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    summary = train_readmission_model(csv_path=csv_path, model_dir=tmp_path / "models")
    assert Path(summary["model_path"]).exists()
    assert Path(summary["metadata_path"]).exists()
    assert 0.0 <= summary["metrics"]["roc_auc"] <= 1.0

    pred = predict_readmission(
        {
            "time_in_hospital": 9,
            "num_lab_procedures": 60,
            "num_medications": 22,
            "number_inpatient": 3,
            "age": "[70-80)",
            "insulin": "Up",
        },
        model_dir=tmp_path / "models",
    )
    assert pred["available"] is True
    assert 0.0 <= pred["probability_30d_readmission"] <= 1.0
    assert "disclaimer" in pred


def test_unsupported_ml_model_returns_unavailable() -> None:
    res = run_supported_prediction("unknown_cancer_model", {"age": 50})
    assert res["available"] is False
    assert "Unsupported ML model" in res["message"]
