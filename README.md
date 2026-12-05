# HRAssist: Grounded HR Chatbot

HRAssist answers employee and applicant questions about leave, workplace policies, recruitment,
onboarding and benefits for **Nexora Technologies**, a fictional company. Answers come only from
the company's policy documents and cite their sources. Personal requests (leave balance, leave
request, payslip, application status) are answered from the person's own records. Anything the
policies don't cover goes to a person in HR as a tracked case.

<p align="center">
  <b><a href="#-overview">Overview</a></b> ·
  <b><a href="#-demo">Demo</a></b> ·
  <b><a href="#-quick-start">Quick start</a></b> ·
  <b><a href="#-features">Features</a></b> ·
  <b><a href="#-screenshots">Screenshots</a></b> ·
  <b><a href="#-architecture">Architecture</a></b> ·
  <b><a href="#-results">Results</a></b> ·
  <b><a href="#-testing">Testing</a></b> ·
  <b><a href="#-configuration">Configuration</a></b> ·
  <b><a href="#-api">API</a></b> ·
  <b><a href="#-project-structure">Structure</a></b> ·
  <b><a href="#-about">About</a></b>
</p>

---

## 📌 Overview

| | |
|---|---|
| **Language model** | Anthropic Claude, called through the local Claude Code CLI in headless mode (`claude -p`) with your signed-in subscription. The app stores no API key. |
| **Retrieval** | Dense retrieval with a local embedding model (BAAI/bge-small-en-v1.5, CPU, via fastembed), plus BM25's best passage when dense retrieval misses it. |
| **Backend** | FastAPI + SQLite |
| **Frontend** | Single-page app in plain HTML, CSS and JavaScript |
| **Offline mode** | With no model available, it returns the best matching policy passage. |

Demo profiles (no passwords; switch at the bottom of the sidebar):

| Profile | Role | Try |
|---|---|---|
| Muhammad Zahid | Employee | "How many leaves do I have left?", "Why is my salary different this month?" |
| Muhammad Fahad | New hire | "Show my onboarding checklist", "What laptop will I get?" |
| Muhammad Kaif | Applicant | "What is the status of my application?", "What are the interview stages?" |
| Abdul Basit | HR | HR console: questions, knowledge gaps, cases, leave approvals |

## 🎬 Demo

[`demo/hrassist_demo.mp4`](demo/hrassist_demo.mp4): a 3-minute walkthrough of every role. Every
answer in it was generated live.

## 🚀 Quick start

