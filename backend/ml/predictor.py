from typing import Any

from backend.ml.readmission_model import predict_readmission


SUPPORTED_MODELS = ("diabetes_readmission",)


def run_supported_prediction(model_name: str, input_data: dict[str, Any]) -> dict[str, Any]:
    """Dispatch a prediction request to a supported trained ML model."""
    normalized = (model_name or "").strip().lower()
    if normalized in {"diabetes_readmission", "readmission", "diabetes"}:
        return predict_readmission(input_data)

    return {
        "available": False,
        "message": (
            f"Unsupported ML model '{model_name}'. "
            f"Supported models: {', '.join(SUPPORTED_MODELS)}."
        ),
    }
