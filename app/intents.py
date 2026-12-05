"""
Intent classification module for HRAssist.
Maps user queries into domain categories:
- greeting
- leave
- policy
- recruitment
- application
- onboarding
- out_of_scope
"""
import re


GREETING_KEYWORDS = [
    r"\bhi\b", r"\bhello\b", r"\bhey\b", r"\bgood morning\b",
    r"\bgood afternoon\b", r"\bgood evening\b", r"\bgreetings\b",
    r"\bassalam\b", r"\bsalam\b", r"\bwho are you\b", r"\bwhat can you do\b",
    r"\bhow are you\b"
]
# A message is a greeting only when at most this many words are left once the greeting is removed.
# "Hi, what ID do you need from me before my start date?" opens politely and then asks a question.
GREETING_MAX_OTHER_WORDS = 2

LEAVE_KEYWORDS = [
    r"\bleave\b", r"\bvacation\b", r"\bholiday\b", r"\bsick\b",
    r"\bannual leave\b", r"\bmaternity\b", r"\bpaternity\b",
    r"\bcasual leave\b", r"\btime off\b", r"\babsence\b", r"\bday off\b",
    r"\bcomp-off\b", r"\bcompensatory\b"
]

ONBOARDING_KEYWORDS = [
    r"\bonboard\b", r"\bfirst day\b", r"\bfirst week\b", r"\borientation\b",
    r"\bprobation\b", r"\bbuddy\b", r"\bwelcome kit\b", r"\bnew hire\b",
    r"\bjoining\b", r"\bdocument.*submit\b"
]

APPLICATION_KEYWORDS = [
    r"\bapply\b", r"\bapplication\b", r"\bcv\b", r"\bresume\b",
    r"\bportfolio\b", r"\bstatus.*application\b", r"\btrack.*application\b",
    r"\bcover letter\b", r"\bopen position\b", r"\bvacancy\b", r"\bvacancies\b",
    r"\bjob opening\b"
]

RECRUITMENT_KEYWORDS = [
    r"\brecruit\b", r"\bhiring\b", r"\binterview\b", r"\bscreening\b",
    r"\bselection process\b", r"\bcandidate\b", r"\btechnical round\b",
    r"\binterview stage\b"
]

POLICY_KEYWORDS = [
    r"\bpolicy\b", r"\bpolicies\b", r"\bworking hour\b", r"\btiming\b",
    r"\bdress code\b", r"\bremote\b", r"\bwork from home\b", r"\bwfh\b",
    r"\bhybrid\b", r"\bconduct\b", r"\bharassment\b", r"\bwhistleblow\b",
    r"\bethics\b", r"\bconfidential\b", r"\bpayroll\b", r"\bsalary\b",
    r"\binsurance\b", r"\bhealth\b", r"\bbonus\b", r"\bperk\b",
    r"\bbenefit\b", r"\bgym\b", r"\ballowance\b"
]


def classify_intent(message: str) -> str:
    """Classifies a user query string into one of the recognized intents."""
    cleaned = message.strip().lower()
    
    # Match domain categories
    scores = {
        "leave": 0,
        "onboarding": 0,
        "application": 0,
        "recruitment": 0,
        "policy": 0
    }

    for pattern in LEAVE_KEYWORDS:
        if re.search(pattern, cleaned):
            scores["leave"] += 2

    for pattern in ONBOARDING_KEYWORDS:
        if re.search(pattern, cleaned):
            scores["onboarding"] += 2

    for pattern in APPLICATION_KEYWORDS:
        if re.search(pattern, cleaned):
            scores["application"] += 2

    for pattern in RECRUITMENT_KEYWORDS:
        if re.search(pattern, cleaned):
            scores["recruitment"] += 2

    for pattern in POLICY_KEYWORDS:
        if re.search(pattern, cleaned):
            scores["policy"] += 2

    best_intent, best_score = max(scores.items(), key=lambda item: item[1])
    
    # An HR topic wins over a greeting word ("hey, what is the leave policy?" -> leave)
    if best_score > 0:
        return best_intent

    # Greeting only when no HR topic keyword matched and little else is said
    rest, greeted = cleaned, False
    for pattern in GREETING_KEYWORDS:
        rest, n = re.subn(pattern, " ", rest)
        greeted = greeted or n > 0
    if greeted and len(re.findall(r"[a-z0-9']+", rest)) <= GREETING_MAX_OTHER_WORDS:
        return "greeting"

    return "out_of_scope"
