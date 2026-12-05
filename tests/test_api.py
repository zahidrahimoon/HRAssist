"""
Tests for FastAPI REST endpoints.
Uses TestClient and mocks the language model to run offline and keyless.
"""
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_endpoint():
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert data["service"] == "HRAssist"


def test_jobs_endpoint():
    res = client.get("/api/jobs")
    assert res.status_code == 200
    jobs = res.json()
    assert isinstance(jobs, list)
    assert len(jobs) == 5, f"Expected 5 open positions, got {len(jobs)}"
    assert "id" in jobs[0]
    assert "title" in jobs[0]


def test_chat_greeting():
    payload = {
        "session_id": "test_session_1",
        "message": "Hello!"
    }
    res = client.post("/api/chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "greeting"
    assert "HRAssist" in data["answer"]
    assert "conversation_id" in data
    assert data["latency_ms"] >= 0


def test_chat_out_of_scope_escalation():
    payload = {
        "session_id": "test_session_2",
        "message": "What is the capital of France?"
    }
    res = client.post("/api/chat", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["intent"] == "out_of_scope"
    assert "hr@nexora.example" in data["answer"]
    assert "ext. 200" in data["answer"]


def test_chat_valid_policy_with_mocked_llm():
    # Patch where the pipeline looks the function up, otherwise the mock has no effect.
    with patch("app.pipeline.generate_answer") as mock_gen:
        mock_gen.return_value = ("Employees receive 20 days of paid annual leave.", True)
        payload = {
            "session_id": "test_session_3",
            "message": "How many annual leave days do I get?"
        }
        res = client.post("/api/chat", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert "answer" in data
        assert "sources" in data
        assert len(data["sources"]) > 0
        assert data["conversation_id"] > 0
        assert data["intent"] == "leave"
        assert data["answer"] == "Employees receive 20 days of paid annual leave."
        mock_gen.assert_called_once()


def test_feedback_endpoint():
    # First create a conversation
    chat_res = client.post(
        "/api/chat",
        json={"session_id": "test_session_4", "message": "Hi"}
    )
    conv_id = chat_res.json()["conversation_id"]

    # Submit feedback
    fb_res = client.post(
        "/api/feedback",
        json={"conversation_id": conv_id, "rating": 1}
    )
    assert fb_res.status_code == 200
    data = fb_res.json()
    assert data["status"] == "success"


def test_stats_endpoint():
    res = client.get("/api/stats")
    assert res.status_code == 200
    stats = res.json()
    assert "total_conversations" in stats
    assert "intent_counts" in stats
    assert "average_latency_ms" in stats
    assert "positive_feedback_pct" in stats
    assert "out_of_scope_pct" in stats


def test_feedback_unknown_conversation_returns_404():
    res = client.post("/api/feedback", json={"conversation_id": 999999, "rating": 1})
    assert res.status_code == 404


def test_feedback_invalid_rating_rejected():
    conv_id = client.post("/api/chat", json={"session_id": "s5", "message": "Hi"}).json()["conversation_id"]
    res = client.post("/api/feedback", json={"conversation_id": conv_id, "rating": 5})
    assert res.status_code == 400


def test_empty_message_rejected():
    res = client.post("/api/chat", json={"session_id": "s6", "message": "   "})
    assert res.status_code == 400


def test_offline_fallback_answer_contains_policy_text():
    res = client.post("/api/chat", json={"session_id": "s7", "message": "How many sick leave days do I get?"})
    data = res.json()
    assert data["answer"].startswith("From the HR policy")
    assert "10" in data["answer"]


def test_sus_submission_and_stats():
    # All positive items = 5 and all negative items = 1 is the best possible score.
    best = [5, 1] * 5
    body = {"answers": best, "participant_code": "P1", "tasks": ["done"] * 5 + ["difficult"], "consent": True}
    res = client.post("/api/sus", json=body)
    assert res.status_code == 200
    assert res.json()["score"] == 100.0
    assert client.post("/api/sus", json=body).status_code == 409          # one response per participant
    assert client.post("/api/sus", json={**body, "participant_code": "P2", "consent": False}).status_code == 400
    stats = client.get("/api/sus/stats").json()
    assert stats["count"] >= 1
    assert len(stats["item_means"]) == 10
    assert stats["tasks"][5] == {"task": "Application status", "done": 0, "difficult": 1, "failed": 0}


def test_sus_rejects_invalid_answers():
    base = {"participant_code": "P9", "tasks": ["done"] * 6, "consent": True}
    assert client.post("/api/sus", json={**base, "answers": [6] * 10}).status_code == 400
    assert client.post("/api/sus", json={**base, "answers": [3] * 9}).status_code == 422


def test_pages_served():
    for path in ("/", "/admin", "/survey"):
        assert client.get(path).status_code == 200
