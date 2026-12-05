"""
Action router: recognises personal or task requests ("how many leave days do I have left?",
"I want to talk to HR", "status of my application") and answers them from the employee's own
records instead of the policy documents.

It is deliberately rule-based: a wrong leave balance is worse than a refusal, and rules work
offline and are testable. Anything it does not recognise goes to the RAG pipeline.
"""
import json
import re

from app.config import KNOWLEDGE_BASE_DIR
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app import hr

LEAVE_WORDS = r"(leave|leaves|day off|days off|time off|vacation|holiday|holidays|pto)"

PATTERNS = {
    "talk_to_hr": [
        # A request to talk, not a question about a conversation ("how long is the chat with HR?").
        r"^(please )?(talk|speak|chat|connect)\b.{0,30}\b(hr|human|person|someone|agent|representative)\b",
        r"\b(want|wanna|like|need|can i|could i|let me|how (do|can) i)\b.{0,15}\b(talk|speak|chat|connect)\b"
        r".{0,30}\b(hr|human|person|someone|agent|representative)\b",
        r"\b(raise|open|create|file|log)\b.{0,20}\b(case|ticket|complaint|request with hr)\b",
        r"\bcontact (hr|a human|someone)\b",
        r"\b(real|actual) (person|human)\b",
    ],
    "case_status": [
        r"\bhr-\d{1,6}\b",
        r"\b(my|the)\b.{0,20}\b(case|cases|ticket|tickets)\b",
    ],
    "leave_balance": [
        rf"\b(how many|how much)\b.{{0,40}}\b({LEAVE_WORDS}|days)\b.{{0,30}}\b(left|remaining|have i|do i have(?! to)|available)\b",
        rf"\b{LEAVE_WORDS}\b.{{0,10}}\bbalances?\b",
        rf"\bmy\b.{{0,20}}\b{LEAVE_WORDS}\b.{{0,20}}\b(balance|requests?|status|left|remaining)\b",
        rf"\b(remaining|left over|available)\b.{{0,20}}\b{LEAVE_WORDS}\b",
        rf"\bmy\b.{{0,15}}\b{LEAVE_WORDS}\b.{{0,15}}\b(total|count|summary)\b",
        rf"\b(total|count of)\b.{{0,15}}\bmy\b.{{0,10}}\b{LEAVE_WORDS}\b",
        r"\bmy leave\b",
    ],
    "apply_leave": [
        rf"\b(apply|request|book|take|file|submit|need)\b.{{0,25}}\b{LEAVE_WORDS}\b",
        rf"\b{LEAVE_WORDS}\b.{{0,10}}\b(request|application) form\b",
    ],
    "application_status": [
        r"\bapp-\d{3,6}\b",
        r"\bmy\b.{0,25}\bapplications?\b",
        r"\bhear back\b.{0,30}\bapplication\b",
    ],
    "letter": [
        r"\b(employment|experience|verification|service|salary|employee)\s+(letter|certificate)\b",
        r"\bletter\b.{0,20}\b(employment|bank|visa|embassy)\b",
    ],
    "payslip": [
        r"\b(pay ?slips?|pay statements?|salary slips?|salary statements?)\b",
        r"\b(why|explain|understand)\b.{0,30}\b(salary|pay|take[- ]home|deductions?|tax)\b",
        r"\bmy (salary|pay|net pay|take[- ]home)\b.{0,30}\b(less|lower|higher|more|different|chang\w*|drop\w*|increas\w*|decreas\w*)\b",
    ],
    "open_positions": [
        r"\b(open|available|current|any|latest)\b.{0,20}\b(jobs?|positions?|vacanc\w*|openings?)\b",
        r"\b(jobs?|positions?|vacanc\w*|openings?)\b.{0,15}\b(are )?(open|available)\b",
        r"\b(are you|is nexora|who (is|are) you)\b.{0,10}\bhiring\b",
        r"\b(list|show)\b.{0,15}\b(jobs?|positions?|vacanc\w*|openings?)\b",
    ],
    "onboarding_checklist": [
        r"\bmy\b.{0,15}\b(onboarding|checklist|to-?do|tasks)\b",
        r"\bonboarding (checklist|tasks|progress)\b",
    ],
}

# Order matters: more specific actions first.
ORDER = ["talk_to_hr", "case_status", "application_status", "open_positions", "letter", "payslip", "onboarding_checklist",
         "leave_balance", "apply_leave"]


@dataclass
class ActionResult:
    action: str
    answer: str
    card: Optional[Dict[str, Any]] = None
    suggestions: List[str] = field(default_factory=list)


