import json
from typing import Any, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from sqlalchemy.orm import Session

from backend.ai.tools import build_patient_tools
from backend.config import settings
from backend.database import crud

SYSTEM_PROMPT = """You are a helpful Medical Report Intelligence Assistant.
Follow these strict rules:
1. Use the provided tools to retrieve exact patient lab values, reports, comparisons, EDA, ML predictions, and trusted medical knowledge.
2. Never invent or guess missing lab values, reference ranges, or causes of lab changes from limited data.
3. Never diagnose patients autonomously, prescribe medications, or give treatment decisions.
4. Always cite source titles/URLs when using retrieved medical knowledge, and remind the user to consult a qualified healthcare professional for clinical decisions.
5. If a requested ML model or medical reference is unavailable, state that clearly."""


def get_gemini_chat_model(
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> ChatGoogleGenerativeAI:
    """Create a configured Gemini chat model for LangChain tool calling."""
    resolved_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
    if not resolved_key or resolved_key == "your_gemini_api_key_here":
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Add a valid Gemini API key to .env."
        )
    resolved_model = model or settings.gemini_chat_model
    return ChatGoogleGenerativeAI(
        model=resolved_model,
        google_api_key=resolved_key,
        temperature=0.1,
    )


def _extract_sources_from_tool_output(tool_name: str, output: Any) -> list[dict[str, Any]]:
    if tool_name != "search_medical_knowledge" or not isinstance(output, dict):
        return []
    sources: list[dict[str, Any]] = []
    for item in output.get("results", []):
        sources.append(
            {
                "title": item.get("title"),
                "source": item.get("source"),
                "source_url": item.get("source_url"),
            }
        )
    return sources


def run_ai_router(
    db: Session,
    patient_id: int,
    question: str,
    history: Optional[list[dict[str, str]]] = None,
    llm=None,
    rag_retriever=None,
    ml_predictor=None,
    max_iterations: int = 5,
) -> dict[str, Any]:
    """Route a user question through Gemini LLM tool calling and return a grounded response."""
    patient = crud.get_patient(db, patient_id)
    if not patient:
        raise ValueError(f"Patient with id={patient_id} not found.")

    tool_kwargs: dict[str, Any] = {"db": db, "patient_id": patient_id, "ml_predictor": ml_predictor}
    if rag_retriever is not None:
        tool_kwargs["rag_retriever"] = rag_retriever

    tools = build_patient_tools(**tool_kwargs)
    tools_by_name = {t.name: t for t in tools}

    chat_model = llm or get_gemini_chat_model()
    model_with_tools = chat_model.bind_tools(tools)

    messages: list[Any] = [SystemMessage(content=SYSTEM_PROMPT)]
    for turn in history or []:
        role = turn.get("role", "user")
        content = turn.get("content", "")
        if role == "assistant":
            messages.append(AIMessage(content=content))
        else:
            messages.append(HumanMessage(content=content))
    messages.append(HumanMessage(content=question))

    tools_used: list[str] = []
    sources: list[dict[str, Any]] = []

    for _ in range(max_iterations):
        response = model_with_tools.invoke(messages)
        messages.append(response)

        tool_calls = getattr(response, "tool_calls", None) or []
        if not tool_calls:
            answer_text = response.content if isinstance(response.content, str) else str(response.content)
            return {
                "patient_id": patient_id,
                "answer": answer_text,
                "tools_used": tools_used,
                "sources": sources,
            }

        for call in tool_calls:
            name = call["name"]
            args = call.get("args") or {}
            call_id = call.get("id", name)

            tool_fn = tools_by_name.get(name)
            if tool_fn is None:
                result: Any = {"error": f"Unknown tool '{name}'."}
            else:
                result = tool_fn.invoke(args)
                tools_used.append(name)
                sources.extend(_extract_sources_from_tool_output(name, result))

            messages.append(
                ToolMessage(
                    content=json.dumps(result, default=str),
                    name=name,
                    tool_call_id=call_id,
                )
            )

    return {
        "patient_id": patient_id,
        "answer": "I reached the maximum tool-calling steps before completing the response. Please rephrase your question.",
        "tools_used": tools_used,
        "sources": sources,
    }
