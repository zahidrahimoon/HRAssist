"""
E2 analysis: the second held-out test, as pre-registered before the question set existed (2026-12-05).

    .venv/bin/python scripts/heldout2_analysis.py                                  # the real analysis
    .venv/bin/python scripts/heldout2_analysis.py --target heldout --out /tmp/x
        # acceptance check: must reproduce the first held-out set's numbers (32/36, 27/36, 25/36; 7 vs 2)

Retrieval part (deterministic, no language model):
  - per-question "answer passage in context" (AiC@k) and Top-1 document match for every retriever, on
    all four question sets, WITHOUT the scope threshold (all answerable questions in the denominator);
  - confirmatory tests on the target set: dense vs three-way RRF (H1), dense vs original TF-IDF (H2),
    exact McNemar, Holm over the two;
  - 95% Wilson intervals, and a cluster bootstrap over answer passages (several questions target the
    same passage) for the rates and for the paired difference dense - RRF;
  - per-document breakdown; sensitivity restricted to questions that have an answer-bearing passage;
  - Amendment A1: document-level recall at the same cutoff (Doc@k), strict whole-token keyword
    matching, an unseen-facts subset, and a second cluster interval that resamples whole documents;
  - Amendment A2: a section-level label from the question writer (evaluation/heldout2_sections.csv),
    used to check the keyword proxy;
  - exploratory fusion variants: two-way RRF (BM25 + dense), three-way RRF with dense counted twice,
    convex combination of min-max-normalised BM25 and dense scores (alpha tuned on development sets).
End-to-end part (reads the run files written by evaluate.py; skipped when they do not exist):
  - outcomes per run with Wilson intervals; model-call fallbacks count as incorrect;
  - failure attribution: answer passage in context (yes/no) x outcome;
  - run-to-run variation over the repeated runs; final configuration vs first design (McNemar);
  - Amendment A1: the full-corpus baseline run, and an error table that sums to the number of errors.

Derived files, rewritten in full: results/heldout2_retrieval.json, results/heldout2_analysis.json.
"""
import argparse
import csv
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import binomtest
from sklearn.metrics.pairwise import cosine_similarity

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE))
os.environ["INCLUDE_HR_ANSWERS"] = "0"
from app.config import EMBEDDING_MODEL, TOP_K  # noqa: E402
from app.embeddings import embed_texts  # noqa: E402
from app.retriever import RRF_K, get_retriever  # noqa: E402
from evaluate import OOS, answer_in_context, load_dataset  # noqa: E402

RES = CODE / "results"
EVAL = CODE / "evaluation"
FILES = {"standard": "test_questions.csv", "paraphrase": "paraphrase_questions.csv",
         "heldout": "heldout_questions.csv", "heldout2": "heldout2_questions.csv"}
DEV = ("standard", "paraphrase")
MODES = ("baseline", "tfidf", "bm25", "hybrid", "dense", "dense_lex")      # the system's own code paths
EXPLORATORY = ("rrf2", "rrf3_dense2", "cc")                                # computed here from raw scores
SEED, DRAWS = 20261205, 2000
ALPHAS = [round(a / 10, 1) for a in range(11)]


# ------------------------------------------------------------------ statistics
def wilson(k, n, z=1.959964):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": int(k), "n": int(n), "pct": round(100 * p, 1), "lo": round(100 * max(0, c - h), 1),
            "hi": round(100 * min(1, c + h), 1)}


def mcnemar(a, b):
    """a, b: paired lists of booleans. Discordant counts and the exact two-sided p."""
    a_only = sum(x and not y for x, y in zip(a, b))
    b_only = sum(y and not x for x, y in zip(a, b))
    n = a_only + b_only
    p = binomtest(a_only, n, 0.5).pvalue if n else 1.0
    return {"a_only": int(a_only), "b_only": int(b_only), "p": float(p), "n_pairs": len(a)}


def holm(tests):
    """tests: {name: mcnemar dict}. Adds p_holm in place (step-down, monotone)."""
    order = sorted(tests, key=lambda n: tests[n]["p"])
    running = 0.0
    for i, name in enumerate(order):
        running = max(running, min(1.0, (len(order) - i) * tests[name]["p"]))
        tests[name]["p_holm"] = running
    return tests