FIRST_PERSON = r"\b(i|i'd|i'm|i'll|me|my|mine)\b"
# Leave actions are about the speaker's own leave; "Can an employee take casual leave?" is policy.
NEEDS_FIRST_PERSON = {"leave_balance", "apply_leave", "payslip"}
# Questions about the rules themselves ("How many days in advance must I submit a leave request?")
# go to the policy documents even when phrased in the first person.
# "How long until I hear back?" asks about the policy timeline, not this application's status.
# "Who approves my leave request?" asks how the process works, not for this person's records.
PROCESS_QUESTION = r"\b(who|approv\w*|carry|forward|roll over|encash\w*)\b"
TIMELINE_QUESTION = r"\b(how long|how many days|usually|typically)\b"
RULE_QUESTION = r"\b(in advance|notice|policy|rules?|allowed|entitled|required|must|procedure|process)\b"


def detect_action(message: str) -> Optional[str]:
    text = message.lower()
    first_person = re.search(FIRST_PERSON, text) is not None
    for action in ORDER:
        if action in NEEDS_FIRST_PERSON and not first_person:
            continue
        if action == "apply_leave" and re.search(RULE_QUESTION, text):
            continue
        if action == "application_status" and re.search(TIMELINE_QUESTION, text):
            continue
        if action in ("leave_balance", "apply_leave") and re.search(PROCESS_QUESTION, text):
            continue
        if action == "open_positions" and re.search(r"\b(apply|applying|simultaneous\w*|at once|how many)\b", text):
            continue   # "How many positions can I apply for?" is a question about the application policy
        if any(re.search(p, text) for p in PATTERNS[action]):
            return action
    return None


# ---------------------------------------------------------------- leave request from a sentence
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
WEEKDAYS = {d: i for i, d in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}
_DAY_MONTH = r"(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_MONTH_DAY = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?"
_ISO = r"(\d{4})-(\d{2})-(\d{2})"
_RELATIVE = r"today|tomorrow|day after tomorrow|(?:next|this|on)\s+(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_DATE = rf"(?:{_ISO}|{_DAY_MONTH}|{_MONTH_DAY}|{_RELATIVE})"


def _future(month: int, day: int, today: date) -> date:
    """A day/month without a year means the next such date."""
    d = date(today.year, month, day)
    return d if d >= today - timedelta(days=7) else date(today.year + 1, month, day)


def _parse_date(text: str, today: date):
    t = text.strip()
    m = re.fullmatch(_ISO, t)
    if m:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = re.fullmatch(_DAY_MONTH, t)
    if m:
        return _future(MONTHS[m.group(2)[:3]], int(m.group(1)), today)
    m = re.fullmatch(_MONTH_DAY, t)
    if m:
        return _future(MONTHS[m.group(1)[:3]], int(m.group(2)), today)
    if t == "today":
        return today
    if t == "tomorrow":
        return today + timedelta(days=1)
    if t == "day after tomorrow":
        return today + timedelta(days=2)
    m = re.fullmatch(r"(next|this|on)\s+(\w+)", t)
    if m and m.group(2) in WEEKDAYS:
        # The next occurrence after today ("next Monday" said on a Sunday is tomorrow).
        ahead = (WEEKDAYS[m.group(2)] - today.weekday()) % 7 or 7
        return today + timedelta(days=ahead)
    return None


def parse_leave_request(message: str, today: date = None) -> dict:
    """
    Prefill for the leave form from a sentence, e.g. "sick leave tomorrow",
    "annual leave from 3 Dec to 5 Dec", "casual leave on 2026-12-03 for 2 days".
    Returns any of leave_type, start_date, end_date (ISO strings). Never guesses beyond the text.
    """
    from app.hr import LEAVE_TYPES
    today = today or date.today()
    text = message.lower()
    out = {}
    for t in LEAVE_TYPES:
        if re.search(rf"\b{t}\b", text):
            out["leave_type"] = t
            break
    else:
        if re.search(r"\b(ill|sick|unwell|fever|doctor)\b", text):
            out["leave_type"] = "sick"
        elif re.search(r"\b(vacation|holiday|trip)\b", text):
            out["leave_type"] = "annual"
    dates = [d for d in (_parse_date(m.group(0), today) for m in re.finditer(_DATE, text)) if d]
    if dates:
        start = dates[0]
        end = dates[1] if len(dates) > 1 and dates[1] >= start else start
        n = re.search(r"\bfor\s+(\d{1,2})\s+(?:working\s+)?days?\b", text)
        if n and len(dates) == 1:
            remaining, end = int(n.group(1)), start
            while start.weekday() >= 5:
                start += timedelta(days=1)
            end = start
            remaining -= 1
            while remaining > 0:
                end += timedelta(days=1)
                if end.weekday() < 5:
                    remaining -= 1
        out["start_date"], out["end_date"] = start.isoformat(), end.isoformat()
    return out


