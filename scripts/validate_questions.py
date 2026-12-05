"""
Validates a question set BEFORE it is frozen. No retriever and no model is run: these are label
checks only, so they can be done without looking at any result.

    .venv/bin/python scripts/validate_questions.py evaluation/heldout2_questions.csv [--per-document 20] [--oos 24]

Checks
  1. columns, category values, counts per document (when --per-document / --oos are given);
  2. every expected keyword of an answerable question occurs verbatim (case-insensitive) in its
     expected source document; out-of-scope rows have no keywords;
  3. no repeated question inside the file, and no repeated keyword set within one document;
  4. no question whose normalised text equals a question in another set in evaluation/.
Exit code 0 when everything passes; otherwise prints every problem and exits 1.
"""
import argparse
import csv
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KB, EVAL = ROOT / "knowledge_base", ROOT / "evaluation"
CATEGORY = {"leave_policy.md": "Leave", "workplace_policies.md": "Workplace policies",
            "recruitment_process.md": "Recruitment", "job_applications.md": "Job applications",
            "onboarding.md": "Onboarding", "benefits_payroll.md": "Benefits"}
OOS_FILE, OOS = "out_of_scope.md", "Out-of-scope"


def norm(q: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", q.lower()).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--per-document", type=int, default=None)
    ap.add_argument("--oos", type=int, default=None)
    args = ap.parse_args()

    rows = list(csv.DictReader(open(args.path, encoding="utf-8", newline="")))
    problems = []
    if not rows or list(rows[0].keys()) != ["question", "expected_source_file", "expected_keywords", "category"]:
        print("Wrong header:", list(rows[0].keys()) if rows else "empty file")
        return 1
    docs = {f: (KB / f).read_text(encoding="utf-8").lower() for f in CATEGORY}
    seen_q, seen_kw = Counter(), Counter()
    for n, r in enumerate(rows, 2):
        q, src, cat = r["question"].strip(), r["expected_source_file"].strip(), r["category"].strip()
        kws = [k.strip() for k in r["expected_keywords"].split(";") if k.strip()]
        if not q:
            problems.append(f"line {n}: empty question")
        seen_q[norm(q)] += 1
        if src == OOS_FILE:
            if cat != OOS or kws:
                problems.append(f"line {n}: out-of-scope row must have category {OOS} and no keywords")
            continue
        if src not in CATEGORY:
            problems.append(f"line {n}: unknown source file {src!r}")
            continue
        if cat != CATEGORY[src]:
            problems.append(f"line {n}: category {cat!r} does not match {src} ({CATEGORY[src]})")
        if not kws:
            problems.append(f"line {n}: answerable question without keywords")
        for k in kws:
            if k.lower() not in docs[src]:
                problems.append(f"line {n}: keyword {k!r} is not in {src}")
        seen_kw[(src, tuple(sorted(k.lower() for k in kws)))] += 1
    problems += [f"repeated question: {q!r}" for q, c in seen_q.items() if c > 1]
    problems += [f"repeated keyword set in {src}: {kw}" for (src, kw), c in seen_kw.items() if c > 1]

    per_doc = Counter(r["expected_source_file"].strip() for r in rows)
    if args.per_document is not None:
        problems += [f"{f}: {per_doc.get(f, 0)} questions, expected {args.per_document}"
                     for f in CATEGORY if per_doc.get(f, 0) != args.per_document]
    if args.oos is not None and per_doc.get(OOS_FILE, 0) != args.oos:
        problems.append(f"out of scope: {per_doc.get(OOS_FILE, 0)} questions, expected {args.oos}")

    mine = {norm(r["question"]) for r in rows}
    for other in sorted(EVAL.glob("*.csv")):
        if (other.resolve() == args.path.resolve() or other.name.endswith("_sections.csv")   # label sidecars, not question sets
                or "question" not in open(other, encoding="utf-8").readline()):
            continue
        dup = mine & {norm(r["question"]) for r in csv.DictReader(open(other, encoding="utf-8"))}
        problems += [f"same question as in {other.name}: {q!r}" for q in sorted(dup)]

    print(f"{args.path.name}: {len(rows)} rows; per source: {dict(sorted(per_doc.items()))}")
    print(f"sha256 {hashlib.sha256(args.path.read_bytes()).hexdigest()}")
    for p in problems:
        print("PROBLEM:", p)
    print("PASS" if not problems else f"{len(problems)} problem(s)")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
