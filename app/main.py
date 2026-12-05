"""
Main FastAPI Application for HRAssist.
Handles API routing, static file mounting, RAG pipeline orchestration, and analytics.
"""
import time
import json
from pathlib import Path
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware

from app.config import STATIC_DIR, KNOWLEDGE_BASE_DIR
from app.schemas import (
    ChatRequest,
    ChatResponse,
    SourceItem,
    FeedbackRequest,
    FeedbackResponse,
    JobItem,
    StatsResponse,
    SUSRequest,
    SUSStatsResponse,
    LeaveRequestIn,
    CaseIn,
    CaseReplyIn,
    LeaveDecisionIn,
    ApplicationIn,
    TaskIn,
    KBEntryIn,
)
from app.retriever import reload_retriever
from app import hr
from app.actions import starters_for
from app.database import (
    init_db,
    list_chats,
    get_chat,
    save_conversation,
    save_feedback,
    conversation_exists,
    get_recent_history,
    get_stats,
    save_sus_response,
    sus_code_used,
    get_sus_stats,
    get_hr_overview,
)
from app.retriever import get_retriever
from app.pipeline import answer_question


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: initialize database tables and pre-load retriever index
    init_db()
    get_retriever()
    yield


app = FastAPI(
    title="HRAssist API",
    description="Intelligent RAG HR Chatbot for Nexora Technologies",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS for local testing & development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def current_person(x_persona: Optional[str] = Header(None)) -> Optional[Dict[str, Any]]:
    """
    Demo identity: the UI sends the chosen persona in the X-Persona header.
    There is no real authentication; all people and records are fictional.
    """
    return hr.get_person(x_persona)


def require_person(person: Optional[Dict[str, Any]] = Depends(current_person)) -> Dict[str, Any]:
    if person is None:
        raise HTTPException(status_code=401, detail="Choose a profile first.")
    return person


def require_hr(person: Dict[str, Any] = Depends(require_person)) -> Dict[str, Any]:
    if person["role"] != "hr":
        raise HTTPException(status_code=403, detail="HR access only.")
    return person


@app.get("/api/me/chats")
def my_chats(offset: int = 0, limit: int = 3, person: Optional[Dict[str, Any]] = Depends(current_person)):
    """This profile's past chats, newest first (the sidebar shows 3 and loads more on request)."""
    return list_chats(person["id"] if person else None, max(0, offset), min(max(1, limit), 20))


@app.get("/api/me/chats/{session_id}")
def my_chat(session_id: str, person: Optional[Dict[str, Any]] = Depends(current_person)):
    turns = get_chat(session_id, person["id"] if person else None)
    if not turns:
        raise HTTPException(status_code=404, detail="Chat not found.")
    return {"session_id": session_id, "turns": turns}


@app.post("/api/chat", response_model=ChatResponse)
def chat_endpoint(payload: ChatRequest, person: Optional[Dict[str, Any]] = Depends(current_person)):
    """
    Core RAG conversational endpoint: runs the shared pipeline and logs the turn in SQLite.
    Declared with plain `def` so FastAPI runs it in a worker thread; the Claude call is blocking
    and would otherwise freeze the server for every other user while it waits.
    """
    start_time = time.time()
    user_msg = payload.message.strip()
    session_id = payload.session_id.strip()

    if not user_msg:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Message cannot be empty."
        )

    history = get_recent_history(session_id, limit=4)
    result = answer_question(user_msg, history, person=person)
    latency_ms = round((time.time() - start_time) * 1000, 2)

    conv_id = save_conversation(
        session_id=session_id,
        user_msg=user_msg,
        bot_msg=result.answer,
        intent=result.intent,
        sources=[{k: s.get(k) for k in ("file", "heading", "title", "text")} for s in result.sources],
        latency_ms=latency_ms,
        persona_id=person["id"] if person else None,
        grounded=result.grounding["verified"] if result.grounding and result.used_llm else None,
        sensitive=result.sensitive,
    )
    return ChatResponse(
        answer=result.answer,
        sources=[SourceItem(**s) for s in result.sources],
        intent=result.intent,
        conversation_id=conv_id,
        latency_ms=latency_ms,
        escalated=result.escalated,
        card=result.card,
        suggestions=result.suggestions,
        grounding=result.grounding,
        sensitive=result.sensitive,
    )


