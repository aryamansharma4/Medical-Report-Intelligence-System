from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.ai.router import run_ai_router
from backend.database.connection import get_db

router = APIRouter(tags=["AI Chatbot"])


class ChatTurn(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    patient_id: int
    question: str = Field(..., min_length=1)
    history: Optional[list[ChatTurn]] = None


@router.post("/chat")
def chat_endpoint(payload: ChatRequest, db: Session = Depends(get_db)):
    try:
        history_dicts = [t.model_dump() for t in payload.history] if payload.history else None
        return run_ai_router(
            db=db,
            patient_id=payload.patient_id,
            question=payload.question,
            history=history_dicts,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI router error: {exc}",
        ) from exc
