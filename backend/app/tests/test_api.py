import os
import sys
import pytest
from fastapi.testclient import TestClient

os.environ["DATABASE_URL"] = "sqlite:///./test_modelwatch.db"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.main import app
from app.database.base import Base
from app.database.session import SessionLocal, engine
from app.models.models import AuditEvent

client = TestClient(app)


@pytest.fixture(autouse=True, scope="module")
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
    if os.path.exists("test_modelwatch.db"):
        try:
            os.remove("test_modelwatch.db")
        except OSError:
            pass


def _register_and_headers(email: str, org: str):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Test Engineer", "password": "Password123!", "organization_name": org},
    )
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, res.json()


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_full_reliability_workflow_and_audit_verification():
    headers, reg = _register_and_headers("alice@modelwatch.dev", "Alice AI Labs")

    # /auth/me
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "alice@modelwatch.dev"

    # Demo project & model are automatically provisioned
    projects = client.get("/api/v1/projects", headers=headers)
    assert projects.status_code == 200
    assert len(projects.json()) >= 1

    # Create a custom project and model
    p_res = client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Healthcare Triage Bot", "description": "Internal triage assistant"},
    )
    assert p_res.status_code == 201
    project_id = p_res.json()["id"]

    m_res = client.post(
        "/api/v1/models",
        headers=headers,
        json={
            "project_id": project_id,
            "name": "Triage-v1",
            "provider": "synthetic",
            "model_identifier": "support-llm-v1",
            "environment": "staging",
            "reported_version": "1.0.0",
        },
    )
    assert m_res.status_code == 201
    model_id = m_res.json()["id"]

    # Ingest a monitoring request
    ing = client.post(
        "/api/v1/monitor/requests",
        headers=headers,
        json={
            "project_id": project_id,
            "model_id": model_id,
            "status": "success",
            "status_code": 200,
            "latency_ms": 340.5,
            "input_tokens": 500,
            "output_tokens": 250,
            "is_synthetic": True,
        },
    )
    assert ing.status_code == 201
    assert ing.json()["estimated_cost"] > 0

    # Metrics check
    metrics = client.get(f"/api/v1/monitor/metrics?project_id={project_id}", headers=headers)
    assert metrics.status_code == 200
    assert metrics.json()["total_requests"] == 1
    assert metrics.json()["reliability"]["overall_score"] > 0

    # Run all demo scenarios (TEST 1 through TEST 6)
    for scenario in ["normal", "slow_latency", "api_failures", "quality_degradation", "version_change", "cost_spike"]:
        s_res = client.post("/api/v1/demo/run", headers=headers, json={"scenario": scenario})
        assert s_res.status_code == 200, s_res.text

    # Incidents should have been generated
    incs = client.get("/api/v1/incidents", headers=headers)
    assert incs.status_code == 200
    assert len(incs.json()) >= 1

    # Summary endpoint works
    summary = client.get("/api/v1/monitor/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["metrics"]["total_requests"] > 10

    # TEST 7: Audit chain verification passes initially
    ver_ok = client.post("/api/v1/audit-logs/verify", headers=headers)
    assert ver_ok.status_code == 200
    assert ver_ok.json()["valid"] is True
    assert ver_ok.json()["checked_count"] > 0

    # Organization isolation check: Bob cannot see Alice's projects
    bob_headers, _ = _register_and_headers("bob@other.dev", "Bob Org")
    bob_p = client.get(f"/api/v1/projects/{project_id}", headers=bob_headers)
    assert bob_p.status_code == 404

    # Tamper simulation on Alice's audit log
    db = SessionLocal()
    try:
        ev = db.query(AuditEvent).filter(AuditEvent.organization_id == reg["organization"]["id"]).first()
        assert ev is not None
        ev.action = "tampered.action"
        db.commit()
    finally:
        db.close()

    ver_bad = client.post("/api/v1/audit-logs/verify", headers=headers)
    assert ver_bad.status_code == 200
    assert ver_bad.json()["valid"] is False
    assert ver_bad.json()["broken_at_sequence"] is not None
