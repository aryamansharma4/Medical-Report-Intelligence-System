import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, ToolMessage
from langchain_google_genai._function_utils import convert_to_genai_function_declarations
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.ai.router import get_gemini_chat_model, run_ai_router
from backend.ai.tools import build_patient_tools
from backend.database import crud
from backend.database.connection import Base, get_db
from backend.main import app


class _FakeToolCallingLLM:
    """Simulates Gemini tool-calling responses without requiring a live API call."""

    def __init__(self, script_fn):
        self._script_fn = script_fn
        self._bound_tools = []

    def bind_tools(self, tools):
        self._bound_tools = tools
        return self

    def invoke(self, messages):
        return self._script_fn(messages)


def _create_test_session_factory(tmp_path: Path):
    db_file = tmp_path / "test_ai.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def test_gemini_chat_model_requires_api_key() -> None:
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_gemini_chat_model(api_key="")


def test_gemini_tool_schemas_include_array_item_types() -> None:
    tools = build_patient_tools(db=object(), patient_id=1)
    genai_tools = convert_to_genai_function_declarations(tools)
    declarations = [
        declaration
        for genai_tool in genai_tools
        for declaration in genai_tool.function_declarations or []
    ]

    assert {declaration.name for declaration in declarations} == {
        "get_patient_reports",
        "get_lab_values",
        "compare_reports",
        "run_eda",
        "search_medical_knowledge",
        "run_ml_prediction",
    }

    compare_reports = next(d for d in declarations if d.name == "compare_reports")
    report_ids = compare_reports.parameters.properties["report_ids"]
    assert report_ids.type.name == "ARRAY"
    assert report_ids.items is not None
    assert report_ids.items.type.name == "INTEGER"


def test_router_single_tool_patient_lab_query_and_isolation(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        p1 = crud.create_patient(db, patient_code="AI-P1")
        p2 = crud.create_patient(db, patient_code="AI-P2")
        r1 = crud.create_report(db, p1.id, "r1.pdf", "s/r1.pdf", "pdf", date(2026, 11, 1), "completed")
        r2 = crud.create_report(db, p2.id, "r2.pdf", "s/r2.pdf", "pdf", date(2026, 11, 2), "completed")
        crud.add_lab_measurement(db, r1.id, p1.id, "Haemoglobin", 11.4, "11.4", "g/dL", "12.0 - 15.5", "low")
        crud.add_lab_measurement(db, r2.id, p2.id, "Haemoglobin", 16.0, "16.0", "g/dL", "13.5 - 17.5", "normal")

        def script(messages):
            tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
            if not tool_msgs:
                return AIMessage(
                    content="",
                    tool_calls=[{"name": "get_lab_values", "args": {"test_name": "Haemoglobin"}, "id": "call_1"}],
                )
            data = json.loads(tool_msgs[-1].content)
            assert len(data) == 1
            assert data[0]["test_value"] == 11.4  # Strictly isolated to p1
            return AIMessage(content="Your latest Haemoglobin level is 11.4 g/dL (flagged low). Please consult your doctor.")

        res = run_ai_router(
            db=db,
            patient_id=p1.id,
            question="What is my latest haemoglobin level?",
            llm=_FakeToolCallingLLM(script),
        )
        assert res["tools_used"] == ["get_lab_values"]
        assert "11.4" in res["answer"]
    finally:
        db.close()


def test_router_reports_eda_and_incomplete_information(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        patient = crud.create_patient(db, patient_code="AI-EDA")
        report_1 = crud.create_report(
            db,
            patient.id,
            "r1.pdf",
            "s/r1.pdf",
            "pdf",
            date(2026, 10, 1),
            "needs_review",
            extraction_warnings=["Reference range is missing."],
        )
        report_2 = crud.create_report(
            db, patient.id, "r2.pdf", "s/r2.pdf", "pdf", date(2026, 11, 1), "completed"
        )
        crud.add_lab_measurement(
            db, report_1.id, patient.id, "Haemoglobin", 10.0, "10.0", "g/dL", None, "low"
        )
        crud.add_lab_measurement(
            db, report_2.id, patient.id, "Haemoglobin", 14.0, "14.0", "g/dL", "12.0 - 15.5", "normal"
        )

        def script(messages):
            tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
            if not tool_msgs:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "get_patient_reports", "args": {}, "id": "reports"},
                        {"name": "get_lab_values", "args": {"test_name": "Haemoglobin"}, "id": "labs"},
                        {"name": "run_eda", "args": {"test_name": "Haemoglobin"}, "id": "eda"},
                    ],
                )

            tool_outputs = {m.name: json.loads(m.content) for m in tool_msgs}
            reports = tool_outputs["get_patient_reports"]
            incomplete_report = next(r for r in reports if r["filename"] == "r1.pdf")
            assert incomplete_report["warnings"] == ["Reference range is missing."]
            assert len(tool_outputs["get_lab_values"]) == 2
            eda = tool_outputs["run_eda"]
            assert eda["tests"]["Haemoglobin"]["mean"] == 12.0
            assert eda["unusual_values"][0]["flag"] == "low"
            return AIMessage(content="There is one missing reference range and one low result.")

        result = run_ai_router(
            db=db,
            patient_id=patient.id,
            question="Summarize my reports and average haemoglobin values.",
            llm=_FakeToolCallingLLM(script),
        )
        assert set(result["tools_used"]) == {"get_patient_reports", "get_lab_values", "run_eda"}
    finally:
        db.close()


