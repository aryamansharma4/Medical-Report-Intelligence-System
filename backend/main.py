from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.ai.routes import router as ai_router
from backend.config import settings
from backend.database.connection import init_db
from backend.eda.routes import router as eda_router
from backend.ingestion.routes import router as ingestion_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database tables on application startup."""
    init_db()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="AI-powered Medical Report Intelligence System API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(ingestion_router)
app.include_router(eda_router)
app.include_router(ai_router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return basic service health and environment metadata."""
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
    }
