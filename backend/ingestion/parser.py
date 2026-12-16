import re
from datetime import date, datetime
from typing import Any, Optional

import pandas as pd


# Matches lines like: "Haemoglobin: 11.4 g/dL (12.0 - 15.5)" or "Glucose  105 mg/dL  70-100"
_LINE_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z][A-Za-z0-9\s\-/()%]{1,60}?)\s*[:\-]\s*"
    r"(?P<value>-?\d+(?:\.\d+)?)\s*"
    r"(?P<unit>[A-Za-z/%µμ0-9\^\.\-\*]+(?:/[A-Za-z0-9\.\^]+)?)?"
    r"(?:\s*\(?\s*(?:ref(?:erence)?\s*(?:range)?\s*[:\-]?)?\s*"
    r"(?P<range>\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?)\s*\)?)?$",
    re.IGNORECASE,
)

_RANGE_PATTERN = re.compile(r"^\s*(?P<low>-?\d+(?:\.\d+)?)\s*[-–]\s*(?P<high>-?\d+(?:\.\d+)?)\s*$")
_DATE_PATTERN = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b")
_METADATA_PREFIXES = (
    "date",
    "report date",
    "sample date",
    "collected",
    "patient",
    "patient id",
    "name",
    "age",
    "sex",
    "gender",
    "doctor",
    "physician",
    "lab id",
)


def determine_abnormality(value: Optional[float], reference_range: Optional[str]) -> Optional[str]:
    """Return 'low', 'high', or 'normal' only when value and numeric range are reliably parsed."""
    if value is None or not reference_range:
        return None
    match = _RANGE_PATTERN.match(reference_range)
    if not match:
        return None
    low = float(match.group("low"))
    high = float(match.group("high"))
    if low > high:
        return None
    if value < low:
        return "low"
    if value > high:
        return "high"
    return "normal"


def extract_report_date_from_text(text: str) -> Optional[date]:
    """Attempt to extract an explicit report date (YYYY-MM-DD or DD/MM/YYYY) from text."""
    match = _DATE_PATTERN.search(text)
    if not match:
        return None
    raw = match.group(1)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def parse_measurements_from_text(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse structured lab measurement rows from extracted PDF/OCR text."""
    measurements: list[dict[str, Any]] = []
    warnings: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or _DATE_PATTERN.search(line):
            continue
        match = _LINE_PATTERN.match(line)
        if not match:
            continue

        test_name = match.group("name").strip()
        if test_name.lower() in _METADATA_PREFIXES:
            continue
        raw_val = match.group("value").strip()
        unit = match.group("unit").strip() if match.group("unit") else None
        ref_range = match.group("range").strip() if match.group("range") else None

        try:
            num_val: Optional[float] = float(raw_val)
        except ValueError:
            num_val = None

        flag = determine_abnormality(num_val, ref_range)
        needs_verification = num_val is None or unit is None or ref_range is None

        measurements.append(
            {
                "test_name": test_name,
                "test_value": num_val,
                "test_value_text": raw_val,
                "unit": unit,
                "reference_range": ref_range,
                "abnormality_flag": flag,
                "needs_verification": needs_verification,
            }
        )

    if not measurements:
        warnings.append("No structured lab measurements matched standard patterns; manual review recommended.")

    return measurements, warnings


def _find_column(columns: list[str], candidates: tuple[str, ...]) -> Optional[str]:
    lower_map = {col.lower(): col for col in columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    return None


def parse_measurements_from_dataframe(df: pd.DataFrame) -> tuple[list[dict[str, Any]], list[str]]:
    """Normalize lab measurements from a CSV/Excel DataFrame without guessing missing values."""
    warnings: list[str] = []
    cols = list(df.columns)

    name_col = _find_column(cols, ("test_name", "test", "parameter", "analyte", "measurement"))
    val_col = _find_column(cols, ("test_value", "value", "result", "reading"))
    unit_col = _find_column(cols, ("unit", "units"))
    range_col = _find_column(cols, ("reference_range", "ref_range", "normal_range", "range"))

    if not name_col or not val_col:
        warnings.append(
            "Tabular file does not contain recognizable test name/value columns "
            "(expected e.g. 'test_name' and 'test_value')."
        )
        return [], warnings

    measurements: list[dict[str, Any]] = []
    for idx, row in df.iterrows():
        raw_name = row.get(name_col)
        if pd.isna(raw_name) or not str(raw_name).strip():
            warnings.append(f"Row {idx + 1}: missing test_name; skipped.")
            continue

        test_name = str(raw_name).strip()
        raw_val = row.get(val_col)
        num_val: Optional[float] = None
        val_text: Optional[str] = None
        needs_verification = False

        if pd.isna(raw_val) or str(raw_val).strip() == "":
            needs_verification = True
            warnings.append(f"Row {idx + 1} ({test_name}): missing test value; flagged for verification.")
        else:
            val_text = str(raw_val).strip()
            try:
                num_val = float(raw_val)
            except (TypeError, ValueError):
                needs_verification = True
                warnings.append(
                    f"Row {idx + 1} ({test_name}): non-numeric value '{val_text}'; flagged for verification."
                )

        unit = None
        if unit_col and not pd.isna(row.get(unit_col)):
            unit = str(row.get(unit_col)).strip() or None

        ref_range = None
        if range_col and not pd.isna(row.get(range_col)):
            ref_range = str(row.get(range_col)).strip() or None

        if unit is None or ref_range is None:
            needs_verification = True

        flag = determine_abnormality(num_val, ref_range)
        measurements.append(
            {
                "test_name": test_name,
                "test_value": num_val,
                "test_value_text": val_text,
                "unit": unit,
                "reference_range": ref_range,
                "abnormality_flag": flag,
                "needs_verification": needs_verification,
            }
        )

    return measurements, warnings
