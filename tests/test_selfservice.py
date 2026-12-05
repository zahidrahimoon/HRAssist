"""
Tests for v2 self-service: the action router, leave policy rules, HR cases, applications,
onboarding and HR-only access. Uses the temporary database from conftest.py.
"""
import csv
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import hr
from app.actions import detect_action
from app.config import EVALUATION_DIR
from app.main import app

client = TestClient(app)
EMP, NEW, APPL, HR = ({"X-Persona": p} for p in ("E001", "E002", "A001", "H001"))


def weekday(offset: int) -> date:
    d = date.today() + timedelta(days=offset)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


# ---------------------------------------------------------------- router
@pytest.mark.parametrize("path", ["test_questions.csv", "paraphrase_questions.csv"])
def test_router_never_hijacks_policy_questions(path):
    """Every evaluation question is a policy question and must reach the RAG pipeline."""
    with open(EVALUATION_DIR / path, encoding="utf-8") as f:
        hijacked = [r["question"] for r in csv.DictReader(f) if detect_action(r["question"])]
    assert hijacked == []


@pytest.mark.parametrize("text,action", [
    ("How many leave days do I have left?", "leave_balance"),
    ("How many sick days do I have remaining", "leave_balance"),
    ("I want to apply for leave next week", "apply_leave"),
    ("Can I talk to a human please", "talk_to_hr"),
    ("Where is my case HR-0001?", "case_status"),
    ("What is the status of my application?", "application_status"),
    ("I need an employment letter for my visa", "letter"),
    ("Show my onboarding checklist", "onboarding_checklist"),
    ("How many annual leave days do employees get?", None),
    ("Can an employee take casual leave for emergencies?", None),
])
def test_router_labels(text, action):
    assert detect_action(text) == action


# ---------------------------------------------------------------- leave rules
def test_working_days_skip_weekends():
    monday = date(2026, 11, 23)
    assert hr.working_days(monday, monday + timedelta(days=6)) == 5


def test_leave_rules():
    person = hr.get_person("E001")
    soon = weekday(2)
    assert any("7 days in advance" in e for e in hr.validate_leave(person, "annual", soon, soon)["errors"])
    start = weekday(20)
    end = start + timedelta(days=4)   # always >= 3 working days, whatever the weekday
    assert any("more than 2 consecutive" in e for e in hr.validate_leave(person, "casual", start, end)["errors"])
    assert hr.validate_leave(person, "annual", start, start)["errors"] == []
    long_sick = hr.validate_leave(person, "sick", weekday(0), weekday(0) + timedelta(days=4))
    assert any("medical certificate" in w for w in long_sick["warnings"])
    assert hr.validate_leave(person, "annual", end, start)["errors"] == ["The end date is before the start date."]


def test_balance_blocks_overdraw():
    person = hr.get_person("E001")
    start = weekday(40)
    errors = hr.validate_leave(person, "annual", start, start + timedelta(days=40))["errors"]
    assert any("Not enough annual leave" in e for e in errors)


def test_applicant_cannot_take_leave():
    person = hr.get_person("A001")
    assert hr.validate_leave(person, "annual", weekday(20), weekday(20))["errors"]


# ---------------------------------------------------------------- API flows
def test_me_and_starters():
    data = client.get("/api/me", headers=EMP).json()
    assert data["person"]["name"] == "Muhammad Zahid"
    assert len(data["starters"]) == 4
    assert client.get("/api/me").json()["person"] is None


def test_leave_request_lifecycle():
    start = weekday(60)
    body = {"leave_type": "annual", "start_date": start.isoformat(), "end_date": start.isoformat()}
    res = client.post("/api/me/leave", json=body, headers=EMP)
    assert res.status_code == 200, res.text
    req_id = res.json()["id"]
    # Same dates again: overlap is rejected.
    assert client.post("/api/me/leave", json=body, headers=EMP).status_code == 422
    # Employees cannot use the HR console; HR can approve.
    assert client.post(f"/api/hr/leave/{req_id}", json={"approve": True}, headers=EMP).status_code == 403
    assert client.post(f"/api/hr/leave/{req_id}", json={"approve": True}, headers=HR).status_code == 200
    statuses = {r["id"]: r["status"] for r in client.get("/api/me/leave", headers=EMP).json()["requests"]}
    assert statuses[req_id] == "approved"


