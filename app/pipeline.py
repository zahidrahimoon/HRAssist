"""
The HRAssist question-answering pipeline, shared by the API (app/main.py) and evaluate.py
so that the evaluation measures exactly what users get.
"""
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.actions import FOLLOW_UPS, detect_action, run_action
from app.config import TOP_K
from app.intents import classify_intent
from app.llm import HR_CONTACT, NOT_IN_POLICY, generate_answer, last_call_usage
from app.retriever import get_retriever
from app.trust import SENSITIVE_MESSAGES, detect_sensitive, verify_grounding

URDU_SCRIPT = re.compile(r"[\u0600-\u06FF]")
# Topic-aware query expansion: a message like "my manager keeps bullying me in meetings" should
# retrieve the anti-harassment policy, not whatever section mentions "meetings".
SENSITIVE_QUERY_TERMS = {
    "harassment": "anti-harassment harassment bullying report ethics committee confidential",
    "discrimination": "discrimination equal opportunity report ethics committee",
    "whistleblowing": "whistleblowing report investigated ethics committee",
    "wellbeing": "sick leave medical wellness",
    "resignation": "",
}

GREETING_MESSAGE = (
    "Hello! I am HRAssist, your AI HR Help Desk assistant at Nexora Technologies. "
    "I can help you with:\n"
    "• Leave entitlements and procedures (Annual, Sick, Parental, Casual)\n"
    "• Workplace policies (Working hours, Remote work, Dress code, Code of conduct)\n"
    "• Recruitment and interview stages\n"
    "• Job applications, status checks, and required documents\n"
    "• New employee onboarding and probation guidelines\n\n"
    "How can I assist you today?"
)

OUT_OF_SCOPE_MESSAGE = (
    "I couldn't find this in the HR policies. Please contact hr@nexora.example or call ext. 200."
)


@dataclass
class PipelineResult:
    answer: str
    intent: str
    sources: List[Dict[str, str]] = field(default_factory=list)  # one per cited passage [1..k]
    chunks: List[Dict[str, Any]] = field(default_factory=list)   # ranked retrieved chunks
    escalated: bool = False
    used_llm: bool = False
    best_lexical: float = 0.0
    best_semantic: Optional[float] = None
    action: Optional[str] = None
    card: Optional[Dict[str, Any]] = None
    suggestions: List[str] = field(default_factory=list)
    sensitive: Optional[str] = None
    grounding: Optional[Dict[str, Any]] = None   # {"checked", "unsupported", "verified"}
    usage: Optional[Dict[str, Any]] = None       # tokens, latency and model of the generation call


# Roman Urdu is common in Pakistani workplaces. The embedding model is English, so the retrieval query
# gets the English HR terms added; Claude still reads the original question and replies in its language.
ROMAN_URDU = {  # Urdu word pattern -> English terms; only distinctly Urdu words trigger expansion
    r"chh?utti\w*": "leave days off", r"tankh?wa+h?\w*": "salary pay", r"n[ao]ukri\w*": "job application",
    r"bee?mar\w*": "sick leave", r"daft[ae]r\w*": "office", r"ghar se kaam": "work from home remote",
    r"pehl[ae] din": "first day onboarding", r"shadi": "wedding marriage", r"bach(a|ay|e|ha)": "child baby parental",
    r"darkhwa?st": "application request", r"kitn[aie]": "how many", r"mil(ti|te|ta)": "entitled",
}


FOLLOW_UP = re.compile(r"\b(it|that|this|those|these|them|they|its|there)\b", re.IGNORECASE)


def contextualise(message: str, history: List[Tuple[str, str]]) -> str:
    """A follow-up such as "Can I extend it?" means nothing to the retriever on its own, so short or
    pronoun-led follow-ups are searched together with the previous question. Retrieval only: the model
    still receives the real conversation."""
    if not history:
        return message
    if len(message.split()) <= 6 or FOLLOW_UP.search(message):
        return f"{history[-1][0]} {message}"
    return message


def expand_roman_urdu(text: str) -> str:
    extra = [en for pat, en in ROMAN_URDU.items() if re.search(rf"\b(?:{pat})\b", text, re.IGNORECASE)]
    return f"{text} ({' '.join(extra)})" if extra else text


