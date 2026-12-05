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
  <b><a href="#-about">About</a></b> ·
  <b><a href="#-how-to-cite">Cite</a></b>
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

The main tests are **held-out set 2** and **held-out set 3**. Held-out set 2: 144 questions (120 answerable, 24 out of scope) written by
an agent that saw only the policy documents. Its analysis was written down before the questions
existed ([plan](evaluation/E2_PLAN.md)), and questions, plan and code were frozen before any run.
Held-out set 3 (120 answerable questions, retrieval only) tests one hypothesis about rank fusion;
its [plan](evaluation/E3_PLAN.md) was pushed to this repository before the questions were written.

| Question asked of the system | Result on held-out set 2 |
|---|---|
| Does a passage that holds the answer reach the model? Dense retrieval vs. three-way rank fusion at its default constant of 60 (120 questions, top 4) | **87.5%** [80.4, 92.3] vs. **74.2%** [65.7, 81.2]; exact McNemar p = 0.007 |
| Same, final retriever (dense + BM25's best passage) | 90.8% [84.3, 94.8] |
| End-to-end answer accuracy, final configuration | **81.9%** [74.9, 87.4]; 81.3% to 83.3% over three runs |
| Same, first design (rank fusion) | 70.8% [62.9, 77.6] |
| Same, whole corpus in the prompt and no retrieval | 89.6% [83.5, 93.6], at 4.0 times the input tokens |
| With an answer passage in its context, did the model answer? | Always: 488 of 488 calls over five runs, 487 scored correct |
| Without one, did it hand the question to HR? | 40 of 62 calls (64.5%) |
| Scripted check of the six main user tasks, two wordings each | 12/12 passed |
| Automated tests | 64/64 passed |

What the test located:

- **Rank fusion lost because of its default constant, on this corpus.** With 32 passages a
  constant of 60 makes the fused score nearly an average of ranks. On held-out set 3, tested as
  planned, three-way fusion with a constant of 1 put the answer passage in the top 4 for
  **89.2%** (107/120) against **75.8%** (91/120) at 60 (sign-flip test over answer passages
  p = 0.024; 20 vs 4 questions, McNemar p = 0.002). Dense retrieval alone reached 92.5%; it
  stayed ahead of the tuned fusion by 3.3 points, interval [-2.7, 9.3], so a tie is not claimed.
- **No error came from a question whose answer passage reached the model.** The 26 errors of the
  test run arose in the router and the greeting rule (12), in retrieval (11), and in 3
  out-of-scope questions that the model answered instead of handing to HR.
- **At this corpus size retrieval is optional.** The policies are 2,623 words; sending all of
  them was 7.6 points more accurate than the final configuration, at 4 times the input tokens.
  Retrieval starts to matter when the documents no longer fit the prompt or the budget.

**Which version was tested.** Every number above was produced by the version tagged
[`e2-evaluated`](../../tree/e2-evaluated), frozen before the test. One thing was changed
afterwards: a message that greets and then asks ("Hi, what ID do you need before my start
date?") used to receive only the welcome text and is now answered like any other question. A
re-run of the same 144 questions with that change answered 124 (86.1%); the six questions that
had been taken for greetings were handled correctly and nothing else changed. That re-run is a
check of the fix, not a test result, because the fix was made with these questions in view.
Held-out set 3 was run once on the version tagged [`e3-evaluated`](../../tree/e3-evaluated), whose
retrieval code is the same as `e2-evaluated`.

The first held-out set (48 questions) had shown the same retrieval difference, 88.9% against
75.0%, on too few questions to test it. The task check shows that the tasks can be completed,
not how easy they are for people; a user study with the System Usability Scale is prepared at
`/survey` and has not been run.

![Answer passage in context on held-out sets 2 and 3, with passage-cluster intervals](docs/screenshots/retrieval_heldout.png)

## 🧪 Testing

```bash
pytest -q                                   # 64 tests; no model calls, temporary database
python scripts/task_check.py                # six user tasks end to end with Claude
python evaluate.py --compare                # retrieval comparison → results/retrieval_comparison.md
python evaluate.py                          # full pipeline with Claude answers
python evaluate.py --offline                # full pipeline with the offline fallback
python evaluate.py --dataset evaluation/heldout2_questions.csv --run-label run1
python scripts/heldout2_analysis.py         # retrieval tests on held-out set 2 (no language model)
python scripts/heldout2_posthoc.py          # compares a run made after the greeting fix with the test run
python scripts/heldout2_followup.py         # post-hoc: cluster-level tests, RRF constant grid, wording of the sets
python scripts/heldout3_analysis.py         # the third held-out test, as planned in evaluation/E3_PLAN.md
python scripts/heldout3_posthoc.py          # post-hoc description of that test (per document, wording, re-asked facts)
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
| `evaluation/` | Question sets with labels: standard (55), reworded (35), held-out 1 (48), held-out 2 (144), router; [`evaluation/README.md`](evaluation/README.md) documents them and [`E2_PLAN.md`](evaluation/E2_PLAN.md) is the analysis plan written before held-out 2 existed |
| `results/` | Created when you run an evaluation (not stored in the repo) |
| `scripts/` | Demo reset, task check, token measurement, demo recording, question-set validation (`validate_questions.py`), held-out analysis (`heldout2_analysis.py`) |
| `tests/` | Automated tests |

## 📄 About

This repository holds the code and the question sets for the paper *Does the Answer Reach the Model?
Passage-Level Evaluation of a Grounded HR Chatbot*.

## 🔖 How to cite

If you use the code, the question sets or the results, please cite the paper. GitHub's
**Cite this repository** button reads [`CITATION.cff`](CITATION.cff).

```bibtex
@unpublished{zahid2026hrassist,
  author = {Zahid, Muhammad and Kaif, Muhammad and Fahad, Muhammad and {Maryam}},
  title  = {Does the Answer Reach the Model? Passage-Level Evaluation of a Grounded {HR} Chatbot},
  year   = {2026},
  note   = {Department of Computer Science, Dawood University of Engineering \& Technology.
            Code and question sets: \url{https://github.com/zahidrahimoon/HRAssist}}
}
```

What can be reused on its own:

- **402 labelled questions** in five sets (`evaluation/`), each with its source document and
  keywords, 312 of them written by agents that saw only the policy documents.
- **The measure**: whether a passage that contains the answer is among the passages the model
  receives (AiC@k), and the cross-table of that against what the model did
  (`scripts/heldout2_analysis.py`).
- **The analysis plans** of the second and third held-out tests, written before their
  questions existed (`evaluation/E2_PLAN.md`, `evaluation/E3_PLAN.md`); the repository
  history shows each plan before its question file.

**Author:** Muhammad Zahid · **Co-authors:** Muhammad Kaif, Muhammad Fahad, Maryam<br>
Department of Computer Science, Dawood University of Engineering & Technology.
The policies, company and people are fictional, written for academic demonstration.