def _needs(role_ok: bool, person: Optional[Dict[str, Any]], what: str) -> Optional[ActionResult]:
    if person is None:
        return ActionResult("needs_persona", f"To {what}, choose who you are from the profile menu first.")
    if not role_ok:
        return ActionResult(
            "not_available",
            f"Your profile ({person['name']}, {person['role'].replace('_', ' ')}) cannot {what}. "
            "Switch to an employee profile to try it.")
    return None


def run_action(action: str, message: str, person: Optional[Dict[str, Any]]) -> ActionResult:
    """Answers a recognised personal request from the person's records."""
    if action == "talk_to_hr":
        if person is None:
            return ActionResult(action, "You can reach HR at hr@nexora.example or ext. 200. "
                                        "Choose your profile to open a tracked case instead.")
        return ActionResult(
            action,
            "I'll pass this to the HR team. Add a short description and I'll attach our conversation "
            "so you don't have to repeat yourself. HR usually replies within 1 working day.",
            card={"type": "case_form", "subject": "", "message": ""},
            suggestions=["Show my cases"])

    if action == "case_status":
        if person is None:
            return ActionResult("needs_persona", "Choose your profile to see your HR cases.")
        cases = hr.list_cases(person["id"])
        match = re.search(r"hr-(\d+)", message.lower())
        if match:
            cases = [c for c in cases if c["id"] == int(match.group(1))]
            if not cases:
                return ActionResult(action, f"I couldn't find case HR-{int(match.group(1)):04d} on your profile.")
        if not cases:
            return ActionResult(action, "You have no HR cases. Ask me to connect you to HR if you need help.",
                                suggestions=["Talk to HR"])
        open_n = sum(1 for c in cases if c["status"] != "resolved")
        return ActionResult(action, f"You have {len(cases)} case{'s' if len(cases) != 1 else ''}"
                                    f" ({open_n} open).",
                            card={"type": "cases", "cases": cases[:5]})

    if action == "open_positions":
        jobs = json.loads((KNOWLEDGE_BASE_DIR / "jobs.json").read_text(encoding="utf-8"))
        return ActionResult(action, f"Nexora has **{len(jobs)} open positions** right now. You can apply from any card below.",
                            card={"type": "jobs", "jobs": jobs},
                            suggestions=["What documents do I need to apply?", "How many interview rounds are there?",
                                         "How long until I hear back after applying?"])

    if action == "leave_balance":
        blocked = _needs(person is not None and person["role"] in ("employee", "hr"), person,
                         "check a leave balance")
        if blocked:
            return blocked
        summary = hr.leave_summary(person)
        parts = [f"**{b['available']}** {b['label'].lower()}" for b in summary["balances"]]
        pending = [r for r in summary["requests"] if r["status"] == "pending"]
        text = f"You have {', '.join(parts[:-1])} and {parts[-1]} leave days available for {summary['year']}."
        if pending:
            text += f" {len(pending)} request{'s are' if len(pending) > 1 else ' is'} waiting for approval."
        return ActionResult(action, text, card={"type": "leave_balance", **summary},
                            suggestions=["Apply for leave", "When do I need a medical certificate?",
                                         "Can I carry over unused leave?"])

    if action == "apply_leave":
        blocked = _needs(person is not None and person["role"] in ("employee", "hr"), person,
                         "apply for leave")
        if blocked:
            return blocked
        summary = hr.leave_summary(person)
        prefill = parse_leave_request(message)
        if prefill.get("start_date"):
            ltype = hr.LEAVE_TYPES[prefill.get("leave_type", "annual")]["label"].lower()
            check = hr.validate_leave(person, prefill.get("leave_type", "annual"),
                                      date.fromisoformat(prefill["start_date"]), date.fromisoformat(prefill["end_date"]))
            text = (f"I've filled in {ltype} leave for {hr.fmt_range(prefill['start_date'], prefill['end_date'])}"
                    f" ({check['days']} working day{'s' if check['days'] != 1 else ''}). "
                    + ("It meets the policy. Check the details and send it."
                       if not check["errors"] else "It doesn't meet the policy yet; see the notes in the form."))
        else:
            text = ("Fill in the dates and I'll check them against the leave policy before sending the request "
                    "to your manager. Annual leave needs 7 days' notice (14 days if longer than 5 working days).")
        return ActionResult(
            action, text,
            card={"type": "leave_form", "prefill": prefill, "balances": summary["balances"]},
            suggestions=["How many leave days do I have left?"])

    if action == "application_status":
        if person is None or person["role"] != "applicant":
            ref = re.search(r"app-\d+", message.lower())
            return ActionResult(
                action,
                "Enter your application reference and email to see where it stands.",
                card={"type": "application_lookup", "ref": ref.group(0).upper() if ref else ""})
        apps = hr.applications_for(person)
        if not apps:
            return ActionResult(action, "You have no applications yet. Open **Jobs** to apply.",
                                suggestions=["What documents do I need to apply?"])
        a = apps[0]
        return ActionResult(
            action,
            f"Your application **{a['ref']}** is at the **{a['stage_name']}** stage.",
            card={"type": "applications", "applications": apps},
            suggestions=["What happens in the technical interview?", "How long do I have to accept an offer?"])

    if action == "letter":
        blocked = _needs(person is not None and person["role"] in ("employee", "hr"), person,
                         "get an employment letter")
        if blocked:
            return blocked
        return ActionResult(
            action,
            "Your employment verification letter is ready. It states your role, department and joining "
            "date, and opens as a printable page you can save as PDF.",
            card={"type": "letter", "url": "/letter"})

    if action == "payslip":
        blocked = _needs(person is not None and person["role"] in ("employee", "hr"), person,
                         "see a payslip")
        if blocked:
            return blocked
        slip = hr.explain_payslip(person)
        if not slip:
            return ActionResult(action, "There are no payslips on your profile yet.")
        text = f"Your **{slip['month']}** net pay was **${slip['net']:,}** (paid on {hr.fmt_range(slip['pay_date'], slip['pay_date'])})."
        if slip.get("previous_month"):
            diff = slip["net_change"]
            if diff:
                text += (f" That's ${abs(diff):,} {'more' if diff > 0 else 'less'} than {slip['previous_month']}, "
                         "mainly because of the changes listed below.")
            else:
                text += f" That's the same as {slip['previous_month']}."
        text += " Salaries are paid on the 28th, or the working day before if the 28th is a weekend."
        return ActionResult(action, text, card={"type": "payslip", **slip},
                            suggestions=["When is salary paid?", "How is the annual bonus decided?", "Talk to HR"])

    if action == "onboarding_checklist":
        blocked = _needs(person is not None and person["role"] == "new_hire", person,
                         "see an onboarding checklist")
        if blocked:
            return blocked
        tasks = hr.onboarding_tasks(person)
        done = sum(t["done"] for t in tasks)
        return ActionResult(action, f"You've completed {done} of {len(tasks)} onboarding tasks.",
                            card={"type": "onboarding", "tasks": tasks},
                            suggestions=["What should I bring on my first day?", "How long is probation?"])

    raise ValueError(f"Unknown action {action}")


