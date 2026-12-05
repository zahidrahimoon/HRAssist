"""
Tests for v3: grounding check, sensitive-topic routing, PII redaction, payslip explanation,
leave-from-a-sentence, notifications, and the HR knowledge loop (gap -> answer -> bot knows it).
"""
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.actions import parse_leave_request
from app.database import get_db_connection
from app.main import app
from app.trust import detect_sensitive, redact_pii, verify_grounding

client = TestClient(app)
EMP, HR = {"X-Persona": "E001"}, {"X-Persona": "H001"}
SOURCE = [{"text": "Employees receive 10 days of sick leave. A certificate is needed after 2 consecutive days. "
                   "Hours are 9:00 AM to 5:30 PM. Coverage up to $50,000. Bonus between 5% and 25%. "
                   "Email ethics@nexora.example."}]


def chat(message, session, headers=EMP):
    return client.post("/api/chat", json={"session_id": session, "message": message}, headers=headers).json()


# ---------------------------------------------------------------- grounding
def test_grounding_accepts_supported_figures():
    g = verify_grounding("You get 10 days [1]. Hours 9 AM to 17:30, cover $50,000, bonus 5%-25%, "
                         "email ethics@nexora.example [1].", SOURCE)
    assert g["verified"] and g["checked"] >= 5


def test_grounding_flags_invented_figures():
    g = verify_grounding("You get 15 days of sick leave and a 30% bonus [1].", SOURCE)
    assert not g["verified"] and set(g["unsupported"]) == {"15", "30"}


def test_grounding_ignores_citations_lists_and_years():
    assert verify_grounding("1. Open the portal [2]\n2. Submit by 2026.", SOURCE)["checked"] == 0


def test_hallucinated_number_is_flagged_end_to_end():
    with patch("app.pipeline.generate_answer", return_value=("You get 15 days of sick leave [1].", True)):
        res = chat("How many sick leave days do I get?", "g1")
    assert res["grounding"]["verified"] is False and "15" in res["grounding"]["unsupported"]
    overview = client.get("/api/hr/overview", headers=HR).json()
    assert overview["generated_unverified"] >= 1


# ---------------------------------------------------------------- sensitive topics
def test_sensitive_detection():
    assert detect_sensitive("My manager keeps bullying me") == "harassment"
    assert detect_sensitive("I want to end my life") == "crisis"
    assert detect_sensitive("How many leave days do I get?") is None


def test_crisis_gets_safety_message_only():
    res = chat("I feel like I want to hurt myself", "s1")
    assert res["sensitive"] == "crisis" and res["card"]["type"] == "sensitive"
    assert "emergency services" in res["answer"] and res["sources"] == []


def test_harassment_gets_policy_and_confidential_handoff():
    res = chat("How do I report harassment by a colleague?", "s2")
    assert res["sensitive"] == "harassment" and res["card"]["type"] == "sensitive"
    assert any(s["file"] == "workplace_policies.md" for s in res["sources"])


# ---------------------------------------------------------------- privacy
def test_pii_is_redacted_in_stored_logs():
    assert redact_pii("CNIC 35202-1234567-1, call 0300 1234567") == "CNIC [CNIC], call [PHONE]"
    conv = chat("My CNIC is 35202-1234567-1, how long is probation?", "p1")["conversation_id"]
    with get_db_connection() as conn:
        stored = conn.execute("SELECT user_msg FROM conversations WHERE id = ?", (conv,)).fetchone()[0]
    assert "35202" not in stored and "[CNIC]" in stored


# ---------------------------------------------------------------- payslip
def test_payslip_explains_changes():
    res = chat("Why is my pay different this month?", "pay1")
    card = res["card"]
    assert card["type"] == "payslip" and card["net"] == card["gross"] - card["total_deductions"]
    labels = {c["label"] for c in card["changes"]}
    assert "Increment arrears (one-off)" in labels and "Income tax" in labels
    assert "28th" in res["answer"]


def test_payslip_not_available_for_applicant():
    res = chat("Show my payslip", "pay2", headers={"X-Persona": "A001"})
    assert res["card"] is None and "cannot" in res["answer"]


