from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from backend.config import BASE_DIR, settings
from backend.database.connection import Base, get_db
from backend.main import app
from backend.ml.predictor import run_supported_prediction


def _create_test_session_factory(tmp_path: Path):
    db_file = tmp_path / "test_e2e.db"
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


def test_end_to_end_multi_report_eda_comparison_and_isolation(tmp_path: Path, monkeypatch) -> None:
    SessionLocal = _create_test_session_factory(tmp_path)

    def _override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "processed_dir", str(tmp_path / "processed"))
    app.dependency_overrides[get_db] = _override_get_db

    try:
        client = TestClient(app)

        # 1. Create a synthetic patient and a separate patient
        p1 = client.post(
            "/patients",
            json={"patient_code": "SYN-E2E-1", "full_name": "Synthetic Demo", "is_synthetic": True},
        ).json()
        p2 = client.post(
            "/patients",
            json={"patient_code": "REAL-E2E-2", "full_name": "Other Patient", "is_synthetic": False},
        ).json()

        # 2. Upload two historical synthetic reports for p1
        jan_csv = (
            BASE_DIR / "data" / "processed" / "synthetic_samples" / "synthetic_lab_2026_01.csv"
        ).read_bytes()
        mar_csv = (
            BASE_DIR / "data" / "processed" / "synthetic_samples" / "synthetic_lab_2026_03.csv"
        ).read_bytes()

        r1 = client.post(
            "/reports/upload",
            data={"patient_id": str(p1["id"]), "report_date": "2026-01-15"},
            files={"file": ("synthetic_lab_2026_01.csv", jan_csv, "text/csv")},
        )
        r2 = client.post(
            "/reports/upload",
            data={"patient_id": str(p1["id"]), "report_date": "2026-03-15"},
            files={"file": ("synthetic_lab_2026_03.csv", mar_csv, "text/csv")},
        )
        assert r1.status_code == 201
        assert r2.status_code == 201

        # 3. Verify EDA & historical comparison for p1
        eda_res = client.get(f"/patients/{p1['id']}/eda")
        assert eda_res.status_code == 200
        assert eda_res.json()["tests"]["Haemoglobin"]["latest_value"] == 11.6

        cmp_res = client.get(f"/patients/{p1['id']}/reports/compare")
        assert cmp_res.status_code == 200
        by_test = {c["test_name"]: c for c in cmp_res.json()["comparisons"]}
        assert by_test["Haemoglobin"]["trend"] == "decreased"
        assert by_test["Fasting Glucose"]["trend"] == "increased"

        # 4. Verify strict patient isolation for p2
        r1_id = r1.json()["report_id"]
        assert client.get(f"/patients/{p2['id']}/reports/{r1_id}/measurements").status_code == 404
        assert client.get(f"/patients/{p2['id']}/eda").json()["tests"] == {}
    finally:
        app.dependency_overrides.clear()


def test_trained_diabetes_readmission_model_if_present() -> None:
    model_file = BASE_DIR / "storage" / "processed" / "models" / "diabetes_readmission.joblib"
    if not model_file.exists():
        return
    res = run_supported_prediction(
        "diabetes_readmission",
        {
            "time_in_hospital": 6,
            "num_lab_procedures": 45,
            "num_medications": 15,
            "number_inpatient": 1,
            "age": "[60-70)",
            "insulin": "Steady",
        },
    )
    assert res["available"] is True
    assert 0.0 <= res["probability_30d_readmission"] <= 1.0
