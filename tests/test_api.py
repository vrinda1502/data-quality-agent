from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from agent.main import app
from agent.validator import QualityReport

client = TestClient(app)

MOCK_REPORT = QualityReport(
    table_name="orders",
    total_rows=500,
    issues=[],
    overall_score=95.0,
    summary="Table looks clean.",
    source="llm",
)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_check_quality_success():
    with patch("agent.main.check_quality", return_value=MOCK_REPORT):
        r = client.post("/check-quality", json={"table_name": "orders"})
    assert r.status_code == 200
    data = r.json()
    assert data["overall_score"] == 95.0
    assert data["source"] == "llm"


def test_check_quality_bad_table_name():
    with patch("agent.main.check_quality", side_effect=ValueError("Invalid table name")):
        r = client.post("/check-quality", json={"table_name": "bad; DROP TABLE"})
    assert r.status_code == 400


def test_check_quality_env_error():
    with patch("agent.main.check_quality", side_effect=EnvironmentError("SNOWFLAKE_ACCOUNT not set")):
        r = client.post("/check-quality", json={"table_name": "orders"})
    assert r.status_code == 503


def test_check_quality_missing_body():
    r = client.post("/check-quality", json={})
    assert r.status_code == 422
