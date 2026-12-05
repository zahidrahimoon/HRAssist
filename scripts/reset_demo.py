"""
Resets the demo people's records (leave, cases, applications, onboarding, payslips, notifications)
to the seeded state, so every user-study participant starts from the same data.

Keeps what the study measures: participants' conversations and feedback, survey responses and HR
knowledge answers. The demo history (session ids starting with "demo-") is regenerated.

    .venv/bin/python scripts/reset_demo.py        # run between participants (server may stay up)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import get_db_connection  # noqa: E402
from app.hr import seed_demo_data  # noqa: E402

TABLES = ["case_messages", "hr_cases", "leave_requests", "applications", "onboarding_tasks",
          "notifications", "payslips", "employees"]

with get_db_connection() as conn:
    for table in TABLES:
        conn.execute(f"DELETE FROM {table}")
    # The demo history is regenerated relative to today; participants' chats are never touched.
    conn.execute("DELETE FROM feedback WHERE conversation_id IN "
                 "(SELECT id FROM conversations WHERE session_id LIKE 'demo-%')")
    conn.execute("DELETE FROM conversations WHERE session_id LIKE 'demo-%'")
    seed_demo_data(conn)
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
print("Demo records reset:", ", ".join(f"{t} {n}" for t, n in counts.items()))
