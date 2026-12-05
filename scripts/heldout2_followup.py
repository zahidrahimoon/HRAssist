"""
Follow-up analyses of held-out set 2. POST-HOC: written after the test, at the request of an
independent review of the manuscript. Nothing here was in the frozen plan (evaluation/E2_PLAN.md)
and nothing here replaces it. No language model is called; the frozen script's own functions
(scripts/heldout2_analysis.py) are reused so that the retrieval paths are identical.

    .venv/bin/python scripts/heldout2_followup.py        # writes results/heldout2_followup.json

What it adds
  units           The pre-specified test treats questions as independent. Questions cluster by answer
                  passage and by document, so the dense-minus-RRF difference is tested again with an
                  exact sign-flip test on the net difference of each passage, and of each document.
  doc_level       The same contrast at the document level: Doc@k and document Top-1 (exact McNemar).
  rrf_grid        Reciprocal rank fusion with its constant varied (the test fixed it at 60), for the
                  three-way and the two-way (BM25 + dense) fusion. The constant is chosen on the two
                  development sets, as the convex combination's weight was, then applied unchanged.
  section_label   How many question-retriever outcomes COULD have changed under the section-level label.
  wording         How far each question set shares words with the passages that answer it.
  context_size    How many passages the final design actually sent.
  pipeline_query  The pre-specified contrast with the query as the pipeline builds it (it adds search
                  terms to questions on sensitive topics).
  e2e_intervals   Passage-cluster bootstrap intervals for the two secondary end-to-end differences.
  pooled_units    How many distinct questions stand behind the calls pooled over the five runs.
"""
import itertools
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heldout2_analysis as fz  # noqa: E402  (the frozen analysis script)
from app.pipeline import SENSITIVE_QUERY_TERMS, contextualise, expand_roman_urdu  # noqa: E402
from app.trust import detect_sensitive  # noqa: E402

ETAS = [1, 2, 5, 10, 20, 40, 60, 100]
SEED, DRAWS = 20261205, 2000
STEM = "heldout2_questions"
RUNS = {"final_run1": f"{STEM}_dense_lex_online_run1", "final_run2": f"{STEM}_dense_lex_online_run2",
        "final_run3": f"{STEM}_dense_lex_online_run3", "first_design_run1": f"{STEM}_hybrid_online_run1",
        "full_corpus_run1": f"{STEM}_dense_online_k32"}


def sign_flip(nets):
    """Exact two-sided sign-flip test on per-cluster net differences (zeros carry no information)."""
    d = [int(x) for x in nets if x != 0]
    obs = abs(sum(d))
    total = hits = 0
    for signs in itertools.product((1, -1), repeat=len(d)):
        total += 1
        hits += abs(sum(s * x for s, x in zip(signs, d))) >= obs
    return {"net_differences": sorted((int(x) for x in nets), reverse=True), "sum": int(sum(nets)),
            "clusters": len(nets), "nonzero": len(d), "p": hits / total}


def rrf_order(rec, eta, three_way):
    lex, bm, dense = rec["_scores"]
    parts = (lex, bm, dense) if three_way else (bm, dense)
    return np.argsort(-sum(1.0 / (eta + fz.ranks_of(s)) for s in parts))


def rrf_hit(rec, eta, three_way):
    return bool(rec["_gold"] & set(rrf_order(rec, eta, three_way)[:fz.TOP_K].tolist()))


def tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) >= 4}


