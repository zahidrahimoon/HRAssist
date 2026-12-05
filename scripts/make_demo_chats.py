"""
Generates the showcase chat history (app/demo_chats.json) by running the real pipeline once, so every
answer in the sidebar history is a genuine grounded answer with its sources. Run again only if the
policies change; the seed reads the file and never calls the model.

    .venv/bin/python scripts/make_demo_chats.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["INCLUDE_HR_ANSWERS"] = "0"
from app.hr import get_person  # noqa: E402
from app.pipeline import answer_question  # noqa: E402

# persona -> list of chats; each chat is a list of user turns (newest chat first)
CHATS = {
    "E001": [
        ["How many annual leave days do I get?", "Can I carry over the unused ones?"],
        ["What is the remote work policy?", "Do I need my manager's approval for that?"],
        ["When do I need a medical certificate for sick leave?"],
        ["How many leave days do I have left?"],
        ["What is the dress code on Fridays?"],
        ["My wife is expecting a baby. How much paternity leave do I get?", "Can I extend it?"],
        ["Why is my pay different this month?"],
        ["How do I report harassment at work?"],
        ["What are the core working hours?", "What happens if I come in late?"],
        ["How much is the gym stipend?", "Is there a learning budget too?"],
        ["How many public holidays are there?"],
        ["What is the bereavement leave policy?"],
    ],
    "E002": [
        ["What should I do before my first day?"],
        ["What time should I arrive on day one?", "Will I get a laptop?"],
        ["How long is the probation period?"],
        ["Show my onboarding checklist"],
    ],
    "A001": [
        ["What jobs are open right now?"],
        ["How many interview rounds are there?", "What happens in the technical interview?"],
        ["What is the status of my application?"],
        ["How many days do I have to accept an offer?"],
    ],
    "H001": [
        ["Who approves leave requests and how fast?"],
        ["How many days of maternity leave do employees get?"],
        ["What does the conflict of interest policy say?"],
    ],
}

out = {}
for persona, chats in CHATS.items():
    person = get_person(persona)
    out[persona] = []
    for turns in chats:
        history, saved = [], []
        for q in turns:
            r = answer_question(q, history, person=person)
            saved.append({"user": q, "bot": r.answer, "intent": r.intent,
                          "sources": [{k: s.get(k) for k in ("file", "heading", "title", "text")} for s in r.sources],
                          "grounded": (r.grounding or {}).get("verified") if r.used_llm else None,
                          "sensitive": r.sensitive})
            history.append((q, r.answer))
            print(f"{persona} | {r.intent:<24} | {q}")
        out[persona].append(saved)
(ROOT / "app" / "demo_chats.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print("wrote app/demo_chats.json")
