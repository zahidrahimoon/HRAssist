"""
Demo activity, so every screen has realistic data to explore: two weeks of questions in the HR
console (with ratings, knowledge gaps and confidential topics), open HR cases, leave requests for
HR to approve, and notifications.

All seeded conversations use session ids starting with "demo-", so study data can always be told
apart from them. Disabled with DEMO_ACTIVITY=0 (the tests do this).
"""
import json
import os
from datetime import datetime, timedelta, timezone

DEMO_PREFIX = "demo-"

# (days ago, persona, question, intent, grounded, sensitive, rating, feedback reason)
QUESTIONS = [
    (13, "E001", "How many sick leave days do I get?", "leave", 1, None, 1, None),
    (13, "E001", "How many leave days do I have left?", "action:leave_balance", None, None, None, None),
    (12, "E002", "What time should I arrive on my first day?", "onboarding", 1, None, 1, None),
    (12, "E002", "What documents do I need to upload before joining?", "onboarding", 1, None, None, None),
    (12, None, "How many interview rounds are there?", "recruitment", 1, None, 1, None),
    (11, "E001", "Can I carry over unused annual leave?", "leave", 1, None, 1, None),
    (11, "E001", "Does Nexora offer stock options?", "out_of_scope", None, None, None, None),
    (11, None, "How long does the application review take?", "application", 1, None, None, None),
    (10, "E001", "What is the remote work policy?", "policy", 1, None, 1, None),
    (10, "A001", "Where is my application now?", "action:application_status", None, None, None, None),
    (10, "E001", "How much is the gym stipend?", "general", 1, None, 1, None),
    (9, "E001", "Is there free parking at the office?", "out_of_scope", None, None, None, None),
    (9, "E001", "How do I apply for paternity leave?", "leave", 1, None, None, None),
    (9, "E002", "Who is my onboarding buddy?", "onboarding", 1, None, -1, "Did not name my buddy"),
    (8, None, "Can I apply for two jobs at the same time?", "application", 1, None, 1, None),
    (8, "E001", "Why is my pay different this month?", "action:payslip", None, None, 1, None),
    (8, "E001", "What is the dress code?", "policy", 1, None, None, None),
    (7, "E001", "Do I get paid extra for overtime?", "out_of_scope", None, None, None, None),
    (7, "E001", "A colleague keeps making comments about me. Who do I tell?", "sensitive", None,
     "harassment", None, None),
    (7, None, "How long is the probation period?", "onboarding", 1, None, 1, None),
    (6, "E001", "How many public holidays are there?", "leave", 1, None, 1, None),
    (6, "E001", "What is the learning budget per year?", "general", 1, None, 1, None),
    (6, "E001", "Is there a pension plan?", "out_of_scope", None, None, None, None),
    (5, "E001", "I need 2 days of annual leave next month", "action:apply_leave", None, None, None, None),
    (5, None, "What happens after the technical interview?", "recruitment", 1, None, None, None),
    (5, "E001", "How do I claim my health insurance?", "general", 1, None, -1, "No claim steps given"),
    (4, "E001", "Can I work from home on Fridays?", "policy", 1, None, 1, None),
    (4, "E001", "When do I need a medical certificate?", "leave", 1, None, 1, None),
    (4, "E001", "I'm feeling burned out lately", "sensitive", None, "wellbeing", None, None),
    (3, "E001", "How many days of bereavement leave do I get?", "leave", 1, None, 1, None),
    (3, None, "How long do I have to accept a job offer?", "recruitment", 1, None, 1, None),
    (3, "E001", "Can I take a sabbatical?", "out_of_scope", None, None, None, None),
    (2, "E001", "What is the maternity leave policy?", "leave", 1, None, None, None),
    (2, "E002", "Show my onboarding checklist", "action:onboarding_checklist", None, None, 1, None),
    (2, "E001", "Is there a meal allowance?", "general", 1, None, 1, None),
    (1, "E001", "What is the notice period for annual leave?", "leave", 1, None, 1, None),
    (1, "E001", "What severance would I get if I'm laid off?", "out_of_scope", None, None, None, None),
    (1, None, "Do you check references before an offer?", "recruitment", 1, None, -1, "Answer was vague"),
    (0, "E001", "How many leave days do I have left?", "action:leave_balance", None, None, None, None),
    (0, "E001", "Can I bring my laptop home?", "policy", 1, None, None, None),
]