@app.get("/api/jobs", response_model=List[JobItem])
async def get_jobs():
    """Returns currently open vacancies at Nexora Technologies."""
    jobs_file = KNOWLEDGE_BASE_DIR / "jobs.json"
    if not jobs_file.exists():
        return []
    with open(jobs_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data


@app.post("/api/feedback", response_model=FeedbackResponse)
async def submit_feedback(payload: FeedbackRequest):
    """Stores user thumbs-up (1) or thumbs-down (-1) rating."""
    if payload.rating not in (1, -1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating must be either 1 (positive) or -1 (negative)."
        )
    if not conversation_exists(payload.conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found.")
    save_feedback(payload.conversation_id, payload.rating, payload.reason.strip())
    return FeedbackResponse(
        status="success",
        message="Feedback successfully recorded. Thank you!"
    )


@app.get("/api/stats", response_model=StatsResponse)
async def get_analytics_stats():
    """Computes usage statistics and performance metrics for the admin dashboard."""
    stats = get_stats()
    return StatsResponse(**stats)


@app.post("/api/sus")
def submit_sus(payload: SUSRequest):
    """Stores one System Usability Scale questionnaire (ten answers on a 1-5 scale)."""
    if any(a not in (1, 2, 3, 4, 5) for a in payload.answers):
        raise HTTPException(status_code=400, detail="Each SUS answer must be between 1 and 5.")
    if not payload.consent:
        raise HTTPException(status_code=400, detail="Consent is required.")
    if any(t not in ("done", "difficult", "failed") for t in payload.tasks):
        raise HTTPException(status_code=400, detail="Unknown task outcome.")
    if sus_code_used(payload.participant_code):
        raise HTTPException(status_code=409, detail="This participant code has already submitted.")
    score = save_sus_response(payload.answers, payload.participant_code, payload.tasks, payload.comment.strip())
    return {"status": "success", "score": score}


@app.get("/api/sus/stats", response_model=SUSStatsResponse)
def sus_stats():
    """Aggregate SUS results for the admin dashboard and the paper."""
    return SUSStatsResponse(**get_sus_stats())


@app.get("/api/health")
async def health_check():
    """Service health check endpoint."""
    return {"status": "healthy", "service": "HRAssist", "version": "1.0.0"}


# ---------------------------------------------------------------------------------------------
# Personal self-service (demo personas)
# ---------------------------------------------------------------------------------------------
@app.get("/api/personas")
def personas():
    return hr.list_personas()


@app.get("/api/me")
def me(person: Optional[Dict[str, Any]] = Depends(current_person)):
    """The current persona (or null) and the empty-screen suggestions for it."""
    return {"person": person, "starters": starters_for(person)}


@app.get("/api/me/leave")
def my_leave(person: Dict[str, Any] = Depends(require_person)):
    return hr.leave_summary(person)


@app.post("/api/me/leave/check")
def check_leave(payload: LeaveRequestIn, person: Dict[str, Any] = Depends(require_person)):
    """Validates dates against the leave policy without creating a request (live form feedback)."""
    return hr.validate_leave(person, payload.leave_type, payload.start_date, payload.end_date)


@app.post("/api/me/leave")
def apply_leave(payload: LeaveRequestIn, person: Dict[str, Any] = Depends(require_person)):
    result = hr.create_leave_request(person, payload.leave_type, payload.start_date,
                                     payload.end_date, payload.reason.strip())
    if not result["ok"]:
        raise HTTPException(status_code=422, detail=result["errors"])
    return result


@app.post("/api/me/leave/{request_id}/cancel")
def cancel_leave(request_id: int, person: Dict[str, Any] = Depends(require_person)):
    if not hr.cancel_leave_request(person, request_id):
        raise HTTPException(status_code=404, detail="No pending request with that ID.")
    return {"status": "cancelled"}


@app.get("/api/me/cases")
def my_cases(person: Dict[str, Any] = Depends(require_person)):
    return hr.list_cases(person["id"])


@app.post("/api/cases")
def open_case(payload: CaseIn, person: Dict[str, Any] = Depends(require_person)):
    return hr.create_case(person, payload.subject.strip(), payload.message.strip(),
                          payload.category.strip() or "General", payload.source, payload.session_id)


@app.post("/api/me/cases/{case_id}/reply")
def reply_my_case(case_id: int, payload: CaseReplyIn, person: Dict[str, Any] = Depends(require_person)):
    case = hr.get_case(case_id)
    if not case or case["employee_id"] != person["id"]:
        raise HTTPException(status_code=404, detail="Case not found.")
    return hr.add_case_message(case_id, "employee", payload.message.strip(),
                               "open" if case["status"] == "resolved" else None)


@app.get("/api/me/applications")
def my_applications(person: Dict[str, Any] = Depends(require_person)):
    return hr.applications_for(person)


@app.post("/api/applications")
def apply_for_job(payload: ApplicationIn, person: Optional[Dict[str, Any]] = Depends(current_person)):
    jobs = {j["id"] for j in json.loads((KNOWLEDGE_BASE_DIR / "jobs.json").read_text(encoding="utf-8"))}
    if payload.job_id not in jobs:
        raise HTTPException(status_code=404, detail="Unknown position.")
    result = hr.create_application(payload.job_id, payload.name.strip(), payload.email.strip(),
                                   person["id"] if person and person["role"] == "applicant" else None)
    if not result["ok"]:
        raise HTTPException(status_code=409, detail=result["error"])
    return result["application"]


@app.get("/api/applications/{ref}")
def lookup_application(ref: str, email: str):
    app_ = hr.find_application(ref, email)
    if not app_:
        raise HTTPException(status_code=404, detail="No application matches that reference and email.")
    return app_


@app.get("/api/me/notifications")
def my_notifications(person: Dict[str, Any] = Depends(require_person)):
    items = hr.list_notifications(person)
    return {"unread": sum(1 for n in items if not n["read"]), "items": items}


@app.post("/api/me/notifications/read")
def read_notifications(person: Dict[str, Any] = Depends(require_person)):
    hr.mark_notifications_read(person)
    return {"status": "ok"}


@app.get("/api/me/payslips")
def my_payslips(person: Dict[str, Any] = Depends(require_person)):
    return {"payslips": hr.payslips_for(person), "explained": hr.explain_payslip(person)}


@app.get("/api/me/onboarding")
def my_onboarding(person: Dict[str, Any] = Depends(require_person)):
    return hr.onboarding_tasks(person)


@app.post("/api/me/onboarding/{task_id}")
def update_task(task_id: int, payload: TaskIn, person: Dict[str, Any] = Depends(require_person)):
    if not hr.set_task_done(person, task_id, payload.done):
        raise HTTPException(status_code=404, detail="Task not found.")
    return {"status": "ok"}


@app.get("/letter", response_class=HTMLResponse)
def employment_letter(persona: str):
    """Printable employment verification letter for an employee persona (opened in a new tab)."""
    person = hr.get_person(persona)
    if not person or person["role"] not in ("employee", "hr"):
        raise HTTPException(status_code=404, detail="Letters are available to current employees.")
    from datetime import date as _date
    from html import escape
    joined = _date.fromisoformat(person["join_date"]).strftime("%d %B %Y")
    issued = _date.today().strftime("%d %B %Y")
    body = (STATIC_DIR / "letter.html").read_text(encoding="utf-8")
    for key, value in {"NAME": person["name"], "TITLE": person["title"], "DEPARTMENT": person["department"],
                       "JOINED": joined, "ISSUED": issued, "REF": f"NX-EVL-{person['id']}-{_date.today():%Y%m%d}",
                       "PRONOUN": "she" if person["gender"] == "female" else "he"}.items():
        body = body.replace("{{" + key + "}}", escape(value or ""))
    return HTMLResponse(body)


# ---------------------------------------------------------------------------------------------
# HR console
# ---------------------------------------------------------------------------------------------
@app.get("/api/hr/overview")
def hr_overview(days: int = 14, _: Dict[str, Any] = Depends(require_hr)):
    days = days if days in (14, 30, 90, 180) else 14
    return {**get_hr_overview(days), "sus": get_sus_stats()}


@app.get("/api/hr/cases")
def hr_cases(status_filter: Optional[str] = None, _: Dict[str, Any] = Depends(require_hr)):
    return hr.list_cases(status=status_filter)


@app.post("/api/hr/cases/{case_id}/reply")
def hr_reply(case_id: int, payload: CaseReplyIn, _: Dict[str, Any] = Depends(require_hr)):
    if payload.status and payload.status not in hr.CASE_STATUSES:
        raise HTTPException(status_code=400, detail="Unknown status.")
    case = hr.add_case_message(case_id, "hr", payload.message.strip(), payload.status or "in_progress")
    if not case:
        raise HTTPException(status_code=404, detail="Case not found.")
    return case


@app.get("/api/hr/leave")
def hr_pending_leave(_: Dict[str, Any] = Depends(require_hr)):
    return hr.pending_leave_requests()


@app.post("/api/hr/leave/{request_id}")
def hr_decide_leave(request_id: int, payload: LeaveDecisionIn, person: Dict[str, Any] = Depends(require_hr)):
    if not hr.decide_leave_request(request_id, payload.approve, person, payload.note.strip()):
        raise HTTPException(status_code=404, detail="No pending request with that ID.")
    return {"status": "approved" if payload.approve else "rejected"}


@app.get("/api/hr/kb")
def hr_kb(_: Dict[str, Any] = Depends(require_hr)):
    return hr.list_kb_entries()


@app.post("/api/hr/kb")
def hr_kb_add(payload: KBEntryIn, person: Dict[str, Any] = Depends(require_hr)):
    """HR answers a knowledge gap; the answer is indexed immediately and cited as 'Answers from HR'."""
    entry = hr.add_kb_entry(payload.question.strip(), payload.answer.strip(), payload.topic.strip(),
                            person, payload.conversation_id)
    reload_retriever()
    return entry


@app.delete("/api/hr/kb/{entry_id}")
def hr_kb_delete(entry_id: int, _: Dict[str, Any] = Depends(require_hr)):
    if not hr.delete_kb_entry(entry_id):
        raise HTTPException(status_code=404, detail="Entry not found.")
    reload_retriever()
    return {"status": "deleted"}


@app.get("/admin")
async def serve_admin_dashboard():
    """The dashboard is now the HR console inside the main app."""
    return RedirectResponse("/#console")


@app.get("/survey")
async def serve_survey():
    return FileResponse(STATIC_DIR / "survey.html")


# Mount Static Assets and Root HTML
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
async def serve_index():
    index_html = STATIC_DIR / "index.html"
    if index_html.exists():
        return FileResponse(index_html)
    return {"message": "HRAssist API is running. Place static files in static/ to serve UI."}
