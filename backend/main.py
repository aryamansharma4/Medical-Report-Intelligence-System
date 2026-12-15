from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="AI-powered Medical Report Intelligence System API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return basic service health and environment metadata."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
    }
