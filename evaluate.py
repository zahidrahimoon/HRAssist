"""
HRAssist evaluation script.

  python evaluate.py                       # full pipeline, Claude answers, hybrid retrieval
  python evaluate.py --offline             # full pipeline with the offline fallback (no Claude answers)
  python evaluate.py --retriever tfidf     # baseline retriever
  python evaluate.py --dataset evaluation/paraphrase_questions.csv
  python evaluate.py --compare             # retrieval-only comparison of tfidf / bm25 / hybrid on both
                                           # datasets (no answer generation, cheap)

Every run calls the same pipeline the web app uses (app/pipeline.py).
"""
import argparse
import csv
import hashlib
import json
import os
import subprocess

# Benchmarks use only the fixed policy documents, never answers HR added in the console.
os.environ["INCLUDE_HR_ANSWERS"] = "0"
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

from app.config import (
    EMBEDDING_MODEL, EMBEDDING_PROVIDER, EVALUATION_DIR, MIN_SCORE, MIN_SEMANTIC_SCORE, RESULTS_DIR,
    RETRIEVER_MODE, TOP_K, CLAUDE_EFFORT, CLAUDE_TIMEOUT_S,
)
from app.llm import llm_available, llm_label
from app.pipeline import answer_question
from app.retriever import get_retriever

OOS = "Out-of-scope"


def _git(*args: str) -> str:
    """Output of a git command in this repository, or "" when git is unavailable."""
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=10,
                              cwd=Path(__file__).resolve().parent).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
DATASETS = {
    "standard": EVALUATION_DIR / "test_questions.csv",
    "paraphrase": EVALUATION_DIR / "paraphrase_questions.csv",
    "heldout": EVALUATION_DIR / "heldout_questions.csv",
}


def parse_args():
    parser = argparse.ArgumentParser(description="Run HRAssist Evaluation Suite")
    parser.add_argument("--offline", action="store_true",
                        help="Use the offline fallback instead of Claude for answers")
    parser.add_argument("--retriever", choices=["baseline", "tfidf", "bm25", "dense", "dense_lex", "hybrid"], default=RETRIEVER_MODE)
    parser.add_argument("--dataset", type=Path, default=DATASETS["standard"])
    parser.add_argument("--compare", action="store_true",
                        help="Retrieval-only comparison of all retrievers on both datasets")
    parser.add_argument("--router", action="store_true",
                        help="Action-router accuracy: labelled personal requests + all policy questions")
    parser.add_argument("--delay", type=float, default=0.0,
                        help="Seconds to wait between model calls")
    parser.add_argument("--run-label", default="",
                        help="Suffix for the result files (e.g. run2), so a repeated run does not overwrite the first")
    return parser.parse_args()


def answer_in_context(chunks: List[Dict[str, Any]], item: Dict[str, Any]) -> bool:
    """True if a passage given to the model comes from the expected file and contains every
    expected keyword, i.e. the model was shown what it needed to answer."""
    return any(c.get("source") == item["expected_source"] and
               all(k in f"{c.get('heading', '')}\n{c.get('text', '')}".lower() for k in item["keywords"])
               for c in chunks)


def load_dataset(csv_path: Path) -> List[Dict[str, Any]]:
    with open(csv_path, "r", encoding="utf-8") as f:
        return [
            {
                "question": row["question"].strip(),
                "expected_source": row["expected_source_file"].strip(),
                "keywords": [k.strip().lower() for k in row["expected_keywords"].split(";") if k.strip()],
                "category": row["category"].strip(),
            }
            for row in csv.DictReader(f)
        ]


def pct(part: float, whole: float) -> float:
    return part / whole * 100.0 if whole else 0.0


