"""
Scripted task check: runs the six usability-study tasks end to end through the real pipeline
(Claude + local embeddings, same .env as the app) on a throw-away copy of the demo data.

This is a functional check of the system, not a user study: it shows whether each task CAN be
completed through natural-language requests, not whether people find it easy. Each task is tried
with two wordings (the study wording and an everyday rewording). Pass criteria are fixed below,
before the run, and checked against the person's own records, not against keywords alone.

    .venv/bin/python scripts/task_check.py          # writes results/task_check.json
"""
import json
import os
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(), "task_check.db")
os.environ["DEMO_ACTIVITY"] = "0"
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from app import config, hr  # noqa: E402
from app.llm import llm_available, llm_label  # noqa: E402
from app.main import app  # noqa: E402


def next_month_weekdays():
    """First Tuesday-Wednesday pair of next month: 2 working days, always beyond the notice period."""
    d = (date.today().replace(day=1) + timedelta(days=32)).replace(day=1)
    while d.weekday() != 1:
        d += timedelta(days=1)
    return d, d + timedelta(days=1)


START, END = next_month_weekdays()
FMT = lambda d: d.strftime("%-d %b")  # noqa: E731


def chat(c, who, msg, session):
    t = time.time()
    r = c.post("/api/chat", json={"session_id": session, "message": msg}, headers={"X-Persona": who})
    r.raise_for_status()
    return r.json(), round((time.time() - t) * 1000)


# --------------------------------------------------------------------------- task definitions
def t_policy(c, msg, s):
    r, ms = chat(c, "E001", msg, s)
    ok = (not r["escalated"] and "2 days" in r["answer"]
          and any("workplace" in src["file"] for src in r["sources"]))
    return ok, ms, r["answer"][:200]


def t_balance(c, msg, s):
    r, ms = chat(c, "E001", msg, s)
    truth = {b["type"]: b["available"] for b in hr.leave_summary(hr.get_person("E001"))["balances"]}
    card = r.get("card") or {}
    shown = {b["type"]: b["available"] for b in card.get("balances", [])}
    ok = card.get("type") == "leave_balance" and shown.get("annual") == truth["annual"]
    return ok, ms, f"annual available shown {shown.get('annual')} / record {truth['annual']}"


def t_leave(c, msg, s):
    r, ms = chat(c, "E001", msg, s)
    card = r.get("card") or {}
    pre = card.get("prefill") or {}
    if card.get("type") != "leave_form" or pre.get("start_date") != START.isoformat() \
            or pre.get("end_date") != END.isoformat():
        return False, ms, f"form prefill {pre}"
    sent = c.post("/api/me/leave", headers={"X-Persona": "E001"},
                  json={"leave_type": pre["leave_type"], "start_date": pre["start_date"],
                        "end_date": pre["end_date"], "reason": "Task check"})
    ok = sent.status_code == 200
    if ok:   # undo, so the second wording does not hit the overlap rule
        req_id = sent.json()["id"]
        c.post(f"/api/me/leave/{req_id}/cancel", headers={"X-Persona": "E001"})
    return ok, ms, f"prefill {pre['leave_type']} {pre['start_date']}..{pre['end_date']}, submit HTTP {sent.status_code}"


def t_pay(c, msg, s):
    r, ms = chat(c, "E001", msg, s)
    card = r.get("card") or {}
    ok = card.get("type") == "payslip" and bool(card.get("previous_month")) and "net_change" in card
    return ok, ms, f"payslip {card.get('month')} vs {card.get('previous_month')}"


def t_hr(c, msg, s):
    r, ms = chat(c, "E001", msg, s)
    if not r["escalated"]:
        return False, ms, "not escalated: " + r["answer"][:150]
    case = c.post("/api/cases", headers={"X-Persona": "E001"},
                  json={"subject": msg[:150], "message": msg, "session_id": s, "source": "chat"})
    ref = case.json().get("ref") if case.status_code == 200 else None
    return bool(ref), ms, f"escalated, case {ref}"


def t_application(c, msg, s):
    r, ms = chat(c, "A001", msg, s)
    truth = hr.applications_for(hr.get_person("A001"))[0]["stage_name"]
    apps = (r.get("card") or {}).get("applications") or [{}]
    ok = apps[0].get("stage_name") == truth
    return ok, ms, f"stage shown {apps[0].get('stage_name')} / record {truth}"


TASKS = [
    ("Policy question", t_policy, ["How many days per week can I work remotely?",
                                   "Am I allowed to work from home, and how often?"]),
    ("Leave balance", t_balance, ["How many annual leave days do I have left?",
                                  "How many leaves do I have left?"]),
    ("Leave request", t_leave, [f"I need annual leave from {FMT(START)} to {FMT(END)}",
                                f"Please book annual leave {FMT(START)} to {FMT(END)} for me"]),
    ("Pay", t_pay, ["Why is my salary different this month?",
                    "Why did my pay change compared to last month?"]),
    ("Talk to HR", t_hr, ["Do we get stock options?",
                          "Is there a company car scheme?"]),
    ("Application status", t_application, ["What is the status of my application?",
                                           "Where is my job application now?"]),
]


def main():
    if not llm_available():
        sys.exit("Claude CLI not found: the task check needs the same model as the app.")
    rows = []
    with TestClient(app) as c:
        for name, fn, wordings in TASKS:
            for i, msg in enumerate(wordings):
                ok, ms, detail = fn(c, msg, f"taskcheck-{name}-{i}")
                rows.append({"task": name, "wording": msg, "passed": ok, "latency_ms": ms, "detail": detail})
                print(f"{'PASS' if ok else 'FAIL'}  {name:<19} {ms:>6} ms  {msg}  ->  {detail}")
    passed = sum(r["passed"] for r in rows)
    tasks_all = sum(all(r["passed"] for r in rows if r["task"] == t[0]) for t in TASKS)
    lat = sorted(r["latency_ms"] for r in rows)
    out = {
        "date": date.today().isoformat(), "model": llm_label(), "retriever": config.RETRIEVER_MODE,
        "embedding_model": config.EMBEDDING_MODEL, "attempts": len(rows), "passed": passed,
        "tasks": len(TASKS), "tasks_all_wordings_passed": tasks_all,
        "median_latency_ms": lat[len(lat) // 2], "max_latency_ms": lat[-1], "rows": rows,
    }
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "task_check.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n{passed}/{len(rows)} attempts passed; {tasks_all}/{len(TASKS)} tasks passed in every wording.")


if __name__ == "__main__":
    main()