def cluster_boot(clusters, stat, rng):
    """Percentile interval from resampling whole clusters with replacement.
    clusters: list of lists of per-question records; stat: records -> float."""
    out = []
    for _ in range(DRAWS):
        pick = rng.integers(0, len(clusters), len(clusters))
        s = stat([r for i in pick for r in clusters[i]])
        if s == s:
            out.append(s)
    lo, hi = np.percentile(out, [2.5, 97.5])
    return [round(float(lo), 1), round(float(hi), 1)]


# ------------------------------------------------------------------ retrieval
def strict_has(text, kw):
    """Whole-token match: the keyword may not be glued to a letter or digit on either side."""
    return re.search(r"(?<![0-9a-z])" + re.escape(kw) + r"(?![0-9a-z])", text) is not None


def bearing_strict(chunk_text, kws):
    return all(strict_has(chunk_text, k) for k in kws)


def ranks_of(scores):
    r = np.empty(len(scores), dtype=int)
    r[np.argsort(-scores)] = np.arange(1, len(scores) + 1)
    return r


def minmax(s):
    lo, hi = float(s.min()), float(s.max())
    return np.zeros_like(s, dtype=float) if hi == lo else (s - lo) / (hi - lo)


def retrieval_records(name, ret):
    """One record per answerable question: hits and Top-1 per retriever, gold passages, raw fusion inputs."""
    items = [i for i in load_dataset(EVAL / FILES[name]) if i["category"] != OOS]
    texts = [f"{c.heading}\n{c.text}".lower() for c in ret.chunks]
    side = EVAL / f"{Path(FILES[name]).stem.replace('_questions', '')}_sections.csv"   # writer's intended section
    sections = ({r["question"].strip(): r["section"].strip() for r in csv.DictReader(open(side, encoding="utf-8"))}
                if side.exists() else {})
    qv = embed_texts([i["question"] for i in items], "RETRIEVAL_QUERY")
    assert qv is not None, "embeddings unavailable"
    recs = []
    for qi, (item, q) in enumerate(zip(items, qv)):
        gold = {i for i, c in enumerate(ret.chunks)
                if c.source == item["expected_source"] and all(k in texts[i] for k in item["keywords"])}
        gold_strict = {i for i in gold if bearing_strict(texts[i], item["keywords"])}
        sec = sections.get(item["question"])
        in_sec = (lambda heading: heading.startswith(f"{sec}. ")) if sec else (lambda heading: False)
        gold_sec = {i for i in gold if in_sec(ret.chunks[i].heading)}
        rec = {"dataset": name, "question": item["question"], "expected_source": item["expected_source"],
               "keywords": item["keywords"], "labelled": bool(gold), "labelled_strict": bool(gold_strict),
               "cluster": f"p{min(gold)}" if gold else f"none{qi}", "hit": {}, "top1": {}, "doc": {}, "hit_strict": {},
               "section": sec or "", "labelled_sec": bool(gold_sec), "hit_sec": {}}
        for m in MODES:                                   # exactly the code path of stats.py for set 1
            chunks = ret.retrieve(item["question"], k=TOP_K, mode=m).chunks
            rec["hit"][m] = bool(answer_in_context(chunks, item))
            rec["top1"][m] = [c["source"] for c in chunks][:1] == [item["expected_source"]]
            rec["doc"][m] = item["expected_source"] in [c["source"] for c in chunks]
            rec["hit_strict"][m] = any(
                c.get("source") == item["expected_source"]
                and bearing_strict(f"{c.get('heading', '')}\n{c.get('text', '')}".lower(), item["keywords"]) for c in chunks)
            rec["hit_sec"][m] = any(
                c.get("source") == item["expected_source"] and in_sec(c.get("heading", ""))
                and all(k in f"{c.get('heading', '')}\n{c.get('text', '')}".lower() for k in item["keywords"]) for c in chunks)
        lex = cosine_similarity(ret.vectorizer.transform([item["question"]]), ret.tfidf_matrix).flatten()
        bm = ret.bm25.scores(item["question"])
        dense = ret.doc_embeddings @ q
        rec["_scores"] = (lex, bm, dense)
        rec["_gold"] = gold
        rec["_gold_strict"] = gold_strict
        rec["_gold_sec"] = gold_sec
        # The raw-score path must agree with the system's own path, or the exploratory rows are not comparable.
        top_dense = set(np.argsort(-dense)[:TOP_K].tolist())
        fused3 = sum(1.0 / (RRF_K + ranks_of(s)) for s in (lex, bm, dense))
        top_rrf3 = set(np.argsort(-fused3)[:TOP_K].tolist())
        assert bool(gold & top_dense) == rec["hit"]["dense"], f"dense path mismatch: {item['question']}"
        assert bool(gold & top_rrf3) == rec["hit"]["hybrid"], f"RRF path mismatch: {item['question']}"
        variants = {"rrf2": sum(1.0 / (RRF_K + ranks_of(s)) for s in (bm, dense)),
                    "rrf3_dense2": fused3 + 1.0 / (RRF_K + ranks_of(dense))}
        for m, s in variants.items():
            fill(rec, m, np.argsort(-s), ret.chunks)
        recs.append(rec)
    return recs


