from pathlib import Path

import fitz  # PyMuPDF
import pandas as pd
import pytesseract
from PIL import Image


def extract_text_from_pdf(file_path: Path) -> tuple[str, list[str]]:
    """Extract text from a PDF using PyMuPDF."""
    warnings: list[str] = []
    pages_text: list[str] = []

    with fitz.open(file_path) as doc:
        for page_num, page in enumerate(doc, start=1):
            text = page.get_text("text").strip()
            if text:
                pages_text.append(text)
            else:
                warnings.append(f"Page {page_num} contained no selectable text (may be scanned).")

    combined = "\n".join(pages_text).strip()
    if not combined:
        warnings.append("No text could be extracted from PDF; OCR may be required.")
    return combined, warnings


def extract_text_from_image(file_path: Path) -> tuple[str, list[str]]:
    """Extract text from a JPG/PNG image using Tesseract OCR."""
    warnings: list[str] = []
    try:
        with Image.open(file_path) as img:
            text = pytesseract.image_to_string(img).strip()
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract OCR executable was not found on PATH. "
            "Install Tesseract OCR to process JPG/PNG medical reports."
        ) from exc

    if not text:
        warnings.append("OCR returned empty text; image quality may be too low.")
    return text, warnings


def extract_dataframe_from_tabular(file_path: Path, file_type: str) -> tuple[pd.DataFrame, list[str]]:
    """Load CSV or Excel files into a cleaned Pandas DataFrame."""
    warnings: list[str] = []
    if file_type == "csv":
        df = pd.read_csv(file_path)
    elif file_type in {"xls", "xlsx"}:
        df = pd.read_excel(file_path)
    else:
        raise ValueError(f"Unsupported tabular file type: {file_type}")

    df = df.dropna(how="all")
    df.columns = [str(col).strip() for col in df.columns]
    if df.empty:
        warnings.append("Tabular file contains no data rows.")
    return df, warnings
