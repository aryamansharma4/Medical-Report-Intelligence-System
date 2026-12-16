from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from backend.config import BASE_DIR
from backend.database import crud
from backend.database.connection import Base, get_db
from backend.eda.charts import save_trend_chart
from backend.eda.dataset_eda import analyze_tabular_dataset
from backend.eda.patient_eda import compare_patient_reports, summarize_patient_measurements
from backend.main import app


def _create_test_session_factory(tmp_path: Path):
    db_file = tmp_path / "test_eda.db"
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


def test_patient_eda_summary_and_comparison(tmp_path: Path) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)
    db: Session = SessionLocal()
    try:
        patient = crud.create_patient(db, patient_code="PAT-EDA-1", full_name="EDA Patient")
        r1 = crud.create_report(
            db, patient.id, "jan.pdf", "storage/uploads/jan.pdf", "pdf", date(2026, 1, 10), "completed"
        )
        r2 = crud.create_report(
            db, patient.id, "feb.pdf", "storage/uploads/feb.pdf", "pdf", date(2026, 2, 10), "completed"
        )

        crud.add_lab_measurement(db, r1.id, patient.id, "Haemoglobin", 12.5, "12.5", "g/dL", "12.0 - 15.5", "normal")
        crud.add_lab_measurement(db, r2.id, patient.id, "Haemoglobin", 11.0, "11.0", "g/dL", "12.0 - 15.5", "low")
        crud.add_lab_measurement(db, r1.id, patient.id, "Glucose", 95.0, "95.0", "mg/dL", "70 - 100", "normal")
        crud.add_lab_measurement(db, r2.id, patient.id, "Glucose", 112.0, "112.0", "mg/dL", "70 - 100", "high")

        summary = summarize_patient_measurements(db, patient.id)
        hb = summary["tests"]["Haemoglobin"]
        assert hb["count"] == 2
        assert hb["min"] == 11.0
        assert hb["max"] == 12.5
        assert hb["mean"] == 11.75
        assert len(summary["unusual_values"]) == 2  # Haemoglobin low + Glucose high

        comparison = compare_patient_reports(db, patient.id, report_ids=[r1.id, r2.id])
        by_test = {c["test_name"]: c for c in comparison["comparisons"]}
        assert by_test["Haemoglobin"]["delta"] == -1.5
        assert by_test["Haemoglobin"]["trend"] == "decreased"
        assert by_test["Glucose"]["delta"] == 17.0
        assert by_test["Glucose"]["trend"] == "increased"

        chart_path = save_trend_chart(
            "Haemoglobin",
            hb["chart_series"]["labels"],
            hb["chart_series"]["values"],
            tmp_path / "hb_trend.png",
            unit="g/dL",
        )
        assert chart_path.exists()
    finally:
        db.close()


def test_real_nhanes_xpt_eda_if_present() -> None:
    nhanes_glu = BASE_DIR / "data" / "raw" / "nhanes" / "GLU_J.xpt"
    if not nhanes_glu.exists():
        return
    result = analyze_tabular_dataset(nhanes_glu, columns=["SEQN", "LBXGLU"])
    assert result["row_count"] > 0
    assert "LBXGLU" in result["numeric_summary"]
    assert result["missing_summary"]["LBXGLU"]["missing_count"] >= 0


def test_eda_api_endpoints_and_path_safety(tmp_path: Path) -> None:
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
        p = client.post("/patients", json={"patient_code": "API-EDA-1"}).json()
        res = client.get(f"/patients/{p['id']}/eda")
        assert res.status_code == 200
        assert res.json()["tests"] == {}

        # Path traversal outside data/ and storage/ must be rejected
        bad = client.post("/datasets/analyze", json={"file_path": "C:/Windows/System32/drivers/etc/hosts"})
        assert bad.status_code == 400
    finally:
        app.dependency_overrides.clear()