# ---------------------------------------------------------------- leave from a sentence
def test_parse_leave_sentences():
    sunday = date(2026, 11, 22)
    assert parse_leave_request("I need sick leave tomorrow", sunday) == {
        "leave_type": "sick", "start_date": "2026-11-23", "end_date": "2026-11-23"}
    assert parse_leave_request("annual leave from 3 Dec to 5 Dec", sunday)["end_date"] == "2026-12-05"
    two_days = parse_leave_request("casual leave on 2026-12-03 for 2 days", sunday)
    assert (two_days["start_date"], two_days["end_date"]) == ("2026-12-03", "2026-12-04")
    assert parse_leave_request("I want to apply for leave", sunday) == {}


def test_leave_sentence_prefills_form():
    res = chat("I need sick leave tomorrow", "lv1")
    assert res["card"]["type"] == "leave_form"
    assert res["card"]["prefill"]["leave_type"] == "sick"
    assert "filled in sick leave" in res["answer"]


# ---------------------------------------------------------------- notifications
def test_notifications_flow():
    case = client.post("/api/cases", headers=EMP, json={"subject": "Notify test", "message": "Hello HR"}).json()
    hr_notes = client.get("/api/me/notifications", headers=HR).json()
    assert any(case["ref"] in n["text"] for n in hr_notes["items"])
    client.post(f"/api/hr/cases/{case['id']}/reply", headers=HR, json={"message": "Hi Zahid"})
    mine = client.get("/api/me/notifications", headers=EMP).json()
    assert mine["unread"] >= 1 and any(case["ref"] in n["text"] for n in mine["items"])
    client.post("/api/me/notifications/read", headers=EMP)
    assert client.get("/api/me/notifications", headers=EMP).json()["unread"] == 0


# ---------------------------------------------------------------- knowledge loop
def test_hr_answer_closes_gap_and_teaches_the_bot():
    question = "Is there a shuttle bus?"
    first = chat(question, "kb1")
    assert first["escalated"] is True
    gaps = client.get("/api/hr/overview", headers=HR).json()["knowledge_gaps"]
    gap = next(g for g in gaps if g["question"] == question)

    entry = client.post("/api/hr/kb", headers=HR, json={
        "question": question, "topic": "policy", "conversation_id": gap["conversation_id"],
        "answer": "Nexora runs a free shuttle bus from the city centre to the office every weekday at 8:15 AM."}).json()
    overview = client.get("/api/hr/overview", headers=HR).json()
    assert overview["gaps_closed"] >= 1
    assert all(g["conversation_id"] != gap["conversation_id"] for g in overview["knowledge_gaps"])

    second = chat("Does Nexora run a shuttle bus?", "kb2")
    assert second["escalated"] is False
    assert second["sources"][0]["file"] == "hr_answers"
    assert "8:15" in second["answer"]

    assert client.delete(f"/api/hr/kb/{entry['id']}", headers=HR).status_code == 200
    after = chat("Does Nexora run a shuttle bus?", "kb3")
    assert all(s["file"] != "hr_answers" for s in after["sources"])


def test_kb_is_hr_only():
    body = {"question": "Test question?", "answer": "A sufficiently long answer."}
    assert client.post("/api/hr/kb", headers=EMP, json=body).status_code == 403


# ---------------------------------------------------------------- model abstention + system figures
def test_model_abstention_becomes_hr_handoff():
    with patch("app.pipeline.generate_answer", return_value=("NOT_IN_POLICY", True)):
        res = chat("How many sick leave days do I get?", "abs1")
    assert res["escalated"] is True and res["card"]["type"] == "escalate"
    assert "hr@nexora.example" in res["answer"]


def test_hr_contact_from_system_prompt_is_not_flagged():
    answer = "You get 10 days [1]. For more, contact hr@nexora.example or ext. 200."
    from app.llm import HR_CONTACT
    assert verify_grounding(answer, SOURCE, HR_CONTACT)["verified"] is True
    assert verify_grounding(answer, SOURCE)["verified"] is False
