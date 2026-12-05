"""
Personal HR self-service for HRAssist: demo personas, leave balances and requests, HR cases,
job applications and onboarding checklists.

All people and records are fictional demo data seeded into SQLite. The leave rules below are
taken from knowledge_base/leave_policy.md, and each rule names its section so the bot can cite it.
"""
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.database import get_db_connection

# ---------------------------------------------------------------------------------------------
# Policy rules (leave_policy.md)
# ---------------------------------------------------------------------------------------------
LEAVE_TYPES: Dict[str, Dict[str, Any]] = {
    "annual": {"label": "Annual", "days": 20, "section": "2. Annual Leave Entitlement"},
    "sick": {"label": "Sick", "days": 10, "section": "3. Sick Leave and Medical Guidelines"},
    "casual": {"label": "Casual", "days": 5, "section": "5. Casual and Compassionate Leave"},
    "paternity": {"label": "Paternity", "days": 10, "section": "4. Parental Leave Entitlements"},
    "maternity": {"label": "Maternity", "days": 90, "section": "4. Parental Leave Entitlements"},
    "bereavement": {"label": "Bereavement", "days": 5, "section": "5. Casual and Compassionate Leave"},
}
# Shown as balances on the dashboard; the others are event-based entitlements.
BALANCE_TYPES = ["annual", "sick", "casual"]
ANNUAL_NOTICE_DAYS = 7
LONG_ANNUAL_NOTICE_DAYS = 14
LONG_ANNUAL_THRESHOLD = 5
CASUAL_MAX_CONSECUTIVE = 2
SICK_CERTIFICATE_AFTER = 2
SICK_BACKDATE_DAYS = 7

APPLICATION_STAGES = ["Received", "HR screening", "Technical assessment", "Final interview", "Offer"]
CASE_STATUSES = ["open", "in_progress", "resolved"]


def today() -> date:
    return date.today()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def working_days(start: date, end: date) -> int:
    """Monday-Friday days between start and end inclusive (public holidays are not modelled)."""
    days = 0
    d = start
    while d <= end:
        if d.weekday() < 5:
            days += 1
        d += timedelta(days=1)
    return days


def leave_days(leave_type: str, start: date, end: date) -> int:
    """Maternity leave is 90 consecutive (calendar) days; every other type counts working days."""
    if leave_type == "maternity":
        return (end - start).days + 1
    return working_days(start, end)


