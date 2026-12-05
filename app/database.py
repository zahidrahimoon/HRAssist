"""
Database module for HRAssist using SQLite.
Stores conversation logs, user feedback, and computes analytics.
"""
import sqlite3
import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from app.config import DATABASE_PATH
from app.trust import redact_pii

_db_initialized = False


def get_db_connection() -> sqlite3.Connection:
    global _db_initialized
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    if not _db_initialized:
        _db_initialized = True
        _initialize(conn)
    return conn


def _create_tables(conn: sqlite3.Connection):
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            user_msg TEXT NOT NULL,
            bot_msg TEXT NOT NULL,
            intent TEXT NOT NULL,
            sources TEXT,
            latency_ms REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            rating INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sus_responses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            participant_role TEXT,
            answers TEXT NOT NULL,
            score REAL NOT NULL,
            comment TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()


def _add_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """Adds a column to an existing table (upgrades databases created by earlier versions)."""
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def _initialize(conn: sqlite3.Connection) -> None:
    """Creates all tables, upgrades old ones, and seeds the demo personas once."""
    from app.hr import create_hr_tables, seed_demo_data
    _create_tables(conn)
    _add_column(conn, "conversations", "persona_id", "TEXT")
    _add_column(conn, "feedback", "reason", "TEXT")
    _add_column(conn, "conversations", "grounded", "INTEGER")   # 1 verified, 0 unsupported figures, NULL n/a
    _add_column(conn, "conversations", "sensitive", "TEXT")
    _add_column(conn, "sus_responses", "participant_code", "TEXT")
    _add_column(conn, "sus_responses", "tasks", "TEXT")
    create_hr_tables(conn)
    conn.commit()
    seed_demo_data(conn)


def init_db():
    """Called at startup; the first connection initialises the database."""
    get_db_connection().close()


def save_conversation(
    session_id: str,
    user_msg: str,
    bot_msg: str,
    intent: str,
    sources: List[Dict[str, str]],
    latency_ms: float,
    persona_id: str = None,
    grounded: Optional[bool] = None,
    sensitive: Optional[str] = None,
) -> int:
    """Saves a single conversation turn and returns its conversation ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        sources_str = json.dumps(sources)
        now_utc = datetime.now(timezone.utc).isoformat()
        cursor.execute(
            """
            INSERT INTO conversations (session_id, user_msg, bot_msg, intent, sources, latency_ms,
                                       created_at, persona_id, grounded, sensitive)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            # Questions are stored with CNIC / phone / card numbers redacted.
            (session_id, redact_pii(user_msg), bot_msg, intent, sources_str, latency_ms, now_utc, persona_id,
             None if grounded is None else int(grounded), sensitive)
        )
        conn.commit()
        return cursor.lastrowid


def save_feedback(conversation_id: int, rating: int, reason: str = "") -> bool:
    """Records user feedback (1 for thumbs up, -1 for thumbs down) with an optional reason."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        now_utc = datetime.now(timezone.utc).isoformat()
        cursor.execute(
            """
            INSERT INTO feedback (conversation_id, rating, created_at, reason)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, rating, now_utc, reason or None)
        )
        conn.commit()
        return True


def conversation_exists(conversation_id: int) -> bool:
    """True if a conversation turn with this ID has been logged."""
    with get_db_connection() as conn:
        row = conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return row is not None


def sus_score(answers: List[int]) -> float:
    """
    Standard System Usability Scale score (Brooke, 1996) from ten 1-5 answers.
    Odd items are positive (score - 1), even items negative (5 - score); the sum x 2.5 gives 0-100.
    """
    odd = sum(a - 1 for a in answers[0::2])
    even = sum(5 - a for a in answers[1::2])
    return (odd + even) * 2.5


TASK_NAMES = ["Policy question", "Leave balance", "Leave request", "Pay", "Talk to HR", "Application status"]


def sus_code_used(code: str) -> bool:
    with get_db_connection() as conn:
        return conn.execute("SELECT 1 FROM sus_responses WHERE participant_code = ?", (code,)).fetchone() is not None