def test_router_multi_tool_compare_and_rag(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        p1 = crud.create_patient(db, patient_code="AI-MULTI-1")
        r1 = crud.create_report(db, p1.id, "r1.pdf", "s/r1.pdf", "pdf", date(2026, 10, 1), "completed")
        r2 = crud.create_report(db, p1.id, "r2.pdf", "s/r2.pdf", "pdf", date(2026, 11, 1), "completed")
        crud.add_lab_measurement(db, r1.id, p1.id, "Haemoglobin", 13.0, "13.0", "g/dL", "12.0 - 15.5", "normal")
        crud.add_lab_measurement(db, r2.id, p1.id, "Haemoglobin", 11.2, "11.2", "g/dL", "12.0 - 15.5", "low")

        def fake_rag(query: str):
            return {
                "query": query,
                "available": True,
                "results": [
                    {
                        "chunk_text": "Low haemoglobin can be associated with anemia.",
                        "title": "Anemia",
                        "source": "MedlinePlus",
                        "source_url": "https://medlineplus.gov/anemia.html",
                    }
                ],
            }

        def script(messages):
            tool_msgs = [m for m in messages if isinstance(m, ToolMessage)]
            if not tool_msgs:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "compare_reports",
                            "args": {"report_ids": [r1.id, r2.id]},
                            "id": "c1",
                        },
                        {"name": "search_medical_knowledge", "args": {"query": "low haemoglobin"}, "id": "c2"},
                    ],
                )
            tool_outputs = {m.name: json.loads(m.content) for m in tool_msgs}
            assert tool_outputs["compare_reports"]["report_ids"] == [r1.id, r2.id]
            return AIMessage(
                content="Your Haemoglobin decreased from 13.0 to 11.2 g/dL (-1.8 g/dL). MedlinePlus notes low haemoglobin can be associated with anemia; please consult a clinician."
            )

        res = run_ai_router(
            db=db,
            patient_id=p1.id,
            question="Compare my last two reports and explain what low haemoglobin means.",
            llm=_FakeToolCallingLLM(script),
            rag_retriever=fake_rag,
        )
        assert set(res["tools_used"]) == {"compare_reports", "search_medical_knowledge"}
        assert len(res["sources"]) == 1
        assert res["sources"][0]["source"] == "MedlinePlus"
    finally:
        db.close()


def test_chat_endpoint_validates_patient(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        res = client.post("/chat", json={"patient_id": 9999, "question": "Hello"})
        assert res.status_code == 404
    finally:
        app.dependency_overrides.clear()