def answer_question(
    message: str,
    history: List[Tuple[str, str]],
    mode: Optional[str] = None,
    force_offline: bool = False,
    person: Optional[Dict[str, Any]] = None,
) -> PipelineResult:
    """
    Greeting -> personal action (from the person's own records) -> retrieval -> scope check /
    escalation -> grounded answer with numbered citations and follow-up suggestions.
    """
    intent = classify_intent(message)
    if intent == "greeting":
        return PipelineResult(answer=GREETING_MESSAGE, intent=intent)

    # Sensitive topics are offered a confidential human contact. A crisis message gets the safety
    # message and the hand-off only, never a policy excerpt.
    sensitive = detect_sensitive(message)
    if sensitive == "crisis":
        return PipelineResult(answer=SENSITIVE_MESSAGES["crisis"], intent="sensitive", sensitive=sensitive,
                              card={"type": "sensitive", "topic": sensitive})

    action = None if sensitive else detect_action(message)
    if action:
        res = run_action(action, message, person)
        return PipelineResult(answer=res.answer, intent=f"action:{res.action}", action=res.action,
                              card=res.card, suggestions=res.suggestions)

    query = f"{message} {SENSITIVE_QUERY_TERMS.get(sensitive, '')}".strip() if sensitive else message
    query = expand_roman_urdu(contextualise(query, history))
    retrieval = get_retriever().retrieve(query, k=TOP_K, mode=mode)
    if not retrieval.in_scope and sensitive:
        return PipelineResult(answer=SENSITIVE_MESSAGES[sensitive], intent="sensitive", sensitive=sensitive,
                              card={"type": "sensitive", "topic": sensitive}, chunks=retrieval.chunks,
                              best_lexical=retrieval.best_lexical, best_semantic=retrieval.best_semantic)
    if not retrieval.in_scope:
        return PipelineResult(
            answer=OUT_OF_SCOPE_MESSAGE,
            intent="out_of_scope",
            chunks=retrieval.chunks,
            escalated=True,
            best_lexical=retrieval.best_lexical,
            best_semantic=retrieval.best_semantic,
            card={"type": "escalate"},
            suggestions=["Talk to HR"],
        )

    answer, used_llm = generate_answer(message, retrieval.chunks, history, force_offline)
    usage = last_call_usage() if used_llm else None

    # The model found the passages do not answer the question: hand off to HR like an out-of-scope
    # retrieval result (a second line of defence behind the similarity threshold).
    if used_llm and answer.strip().strip(".").upper() == NOT_IN_POLICY:
        if sensitive:
            return PipelineResult(answer=SENSITIVE_MESSAGES[sensitive], intent="sensitive", sensitive=sensitive,
                                  card={"type": "sensitive", "topic": sensitive}, chunks=retrieval.chunks,
                                  used_llm=True, usage=usage, best_lexical=retrieval.best_lexical,
                                  best_semantic=retrieval.best_semantic)
        return PipelineResult(answer=OUT_OF_SCOPE_MESSAGE, intent="out_of_scope", chunks=retrieval.chunks,
                              escalated=True, used_llm=True, usage=usage, card={"type": "escalate"},
                              suggestions=["Talk to HR"], best_lexical=retrieval.best_lexical,
                              best_semantic=retrieval.best_semantic)

    # Passage n in the prompt is citation [n] in the answer, so keep the order and length.
    sources = [{"file": c["source"], "heading": c["heading"], "title": c.get("doc_title", c["source"]),
                "text": c["text"]} for c in retrieval.chunks]
    # Retrieval found policy text, so the keyword classifier's "out_of_scope" label is wrong here.
    intent = "general" if intent == "out_of_scope" else intent

    # Generated answers must not contain figures that are not in the passages. The offline
    # fallback is the passage itself, so it is verified by construction.
    grounding = verify_grounding(answer, sources, HR_CONTACT) if used_llm else {"checked": 0, "unsupported": [], "verified": True}
    if not used_llm and URDU_SCRIPT.search(message):
        answer = ("Urdu answers need the AI model, which is offline right now. Here is the policy text in "
                  "English:\n\n" + answer)

    card = None
    if sensitive:
        answer = SENSITIVE_MESSAGES[sensitive] + "\n\n" + answer
        card = {"type": "sensitive", "topic": sensitive}

    return PipelineResult(
        answer=answer,
        intent=intent,
        card=card,
        sensitive=sensitive,
        grounding=grounding,
        usage=usage,
        suggestions=[] if sensitive else [s for s in FOLLOW_UPS.get(intent, []) if s.lower() != message.lower()][:3],
        sources=sources,
        chunks=retrieval.chunks,
        used_llm=used_llm,
        best_lexical=retrieval.best_lexical,
        best_semantic=retrieval.best_semantic,
    )
