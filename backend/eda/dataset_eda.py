from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd


def load_dataset_dataframe(file_path: str | Path) -> pd.DataFrame:
    """Load a CSV, Excel, or NHANES SAS (.xpt) dataset into a DataFrame."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Dataset file not found: {path}")

    ext = path.suffix.lower()
    if ext == ".csv":
        return pd.read_csv(path)
    if ext in {".xls", ".xlsx"}:
        return pd.read_excel(path)
    if ext == ".xpt":
        return pd.read_sas(path, format="xport")
    raise ValueError(f"Unsupported dataset format '{ext}'. Expected .csv, .xls, .xlsx, or .xpt.")


def analyze_tabular_dataset(
    file_path: str | Path,
    columns: Optional[list[str]] = None,
    bins: int = 10,
) -> dict[str, Any]:
    """Run lightweight EDA (missingness, summary stats, IQR outliers, histogram bins) on a dataset."""
    df = load_dataset_dataframe(file_path)
    if columns:
        missing_cols = [c for c in columns if c not in df.columns]
        if missing_cols:
            raise ValueError(f"Requested columns not found in dataset: {missing_cols}")
        df = df[columns]

    missing_summary = {
        str(col): {
            "missing_count": int(df[col].isna().sum()),
            "missing_percent": round(float(df[col].isna().mean() * 100.0), 2) if len(df) else 0.0,
        }
        for col in df.columns
    }

    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    numeric_summary: dict[str, Any] = {}

    for col in numeric_cols:
        series = df[col].dropna().astype(float)
        if series.empty:
            continue
        q1 = float(series.quantile(0.25))
        q3 = float(series.quantile(0.75))
        iqr = q3 - q1
        lower_bound = q1 - 1.5 * iqr
        upper_bound = q3 + 1.5 * iqr
        outlier_count = int(((series < lower_bound) | (series > upper_bound)).sum())

        counts, edges = np.histogram(series.to_numpy(), bins=min(bins, max(1, series.nunique())))
        numeric_summary[str(col)] = {
            "count": int(len(series)),
            "mean": round(float(series.mean()), 4),
            "std": round(float(series.std(ddof=1)), 4) if len(series) > 1 else 0.0,
            "min": round(float(series.min()), 4),
            "q1": round(q1, 4),
            "median": round(float(series.median()), 4),
            "q3": round(q3, 4),
            "max": round(float(series.max()), 4),
            "iqr_outlier_count": outlier_count,
            "histogram": {
                "counts": [int(c) for c in counts.tolist()],
                "bin_edges": [round(float(e), 4) for e in edges.tolist()],
            },
        }

    return {
        "file": str(Path(file_path).name),
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": [str(c) for c in df.columns],
        "missing_summary": missing_summary,
        "numeric_summary": numeric_summary,
    }
