import json
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from backend.config import BASE_DIR

NUMERIC_FEATURES = [
    "time_in_hospital",
    "num_lab_procedures",
    "num_procedures",
    "num_medications",
    "number_outpatient",
    "number_emergency",
    "number_inpatient",
    "number_diagnoses",
]

CATEGORICAL_FEATURES = [
    "age",
    "gender",
    "max_glu_serum",
    "A1Cresult",
    "insulin",
    "change",
    "diabetesMed",
]

ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
DEFAULT_MODEL_DIR = BASE_DIR / "storage" / "processed" / "models"


def preprocess_diabetes_data(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Clean Diabetes 130-US Hospitals data and build binary 30-day readmission target."""
    required = set(ALL_FEATURES + ["readmitted"])
    missing_cols = sorted(required - set(df.columns))
    if missing_cols:
        raise ValueError(f"Dataset is missing required columns: {missing_cols}")

    cleaned = df.replace("?", np.nan).copy()
    cleaned = cleaned.dropna(subset=["readmitted"])

    y = (cleaned["readmitted"].astype(str).str.strip() == "<30").astype(int)
    X = cleaned[ALL_FEATURES].copy()

    for col in NUMERIC_FEATURES:
        X[col] = pd.to_numeric(X[col], errors="coerce")
    for col in CATEGORICAL_FEATURES:
        X[col] = X[col].astype("object")

    return X, y


def build_readmission_pipeline() -> Pipeline:
    """Create a Scikit-learn preprocessing + LogisticRegression pipeline."""
    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ]
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, NUMERIC_FEATURES),
            ("cat", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )

    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("classifier", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )


def train_readmission_model(
    csv_path: str | Path,
    model_dir: Optional[str | Path] = None,
) -> dict[str, Any]:
    """Train, evaluate, and save the 30-day diabetes hospital readmission model."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Training dataset not found: {path}")

    df = pd.read_csv(path)
    X, y = preprocess_diabetes_data(df)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    pipeline = build_readmission_pipeline()
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    y_prob = pipeline.predict_proba(X_test)[:, 1]

    metrics = {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_prob)), 4),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "positive_rate_test": round(float(y_test.mean()), 4),
    }

    target_dir = Path(model_dir or DEFAULT_MODEL_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    model_path = target_dir / "diabetes_readmission.joblib"
    meta_path = target_dir / "diabetes_readmission_meta.json"

    joblib.dump(pipeline, model_path)
    metadata = {
        "model_name": "diabetes_readmission",
        "algorithm": "LogisticRegression (class_weight=balanced)",
        "features": ALL_FEATURES,
        "metrics": metrics,
        "limitations": (
            "Experimental model trained on historical 1999-2008 US hospital encounters; "
            "not a clinical diagnosis or treatment decision."
        ),
    }
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return {"model_path": str(model_path), "metadata_path": str(meta_path), **metadata}


def predict_readmission(
    input_data: dict[str, Any],
    model_dir: Optional[str | Path] = None,
) -> dict[str, Any]:
    """Load saved readmission model and predict 30-day readmission risk."""
    target_dir = Path(model_dir or DEFAULT_MODEL_DIR)
    model_path = target_dir / "diabetes_readmission.joblib"
    meta_path = target_dir / "diabetes_readmission_meta.json"

    if not model_path.exists():
        return {
            "available": False,
            "message": "Trained diabetes_readmission model not found. Train the model first.",
        }

    pipeline = joblib.load(model_path)
    metadata = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    row = {feat: input_data.get(feat, np.nan) for feat in ALL_FEATURES}
    input_df = pd.DataFrame([row])
    for col in NUMERIC_FEATURES:
        input_df[col] = pd.to_numeric(input_df[col], errors="coerce")

    prob = float(pipeline.predict_proba(input_df)[0, 1])
    pred = int(pipeline.predict(input_df)[0])

    return {
        "available": True,
        "model_name": "diabetes_readmission",
        "predicted_readmission_30d": bool(pred),
        "probability_30d_readmission": round(prob, 4),
        "metrics": metadata.get("metrics"),
        "disclaimer": metadata.get(
            "limitations",
            "Experimental ML prediction only; not a confirmed medical diagnosis.",
        ),
    }
