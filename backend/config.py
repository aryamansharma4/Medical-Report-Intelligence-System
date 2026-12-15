from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application configuration loaded from environment variables / .env file."""

    app_name: str = "Medical Report Intelligence System"
    app_env: str = "development"
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_origin: str = "http://localhost:5173"

    # Database (configured in Phase 2)
    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/medical_ai"

    # Gemini AI (configured in Phase 5/6)
    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "models/text-embedding-004"

    # Storage paths
    upload_dir: str = str(BASE_DIR / "storage" / "uploads")
    processed_dir: str = str(BASE_DIR / "storage" / "processed")

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