# More everyday questions for the six-month history: (persona, question, intent).
EXTRA = [
    ("E001", "How do I request a salary certificate?", "general"),
    ("E001", "What are the core working hours?", "policy"),
    ("E001", "Can I take half a day of casual leave?", "leave"),
    ("E001", "What is the policy on using personal phones at work?", "policy"),
    ("E001", "How is the annual bonus decided?", "general"),
    ("E001", "When is salary paid each month?", "general"),
    ("E001", "How many days notice do I need for annual leave?", "leave"),
    ("E001", "Who approves my leave?", "leave"),
    ("E001", "What counts as a conflict of interest?", "policy"),
    ("E001", "Can I get my gym fees reimbursed?", "general"),
    ("E002", "What happens in my first week?", "onboarding"),
    ("E002", "When does my probation end?", "onboarding"),
    ("E002", "What IT equipment will I get?", "onboarding"),
    (None, "What does the HR screening call cover?", "recruitment"),
    (None, "How long is the technical interview?", "recruitment"),
    (None, "Can I reapply if I was rejected?", "application"),
    (None, "What documents do I need to apply?", "application"),
    ("E001", "Does the company pay for certifications?", "general"),
    ("E001", "Can I work from another city for a week?", "policy"),
    ("E001", "Is there a referral bonus?", "out_of_scope"),
    ("E001", "Can I get an advance on my salary?", "out_of_scope"),
    ("E001", "Is there a company car policy?", "out_of_scope"),
    ("E001", "Do we get Eid bonus?", "out_of_scope"),
]
NEGATIVE_REASONS = ["Answer was vague", "Did not answer my exact question", "Too long", "Missing the steps",
                    "Outdated information", "Wanted a person"]

ANSWER = {
    "out_of_scope": "I couldn't find this in the HR policies. Please contact hr@nexora.example or call ext. 200.",
    "sensitive": "You can raise this in confidence with HR.",
}


def _ts(days_ago: int, i: int) -> str:
    t = datetime.now(timezone.utc) - timedelta(days=days_ago, hours=9 - (i % 7))
    return t.strftime("%Y-%m-%d %H:%M:%S")


def seed_activity(conn, months: int = 6) -> None:
    """Six months of questions. Usage grows as the company adopts the bot; weekends are quiet.
    A fixed random seed makes every reset produce the same history."""
    if os.getenv("DEMO_ACTIVITY", "1") == "0":
        return
    if conn.execute("SELECT 1 FROM conversations WHERE session_id LIKE ? LIMIT 1",
                    (DEMO_PREFIX + "%",)).fetchone():
        return
    import random
    rng = random.Random(2026)
    pool = [(q[1], q[2], q[3], q[5]) for q in QUESTIONS] + [(p, q, i, None) for p, q, i in EXTRA]
    pool = [x for x in pool if x[2] != "sensitive"] * 3 + [x for x in pool if x[2] == "sensitive"]
    total_days = months * 30
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    n = 0
    for ago in range(total_days - 1, -1, -1):
        day = today - timedelta(days=ago)
        adoption = 1.5 + 6.5 * (1 - ago / total_days)          # about 1-2 a day at launch, 8 now
        rate = adoption * (0.3 if day.weekday() >= 5 else 1.0)
        for _ in range(max(0, round(rng.gauss(rate, rate * 0.35)))):
            persona, q, intent, sensitive = rng.choice(pool)
            generated = intent in ("leave", "policy", "recruitment", "application", "onboarding", "general")
            grounded = (0 if rng.random() < 0.01 else 1) if generated else None
            ts = (day + timedelta(hours=rng.randint(8, 18), minutes=rng.randint(0, 59))).strftime("%Y-%m-%d %H:%M:%S")
            cur = conn.execute(
                "INSERT INTO conversations (session_id, user_msg, bot_msg, intent, sources, latency_ms, created_at,"
                " persona_id, grounded, sensitive) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f"{DEMO_PREFIX}{day.date()}-{n}", q, ANSWER.get(intent, "(demo answer)"), intent, json.dumps([]),
                 round(rng.uniform(1800, 4200), 1), ts, persona, grounded, sensitive))
            n += 1
            if intent != "out_of_scope" and rng.random() < 0.45:
                good = rng.random() < 0.87
                conn.execute("INSERT INTO feedback (conversation_id, rating, created_at, reason) VALUES (?,?,?,?)",
                             (cur.lastrowid, 1 if good else -1, ts, None if good else rng.choice(NEGATIVE_REASONS)))
    seed_chats(conn)


CHAT_DAYS_AGO = [0, 1, 1, 2, 3, 5, 6, 8, 10, 13, 16, 20]   # newest chat first


def seed_chats(conn) -> None:
    """Showcase chat history from app/demo_chats.json (real pipeline answers, see scripts/make_demo_chats.py)."""
    from pathlib import Path
    fixture = Path(__file__).with_name("demo_chats.json")
    if not fixture.exists():
        return
    now = datetime.now(timezone.utc)
    for persona, chats in json.loads(fixture.read_text(encoding="utf-8")).items():
        # oldest first, so ids increase with time and "newest first" ordering matches the dates
        for i in range(len(chats) - 1, -1, -1):
            start = now - timedelta(days=CHAT_DAYS_AGO[i % len(CHAT_DAYS_AGO)], hours=2 + (i * 3) % 7)
            for j, turn in enumerate(chats[i]):
                conn.execute(
                    "INSERT INTO conversations (session_id, user_msg, bot_msg, intent, sources, latency_ms, created_at,"
                    " persona_id, grounded, sensitive) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (f"{DEMO_PREFIX}chat-{persona}-{i}", turn["user"], turn["bot"], turn["intent"],
                     json.dumps(turn["sources"]), 2900.0, (start + timedelta(minutes=j)).strftime("%Y-%m-%d %H:%M:%S"),
                     persona, None if turn["grounded"] is None else int(turn["grounded"]), turn["sensitive"]))


