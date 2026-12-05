"""
Trust layer for HRAssist:
  - verify_grounding: every concrete figure in an answer (numbers, times, money, percentages,
    emails) must appear in the passages it was generated from. HR policy errors are mostly wrong
    numbers ("15 days" instead of "10"), and this catches them without another model call.
  - detect_sensitive: topics that should be offered a confidential human contact.
  - redact_pii: removes CNIC, phone and card-like numbers before chat logs are stored.
"""
import re
from typing import Any, Dict, List, Optional

# Figures worth checking: emails, times (9:00, 5:30 PM), money ($50,000), percentages, plain numbers.
_EMAIL = r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}"
_FIGURE = re.compile(
    rf"({_EMAIL})|(\d{{1,2}}:\d{{2}})|(\$?\d[\d,]*(?:\.\d+)?%?)", re.IGNORECASE)
# Number words a model may use instead of digits.
_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
          "eight": "8", "nine": "9", "ten": "10", "twelve": "12", "fourteen": "14", "twenty": "20",
          "thirty": "30", "sixty": "60", "ninety": "90"}


def _normalise_number(token: str) -> str:
    """'$50,000' -> '50000', '25%' -> '25', '1.67' -> '1.67', '9:00' stays '9:00'."""
    if ":" in token or "@" in token:
        return token.lower()
    return token.replace("$", "").replace(",", "").rstrip("%").rstrip(".")


def _figures(text: str) -> List[str]:
    found = []
    for m in _FIGURE.finditer(text):
        tok = m.group(0)
        # Citation markers [1], list numbering "1." at line start and years are not policy figures.
        start = m.start()
        if start > 0 and text[start - 1] == "[" and text[m.end():m.end() + 1] == "]":
            continue
        if re.fullmatch(r"\d", tok) and text[m.end():m.end() + 1] == "." and (start == 0 or text[start - 1] == "\n"):
            continue
        if re.fullmatch(r"(19|20)\d\d", tok):
            continue
        found.append(_normalise_number(tok))
    return found


def _source_figures(sources: List[Dict[str, Any]]) -> set:
    text = "\n".join(s.get("text", "") for s in sources)
    figs = set(_figures(text))
    lowered = text.lower()
    for word, digit in _WORDS.items():
        if re.search(rf"\b{word}\b", lowered):
            figs.add(digit)
    # "9:00 AM" in a source also supports "9 AM"; "5:30 PM" supports "17:30".
    for f in list(figs):
        if re.fullmatch(r"\d{1,2}:00", f):
            figs.add(f.split(":")[0])
    for f in list(figs):
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", f)
        if m and int(m.group(1)) < 12:
            figs.add(f"{int(m.group(1)) + 12}:{m.group(2)}")
    return figs


def verify_grounding(answer: str, sources: List[Dict[str, Any]], allowed_text: str = "") -> Dict[str, Any]:
    """
    Returns {"checked": n, "unsupported": [...], "verified": bool}.
    An answer with no figures is trivially verified (checked = 0). `allowed_text` holds figures the
    system itself supplies (the HR contact in the system prompt), which are not policy claims.
    """
    supported = _source_figures(sources) | _source_figures([{"text": allowed_text}])
    claimed = []
    for f in _figures(answer):
        if f not in claimed:
            claimed.append(f)
    unsupported = [f for f in claimed if f not in supported]
    return {"checked": len(claimed), "unsupported": unsupported, "verified": not unsupported}


# ---------------------------------------------------------------------------------------------
# Sensitive topics (ServiceNow-style routing to a person)
# ---------------------------------------------------------------------------------------------
SENSITIVE = {
    "crisis": r"\b(suicid\w*|kill (myself|me)|end my life|self[- ]harm|hurt myself|don'?t want to live)\b",
    "harassment": r"\b(harass\w*|bull(y|ied|ying)|sexual(ly)?|inappropriate (touch|comment|behaviou?r)|"
                  r"assault\w*|threaten\w*|abus(e|ed|ive))\b",
    "discrimination": r"\b(discriminat\w*|racis\w*|sexis\w*|unfair(ly)? treated|because of my "
                      r"(gender|religion|race|age|disability|pregnancy))\b",
    "wellbeing": r"\b(depress\w*|anxiety|burn(ed|t)? ?out|mental health|stress(ed)? out|panic attack)\b",
    "resignation": r"\b(resign\w*|quit(ting)? my job|leave the company|notice period)\b",
    "whistleblowing": r"\b(whistle ?blow\w*|fraud|bribe\w*|corrupt\w*|report (my )?manager)\b",
}

SENSITIVE_MESSAGES = {
    "crisis": "If you are in immediate danger or thinking about harming yourself, please contact local "
              "emergency services now or reach someone you trust. You can also talk to HR in confidence; "
              "this is not something you should handle alone.",
    "harassment": "I'm sorry you're dealing with this. You can report it in confidence. Under Nexora's "
                  "policy, reports go to the ethics committee (ethics@nexora.example) and retaliation is "
                  "prohibited.",
    "discrimination": "You can raise this in confidence. HR treats discrimination complaints seriously and "
                      "keeps them confidential.",
    "wellbeing": "Thank you for sharing this. HR can talk with you confidentially about support and "
                 "options, including leave.",
    "resignation": "If you're thinking about resigning, a confidential conversation with HR can cover your "
                   "notice period, final settlement and alternatives.",
    "whistleblowing": "You can report concerns confidentially. Whistleblower reports are protected under "
                      "Nexora's policy.",
}


def detect_sensitive(text: str) -> Optional[str]:
    lowered = text.lower()
    for topic, pattern in SENSITIVE.items():  # crisis is checked first on purpose
        if re.search(pattern, lowered):
            return topic
    return None


# ---------------------------------------------------------------------------------------------
# PII redaction for stored logs
# ---------------------------------------------------------------------------------------------
_PII = [
    (re.compile(r"\b\d{5}-\d{7}-\d\b"), "[CNIC]"),                     # Pakistani CNIC
    (re.compile(r"\b(?:\d[ -]?){13,19}\b"), "[NUMBER]"),               # card / account numbers
    (re.compile(r"(?:\+92|0092|\b0)3\d{2}[ -]?\d{7}\b"), "[PHONE]"),   # Pakistani mobile
    (re.compile(r"\+\d{1,3}[ -]?\d{2,4}[ -]?\d{3,4}[ -]?\d{3,4}\b"), "[PHONE]"),
]


def redact_pii(text: str) -> str:
    for pattern, label in _PII:
        text = pattern.sub(label, text)
    return text