# ---------------------------------------------------------------------------------------------
# Full pipeline evaluation
# ---------------------------------------------------------------------------------------------
def evaluate(dataset_path: Path, mode: str, offline: bool, delay: float, run_label: str = "") -> None:
    dataset = load_dataset(dataset_path)
    online = not offline and llm_available()
    answer_label = llm_label() if online else "Offline fallback"
    tag = f"{dataset_path.stem}_{mode}_{'online' if online else 'offline'}" + (f"_{run_label}" if run_label else "")

    print(f"\nHRAssist evaluation: {len(dataset)} questions | retriever={mode} | answers={answer_label}\n")

    results, latencies = [], []
    for idx, item in enumerate(dataset, 1):
        start = time.time()
        res = answer_question(item["question"], history=[], mode=mode, force_offline=not online)
        latency_ms = round((time.time() - start) * 1000, 2)
        latencies.append(latency_ms)

        is_oos = item["category"] == OOS
        sources = [c["source"] for c in res.chunks]
        top1 = (not is_oos) and not res.escalated and sources[:1] == [item["expected_source"]]
        top3 = (not is_oos) and not res.escalated and item["expected_source"] in sources[:3]
        rank = sources.index(item["expected_source"]) + 1 if item["expected_source"] in sources else 0
        answer_lower = res.answer.lower()
        kw_ok = all(k in answer_lower for k in item["keywords"])
        in_context = (not is_oos) and answer_in_context(res.chunks, item)
        # An out-of-scope question is only answered correctly if it was actually escalated.
        correct = (res.escalated and kw_ok) if is_oos else (kw_ok and not res.escalated)

        results.append({
            "id": idx, "category": item["category"], "question": item["question"],
            "expected_source": item["expected_source"],
            "retrieved_top1": "None (Escalated)" if res.escalated else (sources[0] if sources else ""),
            "top1_match": top1, "top3_match": top3,
            "reciprocal_rank": round(1 / rank, 3) if rank and not is_oos and not res.escalated else 0,
            "escalated": res.escalated, "used_llm": res.used_llm,
            "best_lexical": round(res.best_lexical, 4),
            "best_semantic": "" if res.best_semantic is None else round(res.best_semantic, 4),
            "answer_in_context": in_context,
            "answer_correct": correct, "latency_ms": latency_ms,
            "input_tokens": (res.usage or {}).get("input_tokens", ""),
            "output_tokens": (res.usage or {}).get("output_tokens", ""),
            "model": (res.usage or {}).get("model", ""),
            "grounding_verified": "" if not res.grounding or not res.used_llm else res.grounding["verified"],
            # How the pipeline handled the question: needed to tell router take-overs, greetings and
            # sensitive-topic messages apart from retrieval outcomes.
            "intent": res.intent, "action": res.action or "", "sensitive": res.sensitive or "",
            # The passages given to the model, in prompt order, so every "answer in context" label can be audited.
            "context": " || ".join(f"{c['source']}#{c['heading']}" for c in res.chunks),
            "answer": res.answer,
        })
        print(f"[{idx:02d}/{len(dataset)}] {'✓' if correct else '✗'} {item['category']:<20} "
              f"{latency_ms:8.1f} ms | {item['question'][:55]}")
        if online and res.used_llm and delay:
            time.sleep(delay)

    in_scope = [r for r in results if r["category"] != OOS]
    oos = [r for r in results if r["category"] == OOS]
    metrics = {
        "Top-1 retrieval accuracy": pct(sum(r["top1_match"] for r in in_scope), len(in_scope)),
        "Top-3 retrieval accuracy": pct(sum(r["top3_match"] for r in in_scope), len(in_scope)),
        "Mean reciprocal rank (MRR)": float(np.mean([r["reciprocal_rank"] for r in in_scope])),
        "Answer keyword accuracy": pct(sum(r["answer_correct"] for r in results), len(results)),
        "Out-of-scope detection": pct(sum(r["escalated"] for r in oos), len(oos)),
        "False escalation rate": pct(sum(r["escalated"] for r in in_scope), len(in_scope)),
        "Answer passage in context": pct(sum(r["answer_in_context"] for r in in_scope), len(in_scope)),
        "Escalations without the answer passage": pct(
            sum(r["escalated"] and not r["answer_in_context"] for r in in_scope),
            sum(r["escalated"] for r in in_scope)) if any(r["escalated"] for r in in_scope) else None,
        "Answers generated by the LLM": pct(sum(r["used_llm"] for r in in_scope), len(in_scope)),
        "Average latency (ms)": float(np.mean(latencies)),
        "Median latency (ms)": float(np.median(latencies)),
        "p95 latency (ms)": float(np.percentile(latencies, 95)),
    }

    categories: Dict[str, Dict[str, int]] = {}
    for r in results:
        c = categories.setdefault(r["category"], {"n": 0, "ret": 0, "ans": 0})
        c["n"] += 1
        c["ret"] += r["top1_match"] if r["category"] != OOS else r["escalated"]
        c["ans"] += r["answer_correct"]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = RESULTS_DIR / f"evaluation_results_{tag}.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    md_path = RESULTS_DIR / f"evaluation_report_{tag}.md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# HRAssist Evaluation Report\n\n")
        f.write(f"- **Date:** {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"- **Dataset:** {dataset_path.name} ({len(results)} questions, {len(oos)} out-of-scope)\n")
        f.write(f"- **Retriever:** {mode} (TOP_K={TOP_K}, MIN_SCORE={MIN_SCORE}, "
                f"MIN_SEMANTIC_SCORE={MIN_SEMANTIC_SCORE})\n")
        f.write(f"- **Answers:** {answer_label}\n\n")
        f.write("## Overall\n\n| Metric | Value |\n|:---|---:|\n")
        for name, value in metrics.items():
            shown = ("n/a" if value is None else f"{value:.3f}" if "MRR" in name
                     else f"{value:.1f}" if "ms" in name else f"{value:.1f}%")
            f.write(f"| {name} | {shown} |\n")
        f.write("\n## By category\n\n| Category | Questions | Retrieval / escalation | Answer accuracy |\n"
                "|:---|:---:|:---:|:---:|\n")
        for cat, c in categories.items():
            f.write(f"| {cat} | {c['n']} | {pct(c['ret'], c['n']):.1f}% | {pct(c['ans'], c['n']):.1f}% |\n")
        f.write("\nRetrieval accuracy is measured on in-scope questions only; for the out-of-scope row the "
                "middle column is the escalation rate.\n")

    gen = [r for r in results if r["used_llm"]]
    checked = [r for r in gen if r["grounding_verified"] != ""]
    tokens = {
        "generated_answers": len(gen),
        "mean_input_tokens": float(np.mean([r["input_tokens"] for r in gen])) if gen else None,
        "mean_output_tokens": float(np.mean([r["output_tokens"] for r in gen])) if gen else None,
        "total_tokens": int(sum(r["input_tokens"] + r["output_tokens"] for r in gen)) if gen else 0,
        "models": sorted({r["model"] for r in gen}),
        "effort": CLAUDE_EFFORT,
        # Model calls that failed and fell back to the raw passage: a run with any of these is not a fair measurement.
        "fallback_answers": sum(1 for r in results if str(r["answer"]).startswith("From the HR policy")),
        "figure_check_verified_pct": pct(sum(r["grounding_verified"] is True for r in checked), len(checked)) if checked else None,
    }
    summary = {
        "date": time.strftime("%Y-%m-%d %H:%M:%S"), "dataset": dataset_path.name, "retriever": mode,
        "answers": answer_label, "online": online, "n_questions": len(results), "n_out_of_scope": len(oos),
        "top_k": TOP_K, "min_score": MIN_SCORE, "min_semantic_score": MIN_SEMANTIC_SCORE,
        "metrics": metrics,
        "tokens": tokens,
        "embeddings": f"{EMBEDDING_PROVIDER}:{EMBEDDING_MODEL}",
        # Provenance: which questions, which code, which call settings produced these numbers.
        "run_label": run_label, "dataset_sha256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
        "code_commit": _git("rev-parse", "HEAD"), "code_dirty": bool(_git("status", "--porcelain", "--", "app", "evaluate.py")),
        "claude_timeout_s": CLAUDE_TIMEOUT_S,
        "categories": {cat: {"n": c["n"], "retrieval_pct": pct(c["ret"], c["n"]), "answer_pct": pct(c["ans"], c["n"])}
                       for cat, c in categories.items()},
    }
    (RESULTS_DIR / f"summary_{tag}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\n" + "\n".join(f"{k:<30}: n/a" if v is None else f"{k:<30}: {v:.3f}" if "MRR" in k
                           else f"{k:<30}: {v:.1f}" for k, v in metrics.items()))
    print(f"\nSaved {csv_path}\nSaved {md_path}\n")


# ---------------------------------------------------------------------------------------------
# Retrieval-only comparison (the ablation table in the paper)
# ---------------------------------------------------------------------------------------------
def compare() -> None:
    retriever = get_retriever()
    modes = ["baseline", "tfidf", "bm25", "dense", "dense_lex", "hybrid"]
    rows, calibration = [], {}
    for ds_name, path in DATASETS.items():
        dataset = load_dataset(path)
        for mode in modes:
            hits1 = hits3 = rr = escal_in = escal_oos = aic = 0
            latencies, sem_in, sem_oos = [], [], []
            n_in = sum(1 for d in dataset if d["category"] != OOS)
            n_oos = len(dataset) - n_in
            for item in dataset:
                start = time.time()
                r = retriever.retrieve(item["question"], k=TOP_K, mode=mode)
                latencies.append((time.time() - start) * 1000)
                sources = [c["source"] for c in r.chunks]
                if item["category"] == OOS:
                    escal_oos += not r.in_scope
                    if r.best_semantic is not None:
                        sem_oos.append(r.best_semantic)
                    continue
                if r.best_semantic is not None:
                    sem_in.append(r.best_semantic)
                if not r.in_scope:
                    escal_in += 1
                    continue
                aic += answer_in_context(r.chunks, item)
                hits1 += sources[:1] == [item["expected_source"]]
                hits3 += item["expected_source"] in sources[:3]
                if item["expected_source"] in sources:
                    rr += 1 / (sources.index(item["expected_source"]) + 1)
            dense = "yes" if (mode in ("hybrid", "dense", "dense_lex") and retriever.doc_embeddings is not None) else "no"
            rows.append([ds_name, mode, dense, pct(hits1, n_in), pct(hits3, n_in), rr / n_in,
                         pct(escal_oos, n_oos), pct(escal_in, n_in), float(np.mean(latencies)),
                         pct(aic, n_in)])
            if sem_in:
                calibration[ds_name] = (sem_in, sem_oos)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    md_path = RESULTS_DIR / "retrieval_comparison.md"
    header = ["Dataset", "Retriever", "Embeddings", "Top-1", "Top-3", "MRR",
              "OOS detected", "False escalation", "Avg ms", "Answer in context"]
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(f"# Retrieval comparison\n\n- **Date:** {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"- TOP_K={TOP_K}, MIN_SCORE={MIN_SCORE}, MIN_SEMANTIC_SCORE={MIN_SEMANTIC_SCORE}\n\n")
        f.write("| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n")
        for r in rows:
            f.write(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]:.1f}% | {r[4]:.1f}% | {r[5]:.3f} | "
                    f"{r[6]:.1f}% | {r[7]:.1f}% | {r[8]:.1f} | {r[9]:.1f}% |\n")
        if calibration:
            f.write("\n## Semantic-score calibration (best chunk similarity per question)\n\n"
                    "| Dataset | In-scope min | In-scope mean | Out-of-scope max | Out-of-scope mean |\n"
                    "|---|---:|---:|---:|---:|\n")
            for ds, (s_in, s_oos) in calibration.items():
                f.write(f"| {ds} | {min(s_in):.3f} | {np.mean(s_in):.3f} | "
                        f"{max(s_oos) if s_oos else 0:.3f} | {np.mean(s_oos) if s_oos else 0:.3f} |\n")
    (RESULTS_DIR / "retrieval_comparison.json").write_text(json.dumps({
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "columns": ["dataset", "retriever", "embeddings", "top1_pct", "top3_pct", "mrr",
                    "oos_detected_pct", "false_escalation_pct", "avg_ms", "answer_in_context_pct"],
        "rows": rows,
        "calibration": {ds: {"in_scope_min": min(a), "in_scope_mean": float(np.mean(a)),
                             "oos_max": max(b) if b else None, "oos_mean": float(np.mean(b)) if b else None}
                        for ds, (a, b) in calibration.items()},
    }, indent=2), encoding="utf-8")
    print(open(md_path, encoding="utf-8").read())
    print(f"Saved {md_path}")