def seed_records(conn, today, working_days, weekday_on_or_after, now) -> None:
    """Extra records beyond the study personas' own: HR cases, leave to approve, notifications."""
    if os.getenv("DEMO_ACTIVITY", "1") == "0":
        return
    year = today.year
    rows = []
    for emp, leave_type, offset, length, status, reason, by in [
        ("H001", "annual", -160, 2, "approved", "Long weekend", "Kamran Ali"),
        ("H001", "sick", -130, 1, "approved", "Migraine", "Kamran Ali"),
        ("E001", "sick", -150, 1, "approved", "Dentist", "Usman Tariq"),
        ("E001", "casual", -100, 1, "approved", "House move", "Usman Tariq"),
        ("H001", "annual", -90, 5, "approved", "Family holiday", "Kamran Ali"),
        ("H001", "casual", -40, 1, "approved", "Bank work", "Kamran Ali"),
        ("H001", "annual", 21, 3, "pending", "Visiting parents", None),
        ("E001", "casual", 9, 1, "pending", "Car service", None),
    ]:
        start = weekday_on_or_after(today + timedelta(days=offset))
        if start.year != year:
            start = weekday_on_or_after(today.replace(month=1, day=8))
        end = start
        while working_days(start, end) < length:
            end += timedelta(days=1)
        rows.append((emp, leave_type, start.isoformat(), end.isoformat(), working_days(start, end), reason,
                     status, by, None, now()))
    conn.executemany(
        "INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, days, reason, "
        "status, decided_by, decision_note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)

    def ago(days):
        return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

    for emp, subject, category, status, source, days, messages in [
        ("E001", "Change bank account for salary", "Payroll", "resolved", "form", 150,
         [("employee", "I have a new bank account. How do I update it for salary?"),
          ("hr", "Updated from next month's payroll. Please confirm the last four digits by email.")]),
        ("E001", "Tax certificate for last year", "Payroll", "resolved", "form", 95,
         [("employee", "Can I get my annual tax deduction certificate?"),
          ("hr", "Attached in the HR portal under Documents.")]),
        ("E001", "Dental claim under health insurance", "Benefits", "resolved", "chat", 60,
         [("employee", "Is dental treatment covered by the group insurance?"),
          ("hr", "Routine dental is not covered; emergency dental is. I have sent the claim form.")]),
        ("E001", "Remote work three days a week", "Workplace", "resolved", "chat", 33,
         [("employee", "Can I work remotely three days a week for a month for family reasons?"),
          ("hr", "Approved as a temporary exception for four weeks, agreed with your manager.")]),
        ("E001", "Question about stock options", "Benefits", "open", "chat", 11,
         [("employee", "Does Nexora offer stock options? The bot could not find it in the policies.")]),
        ("E001", "Overtime pay for the release weekend", "Payroll", "in_progress", "chat", 7,
         [("employee", "I worked Saturday and Sunday for the release. Is overtime paid?"),
          ("hr", "Thanks, we are checking with Payroll and your manager. We will reply by Friday.")]),
        ("E002", "Laptop not ready for day one", "IT & onboarding", "open", "form", 2,
         [("employee", "Will my laptop be ready on my first day? I have not received IT details.")]),
        ("A001", "Interview reschedule request", "Recruitment", "resolved", "form", 9,
         [("employee", "Can I move my technical interview by two days?"),
          ("hr", "Done. Your interview is now on Thursday at 11:00.")]),
    ]:
        cur = conn.execute(
            "INSERT INTO hr_cases (employee_id, subject, category, status, source, session_id, transcript,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (emp, subject, category, status, source, None, None, ago(days), ago(max(days - 1, 0))))
        conn.executemany("INSERT INTO case_messages (case_id, author, body, created_at) VALUES (?,?,?,?)",
                         [(cur.lastrowid, a, b, ago(days)) for a, b in messages])

    conn.executemany(
        "INSERT INTO notifications (person_id, kind, text, link, read, created_at) VALUES (?,?,?,?,?,?)",
        [("H001", "leave", "Muhammad Zahid requested 1 day of casual leave.", "#console", 0, ago(1)),
         ("H001", "case", "New case: Laptop not ready for day one (Muhammad Fahad).", "#console", 0, ago(2)),
         ("H001", "case", "New case: Question about stock options (Muhammad Zahid).", "#console", 1, ago(11)),
         ("E001", "case", "HR replied to: Overtime pay for the release weekend.", "#cases", 0, ago(6)),
         ("E002", "reminder", "Submit your bank account details before your start date.", "#me", 0, ago(1)),
         ("A001", "case", "HR resolved: Interview reschedule request.", "#cases", 1, ago(8))])