def fill(rec, m, order, chunks):
    """Hit, strict hit, Top-1 and Doc@k of a ranking computed here from raw scores."""
    top = order[:TOP_K].tolist()
    rec["hit"][m] = bool(rec["_gold"] & set(top))
    rec["hit_strict"][m] = bool(rec["_gold_strict"] & set(top))
    rec["hit_sec"][m] = bool(rec["_gold_sec"] & set(top))
    rec["top1"][m] = chunks[int(order[0])].source == rec["expected_source"]
    rec["doc"][m] = any(chunks[i].source == rec["expected_source"] for i in top)


def cc_order(rec, alpha):
    lex, bm, dense = rec["_scores"]
    return np.argsort(-(alpha * minmax(dense) + (1 - alpha) * minmax(bm)))


def cc_hits(rec, alpha, chunks):
    order = cc_order(rec, alpha)
    return bool(rec["_gold"] & set(order[:TOP_K].tolist())), chunks[int(order[0])].source == rec["expected_source"]


def rate(recs, m, field="hit"):
    return 100.0 * sum(r[field][m] for r in recs) / len(recs) if recs else float("nan")


def retrieval_summary(recs, modes, rng):
    by_cluster = defaultdict(list)
    for r in recs:
        by_cluster[r["cluster"]].append(r)
    clusters = list(by_cluster.values())
    out = {"n": len(recs), "n_labelled": sum(r["labelled"] for r in recs), "n_clusters": len(clusters),
           "n_labelled_strict": sum(r["labelled_strict"] for r in recs), "aic": {}, "top1": {}, "doc": {}, "aic_strict": {}}
    for m in modes:
        out["aic"][m] = wilson(sum(r["hit"][m] for r in recs), len(recs))
        out["aic"][m]["cluster_ci"] = cluster_boot(clusters, lambda rs, m=m: rate(rs, m), rng)
        out["top1"][m] = wilson(sum(r["top1"][m] for r in recs), len(recs))
        out["doc"][m] = wilson(sum(r["doc"][m] for r in recs), len(recs))
        out["aic_strict"][m] = wilson(sum(r["hit_strict"][m] for r in recs), len(recs))
    if any(r["section"] for r in recs):     # Amendment A2.2: only where the writer's sections exist
        out["n_labelled_sec"] = sum(r["labelled_sec"] for r in recs)
        out["aic_sec"] = {m: wilson(sum(r["hit_sec"][m] for r in recs), len(recs)) for m in modes}
        pairs = [(r["hit"][m], r["hit_sec"][m]) for r in recs for m in modes]
        out["keyword_vs_section_agreement"] = wilson(sum(a == b for a, b in pairs), len(pairs))
        out["keyword_hit_but_wrong_section"] = sum(a and not b for a, b in pairs)
    return out, clusters


# ------------------------------------------------------------------ end to end
def truthy(v):
    return v == "True"


