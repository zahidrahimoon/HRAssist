"""
Post-hoc description of held-out question set 3. NOT part of the plan (evaluation/E3_PLAN.md): written after the
test was run, and it changes nothing in the test's decision, which scripts/heldout3_analysis.py made.

    .venv/bin/python scripts/heldout3_posthoc.py        # writes results/heldout3_posthoc.json

For the three planned contrasts it reports how the net difference is spread over the six policy documents and
the same exact sign-flip test with the document, not the passage, as the unit. It also reports what the
writer's section label could have changed, how many questions re-ask a fact of an earlier set, and how the
questions are worded. Retrieval is deterministic, so
the per-question outcomes are recomputed here and checked against the totals of the test's result file.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heldout2_analysis as fz  # noqa: E402  (frozen for E2; reused unchanged)
from heldout2_followup import rrf_order, sign_flip, tokens  # noqa: E402
from heldout3_analysis import DEFAULT, ETA2, ETA3  # noqa: E402  (frozen for E3; importing it registers the set)

CONTRASTS = {"H3": ("rrf3_eta1", "rrf3_eta60", "H3_rrf3_eta1_vs_eta60"),
             "S1": ("rrf2_eta5", "rrf2_eta60", "S1_rrf2_eta5_vs_eta60"),
             "S2": ("dense", "rrf3_eta60", "S2_dense_vs_rrf3_eta60")}


def main():
    ret = fz.get_retriever()
    assert ret._ensure_dense(), "embeddings unavailable"
    recs = fz.retrieval_records("heldout3", ret)
    test = json.loads((fz.RES / "heldout3_analysis.json").read_text(encoding="utf-8"))

    fused = {"rrf3_eta1": (ETA3, True), "rrf3_eta60": (DEFAULT, True), "rrf2_eta5": (ETA2, False), "rrf2_eta60": (DEFAULT, False)}
    top = {name: [set(rrf_order(r, eta, three)[:fz.TOP_K].tolist()) for r in recs] for name, (eta, three) in fused.items()}
    hit = {name: [bool(r["_gold"] & t) for r, t in zip(recs, top[name])] for name in fused}
    hit_sec = {name: [bool(r["_gold_sec"] & t) for r, t in zip(recs, top[name])] for name in fused}
    hit["dense"], hit_sec["dense"] = [r["hit"]["dense"] for r in recs], [r["hit_sec"]["dense"] for r in recs]

    out = {"note": "Post-hoc, not in the plan. See the docstring of scripts/heldout3_posthoc.py.", "n": len(recs)}
    for name, (a, b, key) in CONTRASTS.items():
        assert (sum(hit[a]), sum(hit[b])) == (test[key]["a_hits"], test[key]["b_hits"]), f"{name}: differs from the test's result file"
        by_doc = defaultdict(int)
        for r, x, y in zip(recs, hit[a], hit[b]):
            by_doc[r["expected_source"]] += int(x) - int(y)
        nets = dict(sorted(by_doc.items()))
        ordered = sorted(nets.values(), reverse=True)
        out[name] = {"per_document_net": nets, "documents": sign_flip(list(nets.values())),
                     "top2_share_of_net": [int(sum(ordered[:2])), int(sum(ordered))],
                     "documents_favouring_b": sum(v < 0 for v in nets.values())}
    assert out["H3"]["per_document_net"] == test["H3_rrf3_eta1_vs_eta60"]["per_document_net"]

    # the writer's section label: which outcomes it could change, and which it changes
    could = [i for i, r in enumerate(recs) if r["_gold"] - r["_gold_sec"]]     # a keyword-bearing passage outside the intended section
    out["section_label"] = {"questions_labelled_by_section": sum(r["labelled_sec"] for r in recs),
                            "questions_with_a_second_keyword_passage": len(could), "retrievers": len(hit),
                            "pairs_that_could_differ": len(could) * len(hit),
                            "pairs_that_differ": sum(hit[m][i] != hit_sec[m][i] for i in could for m in hit)}

    # clusters as the union of overlapping answer-passage sets (the frozen rule takes the lowest-index passage)
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x
    for r in recs:
        g = sorted(r["_gold"])
        for x in g[1:]:
            parent[find(x)] = find(g[0])
    merged = [find(min(r["_gold"])) for r in recs]
    nets = defaultdict(int)
    for c, x, y in zip(merged, hit["rrf3_eta1"], hit["rrf3_eta60"]):
        nets[c] += int(x) - int(y)
    out["H3_merged_clusters"] = {"clusters": len(set(merged)), **sign_flip(list(nets.values()))}

    # questions that re-ask a fact of an earlier set (the rule of the frozen E2 script, amendment A1.3)
    old_kw = defaultdict(set)
    for name in ("standard", "paraphrase", "heldout", "heldout2"):
        for r in fz.retrieval_records(name, ret):
            old_kw[r["expected_source"]].update(r["keywords"])
    seen = [any(k in o or o in k for k in r["keywords"] for o in old_kw[r["expected_source"]]) for r in recs]
    new_i = [i for i, s_ in enumerate(seen) if not s_]
    out["facts"] = {"n_seen": sum(seen), "n_unseen": len(new_i),
                    "H3_on_unseen": {"a_hits": sum(hit["rrf3_eta1"][i] for i in new_i), "b_hits": sum(hit["rrf3_eta60"][i] for i in new_i),
                                     **fz.mcnemar([hit["rrf3_eta1"][i] for i in new_i], [hit["rrf3_eta60"][i] for i in new_i])}}

    # wording, as computed for the other sets in scripts/heldout2_followup.py
    texts = [f"{c.heading}\n{c.text}".lower() for c in ret.chunks]
    share = [len(tokens(r["question"]) & set().union(*(tokens(texts[i]) for i in r["_gold"]))) / max(1, len(tokens(r["question"])))
             for r in recs]
    out["wording"] = {"n": len(recs),
                      "questions_containing_an_own_keyword": sum(any(k in r["question"].lower() for k in r["keywords"]) for r in recs),
                      "mean_share_of_question_words_in_answer_passage_pct": round(100 * float(np.mean(share)), 1)}

    (fz.RES / "heldout3_posthoc.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    for name in CONTRASTS:
        d = out[name]
        print(f"{name}: per document {d['per_document_net']}  sign-flip over documents p={d['documents']['p']:.4f}  "
              f"top two carry {d['top2_share_of_net'][0]} of {d['top2_share_of_net'][1]}  against: {d['documents_favouring_b']}")
    print("section label:", out["section_label"])
    print("facts:", out["facts"])
    print("H3, merged clusters:", {k: v for k, v in out["H3_merged_clusters"].items() if k != "net_differences"})
    print("wording:", out["wording"])


if __name__ == "__main__":
    main()