# Follow-up suggestions after a policy answer, by intent (NN/g: follow-ups relate to the answer).
FOLLOW_UPS = {
    "leave": ["How many leave days do I have left?", "Apply for leave", "Can I carry over unused leave?"],
    "policy": ["How many days can I work remotely?", "What is the dress code on Fridays?",
               "How do I report harassment?"],
    "recruitment": ["How long does the HR screening take?", "Do you run background checks?",
                    "How long do I have to accept an offer?"],
    "application": ["What is the status of my application?", "Is a cover letter required?",
                    "Can I apply for more than one role?"],
    "onboarding": ["What should I bring on my first day?", "How long is probation?",
                   "What training is required in the first week?"],
    "general": ["When is salary paid?", "How much is the learning budget?", "Talk to HR"],
}

# Empty-screen suggestions per persona (HAX G1: make clear what the system can do).
STARTERS = {
    None: [("Leave", "How many days of annual leave do employees get?"),
           ("Remote work", "How many days per week can I work from home?"),
           ("Hiring", "What are the stages of the interview process?"),
           ("Onboarding", "What should I bring on my first day?")],
    "employee": [("My leave", "How many leave days do I have left?"),
                 ("Request", "I need annual leave from next Monday for 2 days"),
                 ("My pay", "Why is my pay different this month?"),
                 ("Policy", "How many days per week can I work from home?")],
    "new_hire": [("Checklist", "Show my onboarding checklist"),
                 ("Day one", "What should I bring on my first day?"),
                 ("Probation", "How long is the probation period?"),
                 ("IT setup", "What equipment does IT provide on day one?")],
    "applicant": [("Status", "What is the status of my application?"),
                  ("Interviews", "What are the stages of the interview process?"),
                  ("Documents", "What documents do I need to apply?"),
                  ("Offer", "How long do I have to accept an offer?")],
    "hr": [("Policy", "How quickly are whistleblower allegations investigated?"),
           ("Benefits", "What is the annual hospitalization coverage limit?"),
           ("My leave", "How many leave days do I have left?"),
           ("Hiring", "Who approves new headcount requisitions?")],
}


def starters_for(person: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    role = person["role"] if person else None
    return [{"title": t, "prompt": p} for t, p in STARTERS.get(role, STARTERS[None])]