def handling(r):
    """How the pipeline dealt with the question (columns written by evaluate.py)."""
    if r["intent"] == "greeting":
        return "greeting"
    if r["action"]:
        return "router"
    if r["intent"] == "sensitive":
        return "sensitive"
    if truthy(r["escalated"]):
        return "declined" if truthy(r["used_llm"]) else "threshold"
    if truthy(r["used_llm"]):
        return "answered"
    return "fallback"      # the model call failed and the raw passage was returned


def load_run(tag):
    f = RES / f"evaluation_results_{tag}.csv"
    if not f.exists():
        return None
    rows = list(csv.DictReader(open(f, encoding="utf-8")))
    for r in rows:
        r["h"] = handling(r)
        r["oos"] = r["category"] == OOS
        # Pre-registered rule: a fallback answer is incorrect, whatever keywords the raw passage contains.
        r["ok"] = truthy(r["answer_correct"]) and r["h"] != "fallback"
        r["aic"] = truthy(r["answer_in_context"])
    return rows


def error_table(rows):
    """Amendment A1.6: every incorrect question in exactly one category; must sum to the number of errors."""
    cats = Counter()
    for r in rows:
        if r["ok"]:
            continue
        h = r["h"]
        if r["oos"]:
            cats[{"answered": "oos_answered", "greeting": "oos_greeting", "sensitive": "oos_sensitive",
                  "router": "oos_router", "fallback": "oos_model_call_failed"}[h]] += 1
        elif h == "router":
            cats["router"] += 1
        elif h in ("declined", "threshold"):
            cats["escalated_with_passage" if r["aic"] else "escalated_no_passage"] += 1
        elif h == "answered":
            cats["answered_kw_missing_in_context" if r["aic"] else "answered_kw_missing_no_passage"] += 1
        elif h == "fallback":
            cats["model_call_failed"] += 1
        else:
            cats["greeting_or_sensitive"] += 1
    n_err = sum(not r["ok"] for r in rows)
    assert sum(cats.values()) == n_err, "error table does not sum to the number of errors"
    return {"n_errors": n_err, "categories": dict(cats),
            "answerable_escalated_by_threshold": sum(1 for r in rows if not r["oos"] and r["h"] == "threshold")}