Requirements: Python 3.12 (tested), and [Claude Code](https://code.claude.com) installed and signed in
(`claude` on your PATH).

```bash
git clone https://github.com/zahidrahimoon/HRAssist.git && cd HRAssist
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                   # Windows: copy .env.example .env
uvicorn app.main:app --reload
```

Open <http://localhost:8000>. The first start downloads the embedding model (about 65 MB).

<details>
<summary><b>Reset the demo data</b></summary>

```bash
python scripts/reset_demo.py           # restore the demo people's records (server may stay up)
rm hrassist.db                         # or: delete everything, including chat history
```
</details>

<details>
<summary><b>Let others on the same Wi-Fi use it</b></summary>

```bash
uvicorn app.main:app --host 0.0.0.0
```

Share `http://<your-ip>:8000` (find the IP with `hostname -I`). On Fedora, open the port first:
`sudo firewall-cmd --add-port=8000/tcp`.
</details>

## ✨ Features

<details open>
<summary><b>For employees, new hires and applicants</b></summary>

- **Grounded policy answers** with numbered citations. Each citation opens the exact policy passage.
- **Figure check:** every number, time, amount and email in an answer must appear in the cited
  passage, or the user sees a warning.
- **Remembers the conversation**, so follow-ups like "Can I extend it?" work.
- **Leave from a sentence:** "annual leave from 3 Jan to 5 Jan" fills in the form, which is then
  checked against the leave rules (notice, balance, overlaps, casual-leave limits).
- **Leave balance, payslip explanation** (what changed since last month), and an
  **employment letter**.
- **Onboarding checklist** with progress, for new hires.
- **Job applications:** apply from a job card, then track the stage (APP-xxxx).
- **Talk to HR:** an uncovered question becomes a tracked case (HR-xxxx) with the chat attached.
- **Confidential hand-off** for harassment, discrimination, wellbeing, resignation and
  whistleblowing. Crisis language gets a safety message only.
- **Roman Urdu:** answers come back in the user's language.
- **Privacy:** CNIC, phone and card numbers are redacted before chat logs are stored.
</details>

<details open>
<summary><b>For the HR team</b></summary>

- **HR console:** questions over time, self-service rate, top topics, and flagged answers.
- **Knowledge gaps:** questions the bot couldn't answer or that were rated 👎. HR answers one, and
  the bot can use the answer immediately ("Answers from HR").
- **Case inbox** with replies and status, **leave approvals**, and **notifications**.
- **Usability survey** at `/survey` (System Usability Scale), with results in the console.
</details>

## 🖼 Screenshots

| Home (employee) | Policy answer with source |
|---|---|
| ![Home](docs/screenshots/fig2_home.png) | ![Leave policy](docs/screenshots/fig3_leave_policy.png) |
| **Leave request from a sentence** | **Payslip explanation** |
| ![Leave request](docs/screenshots/fig10_leave_request.png) | ![Payslip](docs/screenshots/fig9_payslip.png) |
| **Out of scope → HR case** | **HR console** |
| ![Out of scope](docs/screenshots/fig6_out_of_scope.png) | ![HR console](docs/screenshots/fig8_hr_console.png) |

<details>
<summary><b>More screenshots</b></summary>

| Recruitment (applicant) | Onboarding (new hire) | Open positions |
|---|---|---|
| ![Recruitment](docs/screenshots/fig4_recruitment.png) | ![Onboarding](docs/screenshots/fig5_onboarding.png) | ![Jobs](docs/screenshots/fig7_jobs.png) |
</details>

## 🏗 Architecture

![Request flow](docs/screenshots/system_flow.png)

1. **Sensitive topics** get a confidential-contact message.
2. **Personal requests** go to a rule-based action router (`app/actions.py`) that answers from the
   person's records. It works offline, is testable, and keeps personal figures away from the model.
3. **Everything else** goes to retrieval: the top 4 policy passages, a similarity-based scope check,
   then Claude writes an answer from those passages only, followed by the figure check.
4. If the policies don't cover the question, the user is offered a tracked HR case.

**Token-lean model calls.** A default headless Claude Code call carries a coding assistant's
context. HRAssist replaces the system prompt and switches off tools, MCP servers, skills, settings
and CLAUDE.md files. This cut the fixed input per call from 32,747 to 872 tokens
(`scripts/measure_overhead.py`).

## 📊 Results

Measured on the fictional Nexora policies with the question sets in `evaluation/`.

| Measure | Result |
|---|---|
| Answer passage reaches the model, reworded questions: dense retrieval vs. rank fusion | 96.7% vs. 60.0% |
| Same, 48 held-out questions written independently and frozen before the run | 88.9% vs. 75.0% |
| End-to-end answer accuracy, held-out set (frozen run) | 75.0% [61.2, 85.1] |
| Answerable held-out questions the model declined that lacked the answer in its context | 4 of 4 |
| Scripted check of the six main user tasks, two wordings each | 12/12 passed |
| Automated tests | 63/63 passed |

The task check shows that the tasks can be completed, not how easy they are for people. A user
study with the System Usability Scale is prepared at `/survey` but has not been run yet.

![Retrieval comparison](docs/screenshots/retrieval_comparison.png)

## 🧪 Testing

```bash
pytest -q                                   # 63 tests; no model calls, temporary database
python scripts/task_check.py                # six user tasks end to end with Claude
python evaluate.py --compare                # retrieval comparison → results/retrieval_comparison.md
python evaluate.py                          # full pipeline with Claude answers
python evaluate.py --offline                # full pipeline with the offline fallback
python evaluate.py --dataset evaluation/heldout_questions.csv
python evaluate.py --retriever dense        # baseline | tfidf | bm25 | dense | dense_lex | hybrid
python evaluate.py --router                 # action-router accuracy
```

Each evaluation run writes a report and a CSV with every question, retrieved source, score and
answer to `results/`.

## ⚙ Configuration

Settings are read from `.env` (copy `.env.example`).

| Variable | Value in `.env.example` | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `claude` | `claude` (Claude Code CLI) or `none` (offline fallback) |
| `CLAUDE_MODEL` / `HRASSIST_CLAUDE_EFFORT` | `sonnet` / `medium` | Claude model alias and effort level |
| `CLAUDE_TIMEOUT_S` | `90` | Seconds before a model call falls back to the best passage |
| `EMBEDDING_PROVIDER` | `local` | `local` (fastembed, CPU) or `none` |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` | Embedding model for semantic search |
| `RETRIEVER_MODE` | `dense_lex` | `baseline`, `tfidf`, `bm25`, `dense`, `dense_lex` or `hybrid` |
| `TOP_K` | `4` | Passages sent to the model |
| `MIN_SEMANTIC_SCORE` | `0.45` | Similarity below which a question counts as out of scope |
| `MIN_SCORE` | `0.08` | Lexical scope threshold, used when embeddings are unavailable |

## 🔌 API

<details>
<summary><b>Endpoints</b> (the profile is sent in the <code>X-Persona</code> header)</summary>

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/chat` | POST | `{session_id, message}` → answer, sources, card, escalation |
| `/api/feedback` | POST | `{conversation_id, rating: 1 or -1}` |
| `/api/personas`, `/api/me` | GET | Demo profiles; current profile and its suggestions |
| `/api/me/leave` | GET, POST | Balances and requests; file a request (422 with the policy errors if invalid) |
| `/api/me/leave/check` | POST | Check dates against the leave policy without filing |
| `/api/me/payslips` | GET | Payslips and the explanation of the latest one |
| `/api/cases`, `/api/me/cases` | POST, GET | Open a case (attaches the chat); list your cases |
| `/api/jobs`, `/api/applications` | GET, POST | Open positions; apply |
| `/api/me/applications`, `/api/applications/{ref}` | GET | Application status |
| `/api/me/onboarding` | GET, POST | Checklist and tick-off |
| `/api/me/notifications` | GET, POST `/read` | Notifications and unread count |
| `/letter` | GET | Printable employment letter |
| `/api/hr/overview`, `/api/hr/cases`, `/api/hr/leave`, `/api/hr/kb` | GET, POST | HR console (HR profile only) |
| `/api/sus`, `/api/sus/stats` | POST, GET | Usability survey responses and statistics |
| `/api/health` | GET | Service status |
</details>

## 📁 Project structure

| Path | What it is |
|---|---|
| `app/pipeline.py` | Question-answering pipeline (used by the API and `evaluate.py`) |
| `app/actions.py` | Action router for personal requests and suggestions |
| `app/hr.py` | Demo people, leave rules, cases, applications, onboarding, payslips, notifications |
| `app/retriever.py` | Chunking, TF-IDF, BM25, dense search, rank fusion, scope check |
| `app/embeddings.py` | Local embeddings (fastembed) |
| `app/llm.py` | Prompt, token-lean Claude call, offline fallback |
| `app/trust.py` | Figure check, sensitive-topic detection, PII redaction |
| `app/intents.py` | Intent classifier for routing and analytics |
| `app/database.py` | SQLite: conversations, feedback, survey, statistics |
| `app/main.py` | REST API and page routes |
| `static/` | Web app, employment-letter template, survey page |
| `knowledge_base/` | Six policy documents and `jobs.json` (sample text, not real company policy) |
| `evaluation/` | Question sets: standard (55), reworded (35), held-out (48), router |
| `results/` | Created when you run an evaluation (not stored in the repo) |
| `scripts/` | Demo reset, task check, token measurement, demo recording |
| `tests/` | Automated tests |

## 📄 About

This repository holds the code for the paper *Does the Answer Reach the Model? Passage-Level
Evaluation of a Grounded HR Chatbot*.

**Author:** Muhammad Zahid · **Co-authors:** Muhammad Kaif, Muhammad Fahad, Maryam<br>
Department of Computer Science, Dawood University of Engineering & Technology.
The policies, company and people are fictional, written for academic demonstration.