def main():
    ret = fz.get_retriever()
    assert ret._ensure_dense(), "embeddings unavailable"
    recs = {s: fz.retrieval_records(s, ret) for s in fz.FILES if (fz.EVAL / fz.FILES[s]).exists()}
    h2, out = recs["heldout2"], {"note": "Post-hoc, not in the frozen plan. See the docstring of scripts/heldout2_followup.py."}
    texts = [f"{c.heading}\n{c.text}".lower() for c in ret.chunks]

    # ---------------------------------------------------------------- units of analysis
    by_passage, by_doc = defaultdict(int), defaultdict(int)
    for r in h2:
        d = int(r["hit"]["dense"]) - int(r["hit"]["hybrid"])
        by_passage[r["cluster"]] += d
        by_doc[r["expected_source"]] += d
    out["units"] = {"passages": sign_flip(list(by_passage.values())), "documents": sign_flip(list(by_doc.values())),
                    "per_document_net": dict(sorted(by_doc.items()))}
    top = sorted(by_doc.values(), reverse=True)
    out["units"]["documents"]["top2_share_of_net"] = [int(sum(top[:2])), int(sum(top))]

    # ---------------------------------------------------------------- the contrast at the document level
    out["doc_level"] = {}
    for s in ("heldout", "heldout2"):
        out["doc_level"][s] = {
            "doc_at_k": fz.mcnemar([r["doc"]["dense"] for r in recs[s]], [r["doc"]["hybrid"] for r in recs[s]]),
            "doc_top1": fz.mcnemar([r["top1"]["dense"] for r in recs[s]], [r["top1"]["hybrid"] for r in recs[s]]),
            "top1_pct": {m: round(fz.rate(recs[s], m, "top1"), 1) for m in ("dense", "hybrid")}}

    # ---------------------------------------------------------------- RRF with its constant varied
    grid = {}
    for name, three in (("three_way", True), ("two_way", False)):
        hits = {s: {eta: sum(rrf_hit(r, eta, three) for r in recs[s]) for eta in ETAS} for s in recs}
        dev = {eta: sum(hits[s][eta] for s in fz.DEV) for eta in ETAS}
        best = max(dev.values())
        tuned = sorted((e for e in ETAS if dev[e] == best), key=lambda e: (abs(e - 60), e))[0]   # ties: nearest the default
        g = {"hits": {s: {str(e): hits[s][e] for e in ETAS} for s in recs}, "n": {s: len(recs[s]) for s in recs},
             "dev_hits": {str(e): dev[e] for e in ETAS}, "tuned_on_dev": tuned, "tied_on_dev": [e for e in ETAS if dev[e] == best]}
        for s in ("heldout", "heldout2"):
            dense = [r["hit"]["dense"] for r in recs[s]]
            g[f"{s}_tuned"] = fz.wilson(hits[s][tuned], len(recs[s]))
            g[f"{s}_dense_vs_tuned"] = fz.mcnemar(dense, [rrf_hit(r, tuned, three) for r in recs[s]])
            best_eta = max(ETAS, key=lambda e: (hits[s][e], -abs(e - 60)))
            g[f"{s}_best_in_grid"] = {"eta": best_eta, **fz.wilson(hits[s][best_eta], len(recs[s])),
                                      "dense_vs_best": fz.mcnemar(dense, [rrf_hit(r, best_eta, three) for r in recs[s]])}
        grid[name] = g
    assert grid["three_way"]["hits"]["heldout2"]["60"] == sum(r["hit"]["hybrid"] for r in h2)      # same path as the test
    assert grid["two_way"]["hits"]["heldout2"]["60"] == sum(r["hit"]["rrf2"] for r in h2)
    out["rrf_grid"] = {"etas": ETAS, **grid, "dense_hits": {s: sum(r["hit"]["dense"] for r in recs[s]) for s in recs}}

    # ---------------------------------------------------------------- section-level label: what could change
    could = [r for r in h2 if r["_gold"] - r["_gold_sec"]]       # a keyword-bearing passage outside the intended section
    dev = [r for s in fz.DEV for r in recs[s]]                   # the convex combination's weight, by the frozen script's rule
    dev_cc = {a: sum(fz.cc_hits(r, a, ret.chunks)[0] for r in dev) for a in fz.ALPHAS}
    alpha = sorted((a for a in fz.ALPHAS if dev_cc[a] == max(dev_cc.values())), key=lambda a: (abs(a - 0.5), a))[0]
    for r in h2:
        fz.fill(r, "cc", fz.cc_order(r, alpha), ret.chunks)
    modes = list(fz.MODES) + list(fz.EXPLORATORY)                # the nine retrievers of the paper's Table I
    out["section_label"] = {"questions_with_a_second_keyword_passage": len(could), "retrievers": len(modes),
                            "pairs_that_could_differ": len(could) * len(modes),
                            "pairs_that_differ": sum(r["hit"][m] != r["hit_sec"][m] for r in could for m in modes)}

    # ---------------------------------------------------------------- wording of the question sets
    out["wording"] = {}
    for s, rs in recs.items():
        lab = [r for r in rs if r["_gold"]]
        own_kw = sum(any(k in r["question"].lower() for k in r["keywords"]) for r in rs)
        share = [len(tokens(r["question"]) & set().union(*(tokens(texts[i]) for i in r["_gold"]))) / max(1, len(tokens(r["question"])))
                 for r in lab]
        out["wording"][s] = {"n": len(rs), "n_labelled": len(lab), "questions_containing_an_own_keyword": own_kw,
                             "mean_share_of_question_words_in_answer_passage_pct": round(100 * float(np.mean(share)), 1)}

    # ---------------------------------------------------------------- end-to-end files
    runs = {k: fz.load_run(tag) for k, tag in RUNS.items()}
    assert all(runs.values()), "all five run files are needed"
    f1 = runs["final_run1"]
    reached = [r for r in f1 if not r["oos"] and r["h"] in ("answered", "declined", "threshold", "fallback")]
    sizes = [len(r["context"].split(" || ")) for r in reached if r["used_llm"] == "True"]
    out["context_size"] = {"answerable_model_calls": len(sizes), "with_5_passages": sum(n == 5 for n in sizes),
                           "with_4_passages": sum(n == 4 for n in sizes), "other": sum(n not in (4, 5) for n in sizes)}

    # ---------------------------------------------------------------- the query as the pipeline builds it
    def pipeline_query(q):
        sens = detect_sensitive(q)
        return expand_roman_urdu(contextualise(f"{q} {SENSITIVE_QUERY_TERMS.get(sens, '')}".strip() if sens else q, []))

    items = {i["question"]: i for i in fz.load_dataset(fz.EVAL / fz.FILES["heldout2"]) if i["category"] != fz.OOS}
    pq = {}
    for r in h2:
        q = pipeline_query(r["question"])
        pq[r["question"]] = {m: bool(fz.answer_in_context(ret.retrieve(q, k=fz.TOP_K, mode=m).chunks, items[r["question"]]))
                             for m in ("dense", "hybrid")}
    changed = [{"question": r["question"], "mode": m, "as_written": r["hit"][m], "pipeline_query": pq[r["question"]][m]}
               for r in h2 for m in ("dense", "hybrid") if r["hit"][m] != pq[r["question"]][m]]
    out["pipeline_query"] = {"questions_whose_query_is_expanded": sum(pipeline_query(r["question"]) != r["question"] for r in h2),
                             "outcomes_changed": changed,
                             "dense_vs_hybrid": fz.mcnemar([pq[r["question"]]["dense"] for r in h2],
                                                           [pq[r["question"]]["hybrid"] for r in h2])}

    # ---------------------------------------------------------------- intervals for the secondary differences
    cluster_of = {r["question"]: r["cluster"] for r in h2}
    rng = np.random.default_rng(SEED)

    def paired_interval(a_rows, b_rows):
        groups = defaultdict(list)
        for i, (a, b) in enumerate(zip(a_rows, b_rows)):
            groups[cluster_of.get(a["question"], f"oos{i}")].append(int(a["ok"]) - int(b["ok"]))
        cl = list(groups.values())
        draws = []
        for _ in range(DRAWS):
            pick = rng.integers(0, len(cl), len(cl))
            d = [x for i in pick for x in cl[i]]
            draws.append(100.0 * sum(d) / len(d))
        lo, hi = np.percentile(draws, [2.5, 97.5])
        return {"diff_pts": round(100.0 * sum(int(a["ok"]) - int(b["ok"]) for a, b in zip(a_rows, b_rows)) / len(a_rows), 1),
                "cluster_ci": [round(float(lo), 1), round(float(hi), 1)], "clusters": len(cl)}

    out["e2e_intervals"] = {"full_minus_final": paired_interval(runs["full_corpus_run1"], f1),
                            "final_minus_first": paired_interval(f1, runs["first_design_run1"])}

    # ---------------------------------------------------------------- distinct questions behind the pooled calls
    def reached_model(r):
        return not r["oos"] and r["h"] in ("answered", "declined", "threshold", "fallback")

    q_in = {r["question"] for rows in runs.values() for r in rows if reached_model(r) and r["aic"]}
    q_out = {r["question"] for rows in runs.values() for r in rows if reached_model(r) and not r["aic"]}
    out["pooled_units"] = {"distinct_questions_with_passage": len(q_in), "distinct_questions_without_passage": len(q_out),
                           "upper_bound_declined_with_passage_pct": round(100 * (1 - 0.05 ** (1 / len(q_in))), 1),
                           "test_run_with_passage": sum(reached_model(r) and r["aic"] for r in f1),
                           "test_run_upper_bound_pct": round(100 * (1 - 0.05 ** (1 / sum(reached_model(r) and r["aic"] for r in f1))), 1)}

    (fz.RES / "heldout2_followup.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    u, g = out["units"], out["rrf_grid"]
    print(f"sign-flip: passages p={u['passages']['p']:.4f} ({u['passages']['nonzero']} non-zero of {u['passages']['clusters']}); "
          f"documents p={u['documents']['p']:.4f}  nets {u['per_document_net']}")
    for s in ("heldout", "heldout2"):
        d = out["doc_level"][s]
        print(f"{s}: Doc@k {d['doc_at_k']['a_only']} vs {d['doc_at_k']['b_only']} p={d['doc_at_k']['p']:.4f}; "
              f"Top-1 {d['doc_top1']['a_only']} vs {d['doc_top1']['b_only']} p={d['doc_top1']['p']:.4f} {d['top1_pct']}")
    for name in ("three_way", "two_way"):
        x = g[name]
        print(f"RRF {name}: dev hits {x['dev_hits']} -> eta {x['tuned_on_dev']} (tied {x['tied_on_dev']})")
        for s in recs:
            print(f"   {s:10s} n={x['n'][s]:3d} dense={g['dense_hits'][s]:3d}  " + "  ".join(f"{e}:{x['hits'][s][str(e)]}" for e in ETAS))
        for s in ("heldout", "heldout2"):
            print(f"   {s}: tuned {x[f'{s}_tuned']['k']}/{x[f'{s}_tuned']['n']}  dense vs tuned {x[f'{s}_dense_vs_tuned']['a_only']}"
                  f" vs {x[f'{s}_dense_vs_tuned']['b_only']} p={x[f'{s}_dense_vs_tuned']['p']:.4f};  best in grid eta="
                  f"{x[f'{s}_best_in_grid']['eta']} {x[f'{s}_best_in_grid']['k']}/{x[f'{s}_best_in_grid']['n']}")
    print("section label:", out["section_label"])
    print("wording:", json.dumps(out["wording"]))
    print("context size:", out["context_size"])
    print("pipeline query:", out["pipeline_query"]["questions_whose_query_is_expanded"], "expanded;",
          out["pipeline_query"]["outcomes_changed"], out["pipeline_query"]["dense_vs_hybrid"])
    print("e2e intervals:", out["e2e_intervals"])
    print("pooled units:", out["pooled_units"])


if __name__ == "__main__":
    main()