def save_sus_response(answers: List[int], participant_code: str, tasks: List[str], comment: str) -> float:
    """Stores one participant's task outcomes and SUS questionnaire; returns the SUS score."""
    score = sus_score(answers)
    with get_db_connection() as conn:
        conn.execute(
            "INSERT INTO sus_responses (participant_role, participant_code, tasks, answers, score, comment, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("classmate (non-author)", participant_code, json.dumps(tasks), json.dumps(answers), score, comment,
             datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    return score


def get_sus_stats() -> Dict[str, Any]:
    """Count, mean, standard deviation, range and per-item mean of all SUS responses."""
    with get_db_connection() as conn:
        rows = conn.execute("SELECT answers, score, tasks FROM sus_responses").fetchall()
    scores = [row["score"] for row in rows]
    n = len(scores)
    if n == 0:
        return {"count": 0, "mean": 0.0, "std": 0.0, "min": 0.0, "max": 0.0, "item_means": [], "tasks": []}
    task_rows = [json.loads(r["tasks"]) for r in rows if r["tasks"]]
    tasks = [{"task": name,
              "done": sum(t[i] == "done" for t in task_rows),
              "difficult": sum(t[i] == "difficult" for t in task_rows),
              "failed": sum(t[i] == "failed" for t in task_rows)}
             for i, name in enumerate(TASK_NAMES)] if task_rows else []
    mean = sum(scores) / n
    std = (sum((s - mean) ** 2 for s in scores) / (n - 1)) ** 0.5 if n > 1 else 0.0
    answers = [json.loads(row["answers"]) for row in rows]
    item_means = [round(sum(a[i] for a in answers) / n, 2) for i in range(10)]
    return {"count": n, "mean": round(mean, 1), "std": round(std, 1),
            "min": min(scores), "max": max(scores), "item_means": item_means, "tasks": tasks}


def get_recent_history(session_id: str, limit: int = 4) -> List[Tuple[str, str]]:
    """Returns the last `limit` turns of conversation for context continuity."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT user_msg, bot_msg FROM conversations
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit)
        )
        rows = cursor.fetchall()
        # Return in chronological order
        return [(row["user_msg"], row["bot_msg"]) for row in reversed(rows)]


# Chat history. Seeded showcase chats use "demo-chat-" ids; the analytics-only demo stream ("demo-<date>")
# has no real answers, so it is never listed.
_LISTABLE = "(c.session_id NOT LIKE 'demo-%' OR c.session_id LIKE 'demo-chat-%')"


def list_chats(persona_id: Optional[str], offset: int = 0, limit: int = 3) -> Dict[str, Any]:
    who = "c.persona_id = ?" if persona_id else "c.persona_id IS NULL"
    args = (persona_id,) if persona_id else ()
    with get_db_connection() as conn:
        total = conn.execute(f"SELECT COUNT(DISTINCT c.session_id) FROM conversations c WHERE {who} AND {_LISTABLE}",
                             args).fetchone()[0]
        rows = conn.execute(
            f"SELECT c.session_id, MAX(c.created_at) AS updated_at, COUNT(*) AS turns, "
            f"(SELECT user_msg FROM conversations f WHERE f.session_id = c.session_id ORDER BY f.id LIMIT 1) AS title "
            f"FROM conversations c WHERE {who} AND {_LISTABLE} GROUP BY c.session_id "
            f"ORDER BY MAX(c.id) DESC LIMIT ? OFFSET ?", (*args, limit, offset)).fetchall()
    return {"total": total, "chats": [dict(r) for r in rows]}


def get_chat(session_id: str, persona_id: Optional[str]) -> List[Dict[str, Any]]:
    who = "persona_id = ?" if persona_id else "persona_id IS NULL"
    args = (session_id, persona_id) if persona_id else (session_id,)
    with get_db_connection() as conn:
        rows = conn.execute(f"SELECT id, user_msg, bot_msg, intent, sources, created_at FROM conversations "
                            f"WHERE session_id = ? AND {who} ORDER BY id", args).fetchall()
    return [{**dict(r), "sources": json.loads(r["sources"] or "[]")} for r in rows]


def get_stats() -> Dict[str, Any]:
    """Computes aggregate analytics for the admin dashboard."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        
        # Total conversations
        cursor.execute("SELECT COUNT(*) AS total FROM conversations")
        total_conv = cursor.fetchone()["total"] or 0
        
        # Intent counts
        cursor.execute("SELECT intent, COUNT(*) AS cnt FROM conversations GROUP BY intent")
        intent_rows = cursor.fetchall()
        intent_counts = {row["intent"]: row["cnt"] for row in intent_rows}
        
        # Average latency
        cursor.execute("SELECT AVG(latency_ms) AS avg_lat FROM conversations")
        avg_lat = cursor.fetchone()["avg_lat"] or 0.0
        
        # Out of scope percentage
        out_of_scope_cnt = intent_counts.get("out_of_scope", 0)
        out_of_scope_pct = (out_of_scope_cnt / total_conv * 100.0) if total_conv > 0 else 0.0
        
        # Feedback stats
        cursor.execute("SELECT COUNT(*) AS total_fb, SUM(CASE WHEN rating = 1 THEN 1 ELSE 0 END) AS pos_fb FROM feedback")
        fb_row = cursor.fetchone()
        total_fb = fb_row["total_fb"] or 0
        pos_fb = fb_row["pos_fb"] or 0
        pos_fb_pct = (pos_fb / total_fb * 100.0) if total_fb > 0 else 0.0
        
        return {
            "total_conversations": total_conv,
            "intent_counts": intent_counts,
            "average_latency_ms": round(avg_lat, 2),
            "positive_feedback_pct": round(pos_fb_pct, 1),
            "out_of_scope_pct": round(out_of_scope_pct, 1)
        }


# Intents that are greetings or personal-data actions, not knowledge questions.
NON_KNOWLEDGE_INTENTS = ("greeting",)


def get_hr_overview(days: int = 14) -> Dict[str, Any]:
    """
    Analytics for the HR console.
    - self_service_rate: share of knowledge questions answered without escalation and without a
      thumbs-down (the bot resolved it on its own). Greetings are excluded.
    - knowledge_gaps: escalated questions and thumbs-down answers, newest first, for HR to fix.
    """
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT c.id, c.user_msg, c.intent, c.created_at, c.latency_ms, "
            "(SELECT rating FROM feedback f WHERE f.conversation_id = c.id ORDER BY f.id DESC LIMIT 1) AS rating, "
            "(SELECT reason FROM feedback f WHERE f.conversation_id = c.id ORDER BY f.id DESC LIMIT 1) AS reason, "
            "c.grounded, c.sensitive "
            "FROM conversations c ORDER BY c.id DESC").fetchall()
        answered_gaps = {r[0] for r in conn.execute(
            "SELECT conversation_id FROM kb_entries WHERE conversation_id IS NOT NULL").fetchall()}
        kb_count = conn.execute("SELECT COUNT(*) FROM kb_entries").fetchone()[0]
        cases = conn.execute("SELECT status, created_at, updated_at FROM hr_cases").fetchall()
        pending_leave = conn.execute(
            "SELECT COUNT(*) FROM leave_requests WHERE status = 'pending'").fetchone()[0]

    today = datetime.now(timezone.utc).date()
    since = (today - timedelta(days=days - 1)).isoformat()
    rows = [r for r in rows if r["created_at"][:10] >= since]   # every figure covers the chosen period
    questions = [r for r in rows if r["intent"] not in NON_KNOWLEDGE_INTENTS]
    escalated = [r for r in questions if r["intent"] == "out_of_scope"]
    negative = [r for r in questions if r["rating"] == -1]
    resolved = [r for r in questions if r["intent"] != "out_of_scope" and r["rating"] != -1]
    rated = [r for r in rows if r["rating"] is not None]

    # Daily bars up to a month; weekly bars for longer periods, so the chart stays readable.
    step = 1 if days <= 31 else 7
    trend = []
    for i in range(days - 1, -1, -step):
        start = today - timedelta(days=i)
        end = min(start + timedelta(days=step - 1), today)
        bucket = [r for r in questions if start.isoformat() <= r["created_at"][:10] <= end.isoformat()]
        trend.append({"date": start.isoformat(), "questions": len(bucket), "bucket_days": step,
                      "escalated": sum(1 for r in bucket if r["intent"] == "out_of_scope")})

    topics: Dict[str, int] = {}
    for r in questions:
        topics[r["intent"]] = topics.get(r["intent"], 0) + 1

    gaps = []
    for r in questions:
        if r["id"] in answered_gaps:
            continue
        if r["intent"] == "out_of_scope" or r["rating"] == -1:
            gaps.append({"conversation_id": r["id"], "question": r["user_msg"], "created_at": r["created_at"],
                         "kind": "Not in policies" if r["intent"] == "out_of_scope" else "Rated unhelpful",
                         "reason": r["reason"] or "", "topic": r["intent"]})

    return {
        "questions": len(questions),
        "self_service_rate": round(len(resolved) / len(questions) * 100, 1) if questions else 0.0,
        "escalation_rate": round(len(escalated) / len(questions) * 100, 1) if questions else 0.0,
        "satisfaction": round(sum(1 for r in rated if r["rating"] == 1) / len(rated) * 100, 1) if rated else None,
        "ratings": len(rated),
        "negative": len(negative),
        "avg_latency_ms": round(sum(r["latency_ms"] for r in rows) / len(rows), 1) if rows else 0.0,
        "open_cases": sum(1 for c in cases if c["status"] != "resolved"),
        "pending_leave": pending_leave,
        "trend": trend,
        "topics": sorted(({"topic": k, "count": v} for k, v in topics.items()), key=lambda x: -x["count"]),
        "knowledge_gaps": gaps[:50],
        "days": days,
        "gaps_closed": len(answered_gaps),
        "hr_answers": kb_count,
        "generated_checked": sum(1 for r in rows if r["grounded"] is not None),
        "generated_unverified": sum(1 for r in rows if r["grounded"] == 0),
        "sensitive_conversations": sum(1 for r in rows if r["sensitive"]),
    }