def run_summary(rows):
    ans = [r for r in rows if not r["oos"]]
    oos = [r for r in rows if r["oos"]]
    gen = [r for r in rows if r["grounding_verified"] != ""]
    esc = [r for r in ans if r["h"] in ("declined", "threshold")]
    declined = [r for r in ans if r["h"] == "declined"]
    retrieved = [r for r in ans if r["h"] in ("answered", "declined", "threshold", "fallback")]
    table = {f"{'in' if a else 'out'}_{o}": 0 for a in (True, False) for o in ("correct", "wrong", "declined", "fallback")}
    for r in retrieved:
        o = ("correct" if r["ok"] else "wrong") if r["h"] == "answered" else ("fallback" if r["h"] == "fallback" else "declined")
        table[f"{'in' if r['aic'] else 'out'}_{o}"] += 1
    no_passage_at_model = [r for r in ans if r["h"] in ("answered", "declined") and not r["aic"]]
    tok = [r for r in rows if truthy(r["used_llm"]) and r["input_tokens"] != ""]
    return {
        "n": len(rows), "n_answerable": len(ans), "n_oos": len(oos),
        "answer_accuracy": wilson(sum(r["ok"] for r in rows), len(rows)),
        "answer_accuracy_answerable": wilson(sum(r["ok"] for r in ans), len(ans)),
        "answer_in_context": wilson(sum(r["aic"] for r in ans), len(ans)),
        "false_escalation": wilson(len(esc), len(ans)),
        "oos_detected": wilson(sum(truthy(r["escalated"]) for r in oos), len(oos)),
        "figure_check_verified": wilson(sum(truthy(r["grounding_verified"]) for r in gen), len(gen)),
        "declined_without_passage": wilson(sum(not r["aic"] for r in declined), len(declined)),
        "declined_when_no_passage": wilson(sum(r["h"] == "declined" for r in no_passage_at_model), len(no_passage_at_model)),
        "router_takeovers_answerable": sum(r["h"] == "router" for r in ans),
        "fallbacks": sum(r["h"] == "fallback" for r in rows),
        "handling_answerable": dict(Counter(r["h"] for r in ans)),
        "handling_oos": dict(Counter(r["h"] for r in oos)),
        "attribution": table, "n_reached_retrieval": len(retrieved),
        "errors": error_table(rows),
        "mean_input_tokens": round(float(np.mean([int(r["input_tokens"]) for r in tok])), 1) if tok else None,
        "mean_output_tokens": round(float(np.mean([int(r["output_tokens"]) for r in tok])), 1) if tok else None,
        "models": sorted({r["model"] for r in tok}),
    }


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="heldout2", choices=["heldout", "heldout2"])
    ap.add_argument("--out", type=Path, default=RES)
    args = ap.parse_args()
    target = args.target
    rng = np.random.default_rng(SEED)
    ret = get_retriever()
    assert ret._ensure_dense(), "embeddings unavailable"

    sets = [s for s in FILES if (EVAL / FILES[s]).exists() and (s != "heldout2" or target == "heldout2")]
    recs = {s: retrieval_records(s, ret) for s in sets}

    # Convex combination: alpha tuned on the development sets only, then applied unchanged.
    dev = [r for s in DEV for r in recs[s]]
    dev_hits = {a: sum(cc_hits(r, a, ret.chunks)[0] for r in dev) for a in ALPHAS}
    best = max(dev_hits.values())
    alpha = sorted((a for a in ALPHAS if dev_hits[a] == best), key=lambda a: (abs(a - 0.5), a))[0]
    for s in sets:
        for r in recs[s]:
            fill(r, "cc", cc_order(r, alpha), ret.chunks)

    all_modes = MODES + EXPLORATORY
    out = {"target": target, "embedding_model": EMBEDDING_MODEL, "top_k": TOP_K, "rrf_k": RRF_K,
           "n_chunks": len(ret.chunks), "seed": SEED, "draws": DRAWS,
           "cc": {"alpha": alpha, "dev_hits_by_alpha": {str(a): int(h) for a, h in dev_hits.items()}, "n_dev": len(dev)},
           "retrieval": {}}
    clusters = {}
    for s in sets:
        out["retrieval"][s], clusters[s] = retrieval_summary(recs[s], all_modes, rng)

    t = recs[target]
    tests = holm({"dense_vs_hybrid": mcnemar([r["hit"]["dense"] for r in t], [r["hit"]["hybrid"] for r in t]),
                  "dense_vs_baseline": mcnemar([r["hit"]["dense"] for r in t], [r["hit"]["baseline"] for r in t])})
    diff = lambda rs: rate(rs, "dense") - rate(rs, "hybrid")   # noqa: E731
    lab = [r for r in t if r["labelled"]]
    per_doc = {}
    for doc in sorted({r["expected_source"] for r in t}):
        d = [r for r in t if r["expected_source"] == doc]
        per_doc[doc] = {"n": len(d), "dense": sum(r["hit"]["dense"] for r in d), "hybrid": sum(r["hit"]["hybrid"] for r in d),
                        "dense_only": sum(r["hit"]["dense"] and not r["hit"]["hybrid"] for r in d),
                        "hybrid_only": sum(r["hit"]["hybrid"] and not r["hit"]["dense"] for r in d)}
    out["confirmatory"] = {
        "tests": tests,
        "diff_dense_minus_hybrid_pts": round(diff(t), 1),
        "diff_cluster_ci": cluster_boot(clusters[target], diff, rng),
        "per_document": per_doc,
        "labelled_only": {"n": len(lab), "dense": wilson(sum(r["hit"]["dense"] for r in lab), len(lab)),
                          "hybrid": wilson(sum(r["hit"]["hybrid"] for r in lab), len(lab)),
                          "dense_vs_hybrid": mcnemar([r["hit"]["dense"] for r in lab], [r["hit"]["hybrid"] for r in lab])},
    }
    out["exploratory"] = {m: {"vs_dense": mcnemar([r["hit"]["dense"] for r in t], [r["hit"][m] for r in t])}
                          for m in ("rrf2", "rrf3_dense2", "cc", "dense_lex")}

    # ---- Amendment A1: sensitivity analyses for H1 (no separate claim)
    by_doc = defaultdict(list)
    for r in t:
        by_doc[r["expected_source"]].append(r)
    earlier = [r for s in sets if s != target and (target == "heldout2" or s in DEV) for r in recs[s]]
    old_kw = defaultdict(set)
    for r in earlier:
        old_kw[r["expected_source"]].update(r["keywords"])
    for r in t:   # A1.3: does the question re-ask a fact an earlier set already asked about?
        r["seen_fact"] = any(k in o or o in k for k in r["keywords"] for o in old_kw[r["expected_source"]])
    unseen = [r for r in t if not r["seen_fact"]]
    out["sensitivity"] = {
        "strict_matching": {
            "n_labelled_strict": sum(r["labelled_strict"] for r in t),
            "dense": wilson(sum(r["hit_strict"]["dense"] for r in t), len(t)),
            "hybrid": wilson(sum(r["hit_strict"]["hybrid"] for r in t), len(t)),
            "dense_vs_hybrid": mcnemar([r["hit_strict"]["dense"] for r in t], [r["hit_strict"]["hybrid"] for r in t])},
        "unseen_facts": {
            "n": len(unseen), "n_seen": len(t) - len(unseen),
            "dense": wilson(sum(r["hit"]["dense"] for r in unseen), len(unseen)),
            "hybrid": wilson(sum(r["hit"]["hybrid"] for r in unseen), len(unseen)),
            "dense_vs_hybrid": mcnemar([r["hit"]["dense"] for r in unseen], [r["hit"]["hybrid"] for r in unseen])},
        "diff_document_cluster_ci": cluster_boot(list(by_doc.values()), diff, rng),
    }
    if any(r["section"] for r in t):
        out["sensitivity"]["section_label"] = {
            "n_labelled_sec": sum(r["labelled_sec"] for r in t),
            "dense": wilson(sum(r["hit_sec"]["dense"] for r in t), len(t)),
            "hybrid": wilson(sum(r["hit_sec"]["hybrid"] for r in t), len(t)),
            "dense_vs_hybrid": mcnemar([r["hit_sec"]["dense"] for r in t], [r["hit_sec"]["hybrid"] for r in t])}
    if "heldout" in recs and "heldout2" in recs:
        pooled = recs["heldout"] + recs["heldout2"]
        out["pooled_heldout_descriptive"] = {m: wilson(sum(r["hit"][m] for r in pooled), len(pooled)) for m in all_modes}

    # ---- end to end (only when the run files exist)
    stem = Path(FILES[target]).stem
    final = {lab_: load_run(f"{stem}_dense_lex_online_{lab_}") for lab_ in ("run1", "run2", "run3")}
    first = load_run(f"{stem}_hybrid_online_run1")
    e2e = {}
    for lab_, rows in final.items():
        if rows:
            e2e[f"final_{lab_}"] = run_summary(rows)
    if first:
        e2e["first_design_run1"] = run_summary(first)
    full = load_run(f"{stem}_dense_online_k{len(ret.chunks)}")    # Amendment A1.5: every passage in the prompt
    if full:
        e2e["full_corpus_run1"] = run_summary(full)
    runs = [rows for rows in final.values() if rows]
    if len(runs) > 1:
        acc = [100.0 * sum(r["ok"] for r in rows) / len(rows) for rows in runs]
        same = sum(len({rows[i]["ok"] for rows in runs}) == 1 for i in range(len(runs[0])))
        assert all([r["question"] for r in rows] == [r["question"] for r in runs[0]] for rows in runs)
        e2e["variation"] = {"runs": len(runs), "accuracy_pct": [round(a, 1) for a in acc],
                            "accuracy_min": round(min(acc), 1), "accuracy_max": round(max(acc), 1),
                            "questions_same_in_all_runs": same, "questions_differing": len(runs[0]) - same,
                            "n": len(runs[0])}
    if final["run1"] and first:
        f1 = final["run1"]
        assert [r["question"] for r in f1] == [r["question"] for r in first]
        ans_idx = [i for i, r in enumerate(f1) if not r["oos"]]
        e2e["final_vs_first"] = {
            "answer_correct_all": mcnemar([r["ok"] for r in f1], [r["ok"] for r in first]),
            "answer_correct_answerable": mcnemar([f1[i]["ok"] for i in ans_idx], [first[i]["ok"] for i in ans_idx]),
            # a_only = escalated by the first design only
            "answerable_escalated": mcnemar([first[i]["h"] in ("declined", "threshold") for i in ans_idx],
                                            [f1[i]["h"] in ("declined", "threshold") for i in ans_idx]),
        }
    if final["run1"] and full:
        f1 = final["run1"]
        assert [r["question"] for r in f1] == [r["question"] for r in full]
        ans_idx = [i for i, r in enumerate(f1) if not r["oos"]]
        e2e["full_vs_final"] = {   # a_only = correct with the full corpus only
            "answer_correct_all": mcnemar([r["ok"] for r in full], [r["ok"] for r in f1]),
            "answer_correct_answerable": mcnemar([full[i]["ok"] for i in ans_idx], [f1[i]["ok"] for i in ans_idx]),
        }
    out["end_to_end"] = e2e

    args.out.mkdir(parents=True, exist_ok=True)
    strip = lambda r: {k: v for k, v in r.items() if not k.startswith("_")}   # noqa: E731
    (args.out / "heldout2_retrieval.json").write_text(
        json.dumps({s: [strip(r) for r in recs[s]] for s in sets}, indent=1), encoding="utf-8")
    (args.out / "heldout2_analysis.json").write_text(json.dumps(out, indent=1), encoding="utf-8")

    print(f"target={target}  n={out['retrieval'][target]['n']}  labelled={out['retrieval'][target]['n_labelled']}  "
          f"clusters={out['retrieval'][target]['n_clusters']}  cc alpha={alpha}")
    for m in all_modes:
        a = out["retrieval"][target]["aic"][m]
        print(f"  {m:<12} AiC {a['k']}/{a['n']} {a['pct']}% [{a['lo']}, {a['hi']}] cluster {a['cluster_ci']}  "
              f"Top-1 {out['retrieval'][target]['top1'][m]['pct']}%")
    for name, c in tests.items():
        print(f"  {name}: {c['a_only']} vs {c['b_only']}  p={c['p']:.4f}  Holm={c['p_holm']:.4f}")
    print(f"  dense - RRF = {out['confirmatory']['diff_dense_minus_hybrid_pts']} points, passage-cluster CI "
          f"{out['confirmatory']['diff_cluster_ci']}, document-cluster CI {out['sensitivity']['diff_document_cluster_ci']}")
    sm, uf = out["sensitivity"]["strict_matching"], out["sensitivity"]["unseen_facts"]
    print(f"  strict matching: dense {sm['dense']['k']}/{sm['dense']['n']} vs RRF {sm['hybrid']['k']}/{sm['hybrid']['n']}  "
          f"({sm['dense_vs_hybrid']['a_only']} vs {sm['dense_vs_hybrid']['b_only']}, p={sm['dense_vs_hybrid']['p']:.4f})")
    print(f"  unseen facts (n={uf['n']}): dense {uf['dense']['k'] if uf['dense'] else 0} vs RRF {uf['hybrid']['k'] if uf['hybrid'] else 0}  "
          f"({uf['dense_vs_hybrid']['a_only']} vs {uf['dense_vs_hybrid']['b_only']}, p={uf['dense_vs_hybrid']['p']:.4f})")
    for m in all_modes:
        d_, a_ = out["retrieval"][target]["doc"][m], out["retrieval"][target]["aic"][m]
        print(f"  {m:<12} Doc@k {d_['pct']}%  AiC@k {a_['pct']}%  strict {out['retrieval'][target]['aic_strict'][m]['pct']}%")
    for k, v in e2e.items():
        if "answer_accuracy" in v:
            a = v["answer_accuracy"]
            print(f"  {k}: accuracy {a['k']}/{a['n']} {a['pct']}% [{a['lo']}, {a['hi']}]  fallbacks {v['fallbacks']}")


if __name__ == "__main__":
    main()
