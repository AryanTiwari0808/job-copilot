from fastapi.testclient import TestClient

from copilot.api import create_app
from copilot.brain.fake import FakeBrain
from copilot.models import DemoFit
from copilot.orchestrator import Orchestrator


def test_demo_crew_runs_offline(profile_path):
    brain = FakeBrain('{"score": 82, "reason": "Python match"}')
    fit = Orchestrator(profile_path=profile_path, make_brain=lambda: brain).demo("ML intern")
    assert fit == DemoFit(score=82, reason="Python match")
    assert "ML intern" in str(brain.prompts)
    assert "Python, FastAPI" in str(brain.prompts)


def test_health_endpoint_checks_the_database(tmp_path):
    orchestrator = Orchestrator(db_path=tmp_path / "test.db")
    response = TestClient(create_app(orchestrator)).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert (tmp_path / "test.db").exists()