def test_chat_action_returns_card():
    res = client.post("/api/chat", json={"session_id": "ss1", "message": "How many leave days do I have left?"},
                      headers=EMP).json()
    assert res["intent"] == "action:leave_balance"
    assert res["card"]["type"] == "leave_balance"
    assert {b["type"] for b in res["card"]["balances"]} == {"annual", "sick", "casual"}


def test_escalation_offers_handoff_and_case_gets_transcript():
    res = client.post("/api/chat", json={"session_id": "ss2", "message": "What is the capital of France?"},
                      headers=EMP).json()
    assert res["escalated"] is True and res["card"]["type"] == "escalate"
    case = client.post("/api/cases", headers=EMP, json={
        "subject": "Question about travel", "message": "Can HR help?", "session_id": "ss2"}).json()
    assert case["ref"].startswith("HR-")
    assert case["transcript"][0]["user"] == "What is the capital of France?"
    replied = client.post(f"/api/hr/cases/{case['id']}/reply", headers=HR,
                          json={"message": "Not an HR topic, sorry.", "status": "resolved"}).json()
    assert replied["status"] == "resolved" and replied["messages"][-1]["author"] == "hr"
    gaps = client.get("/api/hr/overview", headers=HR).json()["knowledge_gaps"]
    assert any(g["question"] == "What is the capital of France?" for g in gaps)


def test_feedback_reason_reaches_knowledge_gaps():
    conv = client.post("/api/chat", json={"session_id": "ss3", "message": "How long is probation?"},
                       headers=EMP).json()["conversation_id"]
    client.post("/api/feedback", json={"conversation_id": conv, "rating": -1, "reason": "Incomplete"})
    gaps = client.get("/api/hr/overview", headers=HR).json()["knowledge_gaps"]
    assert any(g["conversation_id"] == conv and g["reason"] == "Incomplete" for g in gaps)


def test_application_flow_and_two_position_limit():
    email = "new.person@example.com"
    a = client.post("/api/applications", json={"job_id": "JOB-101", "name": "New Person", "email": email})
    assert a.status_code == 200
    ref = a.json()["ref"]
    assert client.get(f"/api/applications/{ref}", params={"email": email}).json()["stage_name"] == "Received"
    assert client.get(f"/api/applications/{ref}", params={"email": "wrong@example.com"}).status_code == 404
    assert client.post("/api/applications", json={"job_id": "JOB-101", "name": "New Person", "email": email}).status_code == 409
    assert client.post("/api/applications", json={"job_id": "JOB-103", "name": "New Person", "email": email}).status_code == 200
    third = client.post("/api/applications", json={"job_id": "JOB-104", "name": "New Person", "email": email})
    assert third.status_code == 409 and "at most 2" in third.json()["detail"]


def test_onboarding_toggle_and_letter_access():
    tasks = client.get("/api/me/onboarding", headers=NEW).json()
    todo = next(t for t in tasks if not t["done"])
    assert client.post(f"/api/me/onboarding/{todo['id']}", json={"done": True}, headers=NEW).status_code == 200
    # Another person cannot tick Fahad's tasks.
    assert client.post(f"/api/me/onboarding/{todo['id']}", json={"done": False}, headers=EMP).status_code == 404
    assert client.get("/letter", params={"persona": "E001"}).status_code == 200
    assert "Muhammad Zahid" in client.get("/letter", params={"persona": "E001"}).text
    assert client.get("/letter", params={"persona": "A001"}).status_code == 404