# ---------------------------------------------------------------------------------------------
# Schema and demo data
# ---------------------------------------------------------------------------------------------
def create_hr_tables(conn) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS employees (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            role TEXT NOT NULL,              -- employee | new_hire | applicant | hr
            title TEXT,
            department TEXT,
            manager TEXT,
            email TEXT,
            join_date TEXT,
            gender TEXT,
            salary_band TEXT
        );
        CREATE TABLE IF NOT EXISTS leave_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            leave_type TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            days INTEGER NOT NULL,
            reason TEXT,
            status TEXT NOT NULL,            -- pending | approved | rejected | cancelled
            decided_by TEXT,
            decision_note TEXT,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS hr_cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            subject TEXT NOT NULL,
            category TEXT,
            status TEXT NOT NULL,            -- open | in_progress | resolved
            source TEXT NOT NULL,            -- chat | escalation | feedback | form
            session_id TEXT,
            transcript TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS case_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            author TEXT NOT NULL,            -- employee | hr
            body TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS applications (
            ref TEXT PRIMARY KEY,
            applicant_id TEXT,
            job_id TEXT NOT NULL,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            stage INTEGER NOT NULL,          -- index into APPLICATION_STAGES
            status TEXT NOT NULL,            -- active | rejected | hired
            note TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS onboarding_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            title TEXT NOT NULL,
            detail TEXT,
            due_date TEXT,
            done INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS payslips (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id TEXT NOT NULL,
            period TEXT NOT NULL,            -- YYYY-MM
            pay_date TEXT NOT NULL,
            earnings TEXT NOT NULL,          -- JSON [{label, amount}]
            deductions TEXT NOT NULL         -- JSON [{label, amount}]
        );
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            person_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            text TEXT NOT NULL,
            link TEXT,
            read INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS kb_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            topic TEXT,
            author TEXT NOT NULL,
            conversation_id INTEGER,
            created_at TEXT NOT NULL
        );
    """)


def seed_demo_data(conn) -> None:
    """
    Inserts demo data once (dates relative to today). Each section checks its own table, so a
    database created by an older version gets the newer sections (payslips, notifications) too.
    """
    if not conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]:
        _seed_people(conn)
    if not conn.execute("SELECT COUNT(*) FROM payslips").fetchone()[0]:
        _seed_payslips(conn)
    from app.demo_data import seed_activity
    seed_activity(conn)
    conn.commit()


def _seed_people(conn) -> None:
    t = today()
    year = t.year
    new_hire_start = t + timedelta(days=5)
    people = [
        ("E001", "Muhammad Zahid", "employee", "Software Engineer", "Engineering", "Usman Tariq",
         "zahid@nexora.example", f"{year - 1}-03-03", "male", "B3"),
        ("E002", "Muhammad Fahad", "new_hire", "Data Analyst", "Analytics", "Fatima Noor",
         "fahad@nexora.example", new_hire_start.isoformat(), "male", "B2"),
        ("A001", "Muhammad Kaif", "applicant", None, None, None,
         "kaif@example.com", None, "male", None),
        ("H001", "Abdul Basit", "hr", "HR Business Partner", "People & Culture", "Kamran Ali",
         "basit@nexora.example", f"{year - 3}-08-15", "male", "B4"),
    ]
    conn.executemany("INSERT INTO employees VALUES (?,?,?,?,?,?,?,?,?,?)", people)

    def weekday_on_or_after(d: date) -> date:
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d

    # Zahid: some approved leave earlier this year, one pending request next month.
    leave_rows = []
    for leave_type, start_offset, length, status, reason in [
        ("annual", -120, 3, "approved", "Family wedding"),
        ("sick", -60, 2, "approved", "Flu"),
        ("annual", -25, 1, "approved", "Personal errand"),
        ("annual", 30, 2, "pending", "Short trip"),
    ]:
        start = weekday_on_or_after(t + timedelta(days=start_offset))
        if start.year != year:  # keep the seed inside the current leave year
            start = weekday_on_or_after(date(year, 1, 8))
        end = start
        while working_days(start, end) < length:
            end += timedelta(days=1)
        leave_rows.append(("E001", leave_type, start.isoformat(), end.isoformat(),
                           working_days(start, end), reason, status,
                           "Usman Tariq" if status == "approved" else None, None, _now()))
    conn.executemany(
        "INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, days, reason, "
        "status, decided_by, decision_note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)", leave_rows)

    # Zahid: one resolved case with an HR reply.
    cur = conn.execute(
        "INSERT INTO hr_cases (employee_id, subject, category, status, source, session_id, transcript,"
        " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
        ("E001", "Payslip shows wrong tax deduction", "Payroll", "resolved", "form", None, None,
         (datetime.now(timezone.utc) - timedelta(days=20)).isoformat(), _now()))
    conn.executemany(
        "INSERT INTO case_messages (case_id, author, body, created_at) VALUES (?,?,?,?)",
        [(cur.lastrowid, "employee", f"My {_month_name(_months_back(1))} payslip shows a higher tax "
                                     "deduction than usual.", _now()),
         (cur.lastrowid, "hr", "Thanks Zahid, the arrears were taxed in one month. "
                              "Payroll has corrected it in your next salary.", _now())])

    # Kaif: an application at the technical stage.
    conn.execute(
        "INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?)",
        ("APP-1042", "A001", "JOB-102", "Muhammad Kaif", "kaif@example.com", 2, "active",
         "Technical assessment scheduled with the ML team.",
         (datetime.now(timezone.utc) - timedelta(days=12)).isoformat(), _now()))

    # Fahad: onboarding checklist from onboarding.md.
    tasks = [
        ("Upload CNIC or passport copy", "Pre-arrival documents", -2, 1),
        ("Sign employment contract and NDA", "Pre-arrival documents", -1, 1),
        ("Submit bank account details for payroll", "Pre-arrival documents", 0, 0),
        ("Report to reception at 9:00 AM on day one", "Day one schedule", 5, 0),
        ("Collect laptop, badge and set up email and Slack", "Day one with IT", 5, 0),
        ("Meet your onboarding buddy", "First week", 6, 0),
        ("Complete security and GDPR compliance training", "First week", 9, 0),
        ("Agree 30-60-90 day goals with your manager", "First week", 10, 0),
    ]
    conn.executemany(
        "INSERT INTO onboarding_tasks (employee_id, title, detail, due_date, done) VALUES (?,?,?,?,?)",
        [("E002", title, detail, (t + timedelta(days=off)).isoformat(), done)
         for title, detail, off, done in tasks])

    from app.demo_data import seed_records
    seed_records(conn, t, working_days, weekday_on_or_after, _now)


def _seed_payslips(conn) -> None:
    # Six months for the two salaried personas. The latest month includes one-off
    # increment arrears (taxed in that month), which matches Zahid's resolved case.
    for emp, basic, housing, utilities in (("E001", 3200, 1280, 320), ("H001", 4100, 1640, 410)):
        for back in (6, 5, 4, 3, 2, 1):   # six months of payslips
            period = _months_back(back)
            earnings = [{"label": "Basic salary", "amount": basic},
                        {"label": "House rent allowance", "amount": housing},
                        {"label": "Utilities allowance", "amount": utilities}]
            if back <= 2:
                earnings.append({"label": "Wellness gym stipend", "amount": 60})
            if back == 1:
                earnings.append({"label": "Increment arrears (one-off)", "amount": 400})
            gross = sum(e["amount"] for e in earnings)
            deductions = [{"label": "Income tax", "amount": round(gross * (0.14 if back == 1 else 0.12))},
                          {"label": "Health insurance contribution", "amount": 45}]
            y, m = map(int, period.split("-"))
            conn.execute("INSERT INTO payslips (employee_id, period, pay_date, earnings, deductions) VALUES (?,?,?,?,?)",
                         (emp, period, _pay_date(y, m).isoformat(), json.dumps(earnings), json.dumps(deductions)))

    conn.execute("INSERT INTO notifications (person_id, kind, text, link, read, created_at) VALUES (?,?,?,?,?,?)",
                 ("E001", "case", "HR replied to your case HR-0001 about your payslip.", "#cases", 0, _now()))


def _months_back(n: int) -> str:
    """'YYYY-MM' for n months before the current month."""
    y, m = today().year, today().month - n
    while m <= 0:
        y, m = y - 1, m + 12
    return f"{y}-{m:02d}"


def _month_name(period: str) -> str:
    y, m = map(int, period.split("-"))
    return date(y, m, 1).strftime("%B %Y")


def _pay_date(year: int, month: int) -> date:
    """benefits_payroll.md: paid on the 28th, or the preceding working day if it is a weekend."""
    d = date(year, month, 28)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


# ---------------------------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------------------------
def notify(person_id: str, kind: str, text: str, link: str = "") -> None:
    with get_db_connection() as conn:
        conn.execute("INSERT INTO notifications (person_id, kind, text, link, read, created_at) VALUES (?,?,?,?,?,?)",
                     (person_id, kind, text, link, 0, _now()))
        conn.commit()


def notify_hr(kind: str, text: str, link: str = "#console") -> None:
    with get_db_connection() as conn:
        hr_ids = [r["id"] for r in conn.execute("SELECT id FROM employees WHERE role = 'hr'").fetchall()]
    for pid in hr_ids:
        notify(pid, kind, text, link)


def list_notifications(person: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Stored notifications plus computed reminders (onboarding tasks due within 2 days)."""
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM notifications WHERE person_id = ? ORDER BY id DESC LIMIT 30", (person["id"],)).fetchall()]
    if person["role"] == "new_hire":
        for t in onboarding_tasks(person):
            due = date.fromisoformat(t["due_date"])
            if not t["done"] and (due - today()).days <= 2:
                rows.insert(0, {"id": None, "kind": "reminder", "read": 0, "link": "#myhr", "created_at": _now(),
                                "text": f"Onboarding task {'overdue' if due < today() else 'due soon'}: {t['title']}"})
    return rows


