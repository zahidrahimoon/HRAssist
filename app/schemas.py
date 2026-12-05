"""
Pydantic models for HRAssist API requests and responses.
"""
from datetime import date
from typing import Any, List, Dict, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., max_length=100, description="Unique session ID for conversation continuity")
    message: str = Field(..., max_length=2000, description="User query or message")


class SourceItem(BaseModel):
    file: str = Field(..., description="Source policy filename")
    heading: str = Field(..., description="Section heading from the policy document")
    title: str = ""
    text: str = ""


class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceItem] = []
    intent: str
    conversation_id: int
    latency_ms: float
    escalated: bool = False
    card: Optional[Dict[str, Any]] = None
    suggestions: List[str] = []
    grounding: Optional[Dict[str, Any]] = None
    sensitive: Optional[str] = None


class FeedbackRequest(BaseModel):
    conversation_id: int
    rating: int = Field(..., description="1 for thumbs up, -1 for thumbs down")
    reason: str = Field("", max_length=200)


class FeedbackResponse(BaseModel):
    status: str
    message: str


class JobItem(BaseModel):
    id: str
    title: str
    department: str
    location: str
    type: str
    deadline: str
    requirements: List[str]
    description: str


class SUSRequest(BaseModel):
    answers: List[int] = Field(..., min_length=10, max_length=10, description="Ten answers, each 1-5")
    participant_code: str = Field(..., pattern=r"^P\d{1,2}$")
    tasks: List[str] = Field(..., min_length=6, max_length=6, description="done | difficult | failed per task")
    consent: bool
    comment: str = Field("", max_length=1000)


class SUSStatsResponse(BaseModel):
    count: int
    mean: float
    std: float
    min: float
    max: float
    item_means: List[float]
    tasks: List[Dict[str, Any]] = []


class StatsResponse(BaseModel):
    total_conversations: int
    intent_counts: Dict[str, int]
    average_latency_ms: float
    positive_feedback_pct: float
    out_of_scope_pct: float


class LeaveRequestIn(BaseModel):
    leave_type: str
    start_date: date
    end_date: date
    reason: str = Field("", max_length=300)


class CaseIn(BaseModel):
    subject: str = Field(..., min_length=3, max_length=150)
    message: str = Field(..., min_length=3, max_length=3000)
    category: str = Field("General", max_length=50)
    session_id: Optional[str] = Field(None, max_length=100)
    source: str = Field("chat", max_length=20)


class CaseReplyIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=3000)
    status: Optional[str] = None


class LeaveDecisionIn(BaseModel):
    approve: bool
    note: str = Field("", max_length=300)


class ApplicationIn(BaseModel):
    job_id: str = Field(..., max_length=20)
    name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class TaskIn(BaseModel):
    done: bool


class KBEntryIn(BaseModel):
    question: str = Field(..., min_length=5, max_length=300)
    answer: str = Field(..., min_length=10, max_length=3000)
    topic: str = Field("general", max_length=50)
    conversation_id: Optional[int] = None