# ---------------------------------------------------------------------------------------------
# Action-router accuracy
# ---------------------------------------------------------------------------------------------
def evaluate_router() -> None:
    """
    Positives: evaluation/router_questions.csv (personal requests, labelled with the action).
    Negatives: every policy question in the standard and paraphrase sets (must not be routed).
    """
    from app.actions import detect_action
    with open(EVALUATION_DIR / "router_questions.csv", encoding="utf-8") as f:
        positives = [(r["question"], r["expected_action"]) for r in csv.DictReader(f)]
    negatives = [d["question"] for path in DATASETS.values() for d in load_dataset(path)]
    pos = [(q, exp, detect_action(q)) for q, exp in positives]
    neg = [(q, detect_action(q)) for q in negatives]
    correct = sum(got == exp for _, exp, got in pos)
    missed = [(q, exp, got) for q, exp, got in pos if got != exp]
    hijacked = [(q, got) for q, got in neg if got]
    result = {
        "date": time.strftime("%Y-%m-%d %H:%M:%S"),
        "n_personal": len(pos), "n_policy": len(neg),
        "action_accuracy_pct": pct(correct, len(pos)),
        "policy_passthrough_pct": pct(len(neg) - len(hijacked), len(neg)),
        "errors": [{"question": q, "expected": e, "got": g} for q, e, g in missed],
        "hijacked": [{"question": q, "got": g} for q, g in hijacked],
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "router_accuracy.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Personal requests routed to the right action: {correct}/{len(pos)} ({result['action_accuracy_pct']:.1f}%)")
    print(f"Policy questions left to RAG:                 {len(neg) - len(hijacked)}/{len(neg)}")
    for q, e, g in missed:
        print(f"  MISS expected {e:<22} got {g!s:<22} {q}")
    for q, g in hijacked:
        print(f"  HIJACK {g:<22} {q}")


if __name__ == "__main__":
    args = parse_args()
    if args.router:
        evaluate_router()
    elif args.compare:
        compare()
    else:
        evaluate(args.dataset, args.retriever, args.offline, args.delay, args.run_label)