def mark_notifications_read(person: Dict[str, Any]) -> None:
    with get_db_connection() as conn:
        conn.execute("UPDATE notifications SET read = 1 WHERE person_id = ?", (person["id"],))
        conn.commit()


# ---------------------------------------------------------------------------------------------
# Payslips
# ---------------------------------------------------------------------------------------------
def payslips_for(person: Dict[str, Any]) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM payslips WHERE employee_id = ? ORDER BY period DESC",
                            (person["id"],)).fetchall()
    out = []
    for r in rows:
        slip = dict(r)
        slip["earnings"] = json.loads(slip["earnings"])
        slip["deductions"] = json.loads(slip["deductions"])
        slip["gross"] = sum(e["amount"] for e in slip["earnings"])
        slip["total_deductions"] = sum(d["amount"] for d in slip["deductions"])
        slip["net"] = slip["gross"] - slip["total_deductions"]
        slip["month"] = _month_name(slip["period"])
        out.append(slip)
    return out


def explain_payslip(person: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Latest payslip and a line-by-line explanation of what changed since the previous one."""
    slips = payslips_for(person)
    if not slips:
        return None
    latest = slips[0]
    changes = []
    if len(slips) > 1:
        prev = slips[1]
        for kind in ("earnings", "deductions"):
            before = {x["label"]: x["amount"] for x in prev[kind]}
            after = {x["label"]: x["amount"] for x in latest[kind]}
            for label in list(dict.fromkeys(list(before) + list(after))):
                delta = after.get(label, 0) - before.get(label, 0)
                if delta:
                    changes.append({"label": label, "kind": kind, "delta": delta,
                                    "new": label not in before, "removed": label not in after})
        latest["previous_month"] = prev["month"]
        latest["net_change"] = latest["net"] - prev["net"]
    latest["changes"] = changes
    return latest


# ---------------------------------------------------------------------------------------------
# People
# ---------------------------------------------------------------------------------------------
def list_personas() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT id, name, role, title FROM employees ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def get_person(person_id: Optional[str]) -> Optional[Dict[str, Any]]:
    if not person_id:
        return None
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM employees WHERE id = ?", (person_id,)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------------------------
# Leave
# ---------------------------------------------------------------------------------------------
def annual_entitlement(person: Dict[str, Any], year: int) -> int:
    """20 days a year, pro-rata at 1.67 days per completed month in the year of joining."""
    joined = date.fromisoformat(person["join_date"]) if person.get("join_date") else None
    if joined and joined.year == year:
        months = max(0, (today().year - joined.year) * 12 + today().month - joined.month)
        return min(20, round(1.67 * months))
    return LEAVE_TYPES["annual"]["days"]


def leave_summary(person: Dict[str, Any]) -> Dict[str, Any]:
    year = today().year
    with get_db_connection() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM leave_requests WHERE employee_id = ? ORDER BY start_date DESC",
            (person["id"],)).fetchall()]
    balances = []
    for t in BALANCE_TYPES:
        entitled = annual_entitlement(person, year) if t == "annual" else LEAVE_TYPES[t]["days"]
        in_year = [r for r in rows if r["leave_type"] == t and r["start_date"].startswith(str(year))]
        used = sum(r["days"] for r in in_year if r["status"] == "approved")
        pending = sum(r["days"] for r in in_year if r["status"] == "pending")
        balances.append({"type": t, "label": LEAVE_TYPES[t]["label"], "entitled": entitled,
                         "used": used, "pending": pending,
                         "available": max(0, entitled - used - pending)})
    return {"year": year, "balances": balances, "requests": rows}


def validate_leave(person: Dict[str, Any], leave_type: str, start: date, end: date) -> Dict[str, Any]:
    """Applies the leave policy. Returns {errors: [...], warnings: [...], days: n}."""
    errors: List[str] = []
    warnings: List[str] = []
    if leave_type not in LEAVE_TYPES:
        return {"errors": ["Unknown leave type."], "warnings": [], "days": 0}
    if person["role"] not in ("employee", "hr"):
        return {"errors": ["Only current employees can apply for leave."], "warnings": [], "days": 0}
    if end < start:
        return {"errors": ["The end date is before the start date."], "warnings": [], "days": 0}

    days = leave_days(leave_type, start, end)
    if days == 0:
        return {"errors": ["The selected dates fall on a weekend."], "warnings": [], "days": 0}
    notice = (start - today()).days

    if leave_type == "sick":
        if notice < -SICK_BACKDATE_DAYS:
            errors.append(f"Sick leave can be recorded up to {SICK_BACKDATE_DAYS} days after the absence.")
        if days > SICK_CERTIFICATE_AFTER:
            warnings.append(f"More than {SICK_CERTIFICATE_AFTER} consecutive days: upload a medical "
                            "certificate to the HR portal within 48 hours of returning.")
    elif notice < 0:
        errors.append("The start date is in the past.")

    if leave_type == "annual":
        if days > LONG_ANNUAL_THRESHOLD and notice < LONG_ANNUAL_NOTICE_DAYS:
            errors.append(f"Annual leave longer than {LONG_ANNUAL_THRESHOLD} working days needs "
                          f"{LONG_ANNUAL_NOTICE_DAYS} days' notice and supervisor sign-off.")
        elif notice < ANNUAL_NOTICE_DAYS:
            errors.append(f"Annual leave must be requested at least {ANNUAL_NOTICE_DAYS} days in advance.")
    if leave_type == "casual" and days > CASUAL_MAX_CONSECUTIVE:
        errors.append(f"Casual leave cannot be taken for more than {CASUAL_MAX_CONSECUTIVE} consecutive days.")
    if leave_type == "maternity" and days > LEAVE_TYPES["maternity"]["days"]:
        errors.append("Maternity leave is 90 consecutive days.")
    if leave_type in ("paternity", "bereavement") and days > LEAVE_TYPES[leave_type]["days"]:
        errors.append(f"{LEAVE_TYPES[leave_type]['label']} leave is "
                      f"{LEAVE_TYPES[leave_type]['days']} working days.")

    summary = leave_summary(person)
    if leave_type in BALANCE_TYPES:
        bal = next(b for b in summary["balances"] if b["type"] == leave_type)
        if days > bal["available"]:
            errors.append(f"Not enough {bal['label'].lower()} leave: {bal['available']} days available, "
                          f"{days} requested.")

    active = [r for r in summary["requests"] if r["status"] in ("pending", "approved")]
    for r in active:
        r_start, r_end = date.fromisoformat(r["start_date"]), date.fromisoformat(r["end_date"])
        if not (end < r_start or start > r_end):
            errors.append(f"Overlaps your {r['status']} {r['leave_type']} leave "
                          f"({r['start_date']} to {r['end_date']}).")
            break
        # "Combined" = no working day between this casual leave and an annual leave.
        if {leave_type, r["leave_type"]} == {"casual", "annual"}:
            gap = (working_days(r_end + timedelta(days=1), start - timedelta(days=1)) if r_end < start
                   else working_days(end + timedelta(days=1), r_start - timedelta(days=1)))
            if gap == 0:
                errors.append("Casual leave cannot be combined with annual leave.")
                break
    return {"errors": errors, "warnings": warnings, "days": days}


def create_leave_request(person: Dict[str, Any], leave_type: str, start: date, end: date,
                         reason: str) -> Dict[str, Any]:
    check = validate_leave(person, leave_type, start, end)
    if check["errors"]:
        return {"ok": False, **check}
    with get_db_connection() as conn:
        cur = conn.execute(
            "INSERT INTO leave_requests (employee_id, leave_type, start_date, end_date, days, reason,"
            " status, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (person["id"], leave_type, start.isoformat(), end.isoformat(), check["days"],
             reason, "pending", _now()))
        conn.commit()
    notify_hr("leave", f"{person['name']} requested {check['days']} day{'s' if check['days'] != 1 else ''} of "
                       f"{leave_type} leave ({start:%d %b}–{end:%d %b}).")
    return {"ok": True, "id": cur.lastrowid, **check}


def cancel_leave_request(person: Dict[str, Any], request_id: int) -> bool:
    with get_db_connection() as conn:
        cur = conn.execute(
            "UPDATE leave_requests SET status = 'cancelled' WHERE id = ? AND employee_id = ? "
            "AND status = 'pending'", (request_id, person["id"]))
        conn.commit()
    return cur.rowcount == 1


def pending_leave_requests() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT l.*, e.name, e.title FROM leave_requests l JOIN employees e ON e.id = l.employee_id "
            "WHERE l.status = 'pending' ORDER BY l.start_date").fetchall()
    return [dict(r) for r in rows]


def decide_leave_request(request_id: int, approve: bool, hr_person: Dict[str, Any], note: str) -> bool:
    with get_db_connection() as conn:
        cur = conn.execute(
            "UPDATE leave_requests SET status = ?, decided_by = ?, decision_note = ? "
            "WHERE id = ? AND status = 'pending'",
            ("approved" if approve else "rejected", hr_person["name"], note, request_id))
        conn.commit()
        row = conn.execute("SELECT * FROM leave_requests WHERE id = ?", (request_id,)).fetchone()
    if cur.rowcount == 1:
        notify(row["employee_id"], "leave",
               f"Your {row['leave_type']} leave for {fmt_range(row['start_date'], row['end_date'])} was "
               f"{'approved' if approve else 'rejected'}{': ' + note if note else '.'}", "#myhr")
    return cur.rowcount == 1


def fmt_range(a: str, b: str) -> str:
    da, db = date.fromisoformat(a), date.fromisoformat(b)
    short = lambda d: f"{d.day} {d:%b}"
    return short(da) if da == db else f"{short(da)}–{short(db)}"


# ---------------------------------------------------------------------------------------------
# HR cases
# ---------------------------------------------------------------------------------------------
def create_case(person: Dict[str, Any], subject: str, message: str, category: str,
                source: str, session_id: Optional[str]) -> Dict[str, Any]:
    """Opens an HR case. When created from chat, the session transcript is attached for HR."""
    transcript = None
    if session_id:
        with get_db_connection() as conn:
            rows = conn.execute(
                "SELECT user_msg, bot_msg FROM conversations WHERE session_id = ? ORDER BY id DESC LIMIT 10",
                (session_id,)).fetchall()
        transcript = json.dumps([{"user": r["user_msg"], "bot": r["bot_msg"]} for r in reversed(rows)])
    now = _now()
    with get_db_connection() as conn:
        cur = conn.execute(
            "INSERT INTO hr_cases (employee_id, subject, category, status, source, session_id, transcript,"
            " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)",
            (person["id"], subject, category, "open", source, session_id, transcript, now, now))
        conn.execute("INSERT INTO case_messages (case_id, author, body, created_at) VALUES (?,?,?,?)",
                     (cur.lastrowid, "employee", message, now))
        conn.commit()
    notify_hr("case", f"New case {case_ref(cur.lastrowid)} from {person['name']}: {subject}")
    return get_case(cur.lastrowid)


def case_ref(case_id: int) -> str:
    return f"HR-{case_id:04d}"


def get_case(case_id: int) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT c.*, e.name AS employee_name, e.title AS employee_title FROM hr_cases c "
            "JOIN employees e ON e.id = c.employee_id WHERE c.id = ?", (case_id,)).fetchone()
        if not row:
            return None
        msgs = conn.execute("SELECT author, body, created_at FROM case_messages WHERE case_id = ? "
                            "ORDER BY id", (case_id,)).fetchall()
    case = dict(row)
    case["ref"] = case_ref(case["id"])
    case["messages"] = [dict(m) for m in msgs]
    case["transcript"] = json.loads(case["transcript"]) if case["transcript"] else []
    return case


def list_cases(person_id: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
    query = ("SELECT c.id FROM hr_cases c WHERE (? IS NULL OR c.employee_id = ?) "
             "AND (? IS NULL OR c.status = ?) ORDER BY c.updated_at DESC")
    with get_db_connection() as conn:
        ids = [r["id"] for r in conn.execute(query, (person_id, person_id, status, status)).fetchall()]
    return [get_case(i) for i in ids]


def add_case_message(case_id: int, author: str, body: str, status: Optional[str]) -> Optional[Dict[str, Any]]:
    now = _now()
    with get_db_connection() as conn:
        if not conn.execute("SELECT 1 FROM hr_cases WHERE id = ?", (case_id,)).fetchone():
            return None
        conn.execute("INSERT INTO case_messages (case_id, author, body, created_at) VALUES (?,?,?,?)",
                     (case_id, author, body, now))
        if status:
            conn.execute("UPDATE hr_cases SET status = ?, updated_at = ? WHERE id = ?", (status, now, case_id))
        else:
            conn.execute("UPDATE hr_cases SET updated_at = ? WHERE id = ?", (now, case_id))
        conn.commit()
    case = get_case(case_id)
    if author == "hr":
        notify(case["employee_id"], "case", f"HR replied to your case {case['ref']}: {case['subject']}", "#cases")
    else:
        notify_hr("case", f"{case['employee_name']} replied on {case['ref']}: {case['subject']}")
    return case


# ---------------------------------------------------------------------------------------------
# HR-written answers (closing knowledge gaps)
# ---------------------------------------------------------------------------------------------
def add_kb_entry(question: str, answer: str, topic: str, author: Dict[str, Any],
                 conversation_id: Optional[int]) -> Dict[str, Any]:
    with get_db_connection() as conn:
        cur = conn.execute(
            "INSERT INTO kb_entries (question, answer, topic, author, conversation_id, created_at) VALUES (?,?,?,?,?,?)",
            (question, answer, topic, author["name"], conversation_id, _now()))
        conn.commit()
        row = conn.execute("SELECT * FROM kb_entries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def list_kb_entries() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM kb_entries ORDER BY id DESC").fetchall()]


def delete_kb_entry(entry_id: int) -> bool:
    with get_db_connection() as conn:
        cur = conn.execute("DELETE FROM kb_entries WHERE id = ?", (entry_id,))
        conn.commit()
    return cur.rowcount == 1


# ---------------------------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------------------------
def _application_view(row) -> Dict[str, Any]:
    app = dict(row)
    app["stages"] = APPLICATION_STAGES
    app["stage_name"] = APPLICATION_STAGES[app["stage"]]
    return app


def create_application(job_id: str, name: str, email: str, applicant_id: Optional[str]) -> Dict[str, Any]:
    with get_db_connection() as conn:
        n = conn.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
        ref = f"APP-{1043 + n}"
        active = conn.execute(
            "SELECT COUNT(*) FROM applications WHERE lower(email) = lower(?) AND status = 'active'",
            (email,)).fetchone()[0]
        if active >= 2:  # job_applications.md: at most 2 positions at the same time
            return {"ok": False, "error": "You can apply for at most 2 open positions at the same time."}
        if conn.execute("SELECT 1 FROM applications WHERE lower(email) = lower(?) AND job_id = ?",
                        (email, job_id)).fetchone():
            return {"ok": False, "error": "You have already applied for this position."}
        now = _now()
        conn.execute("INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (ref, applicant_id, job_id, name, email, 0, "active",
                      "We review every application within 10 working days.", now, now))
        conn.commit()
        row = conn.execute("SELECT * FROM applications WHERE ref = ?", (ref,)).fetchone()
    return {"ok": True, "application": _application_view(row)}


def find_application(ref: str, email: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM applications WHERE upper(ref) = upper(?) AND lower(email) = lower(?)",
                           (ref.strip(), email.strip())).fetchone()
    return _application_view(row) if row else None


def applications_for(person: Dict[str, Any]) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM applications WHERE applicant_id = ? OR lower(email) = lower(?) "
                            "ORDER BY created_at DESC", (person["id"], person["email"] or "")).fetchall()
    return [_application_view(r) for r in rows]


# ---------------------------------------------------------------------------------------------
# Onboarding
# ---------------------------------------------------------------------------------------------
def onboarding_tasks(person: Dict[str, Any]) -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM onboarding_tasks WHERE employee_id = ? ORDER BY due_date, id",
                            (person["id"],)).fetchall()
    return [dict(r) for r in rows]


def set_task_done(person: Dict[str, Any], task_id: int, done: bool) -> bool:
    with get_db_connection() as conn:
        cur = conn.execute("UPDATE onboarding_tasks SET done = ? WHERE id = ? AND employee_id = ?",
                           (1 if done else 0, task_id, person["id"]))
        conn.commit()
    return cur.rowcount == 1
