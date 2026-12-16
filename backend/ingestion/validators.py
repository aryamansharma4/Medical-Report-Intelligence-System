import re
import uuid
from pathlib import Path

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".csv", ".xls", ".xlsx"}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


def validate_upload(filename: str, size_bytes: int) -> str:
    """Validate uploaded filename extension and size; return normalized file type."""
    if not filename:
        raise ValueError("Uploaded file must have a valid filename.")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValueError(f"Unsupported file type '{ext}'. Allowed types: {allowed}")

    if size_bytes <= 0:
        raise ValueError("Uploaded file is empty.")

    if size_bytes > MAX_FILE_SIZE_BYTES:
        max_mb = MAX_FILE_SIZE_BYTES // (1024 * 1024)
        raise ValueError(f"File exceeds maximum allowed size of {max_mb} MB.")

    return ext.lstrip(".")


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal and unsafe characters from a filename."""
    base_name = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]", "_", base_name)


def save_uploaded_file(file_bytes: bytes, original_filename: str, upload_dir: str) -> Path:
    """Persist the raw uploaded file under storage/uploads/ with a unique prefix."""
    target_dir = Path(upload_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(original_filename)
    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    dest = target_dir / unique_name
    dest.write_bytes(file_bytes)
    return dest
