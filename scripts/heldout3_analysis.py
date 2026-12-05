"""
Analysis of held-out question set 3 (experiment E3), written and frozen BEFORE the questions were run.
The plan is evaluation/E3_PLAN.md. Retrieval only: no language model is called.

    .venv/bin/python scripts/heldout3_analysis.py                      # the test; writes results/heldout3_analysis.json
    .venv/bin/python scripts/heldout3_analysis.py --target heldout2 --out /tmp/x   # acceptance check on set 2

One confirmatory hypothesis
  H3  AiC@4 of three-way RRF (improved TF-IDF + BM25 + dense) is higher with eta = 1 than with eta = 60.
      Primary test: exact two-sided sign-flip test on the net difference per answer passage.
      Alongside: exact McNemar over questions. Decision rule as in the plan.
Secondary (reported whichever way they fall)
  S1  two-way RRF (BM25 + dense), eta = 5 against eta = 60: same two tests.
  S2  dense against three-way RRF at eta = 60 (replication of E2's H1): same two tests.
  S3  dense against three-way RRF at eta = 1, and against two-way RRF at eta = 5: difference in points with a
      passage-cluster bootstrap interval, and the discordant counts. No equivalence claim.
  S4  the whole grid of constants for both fusions, and the retrievers of the paper's Table I.
  S5  the final design (dense + BM25's best passage) against two-way RRF at eta = 5: discordant counts.

The constants 1 (three-way) and 5 (two-way) were fixed in the plan from the development sets; this script
recomputes that choice and stops if it differs.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import heldout2_analysis as fz  # noqa: E402  (frozen for E2; reused unchanged)
from heldout2_followup import ETAS, rrf_hit, sign_flip  # noqa: E402

fz.FILES["heldout3"] = "heldout3_questions.csv"
ETA3, ETA2, DEFAULT = 1, 5, 60          # fixed in the plan
SEED, ALPHA = 20261205, 0.05


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=fz.CODE, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).exists() else None


def contrast(recs, a, b):
    """a, b: per-question booleans. Question-level exact McNemar and passage-level exact sign-flip test."""
    nets = defaultdict(int)
    for r, x, y in zip(recs, a, b):
        nets[r["cluster"]] += int(x) - int(y)
    return {"a_hits": int(sum(a)), "b_hits": int(sum(b)), "n": len(recs),
            "diff_pts": round(100.0 * (sum(a) - sum(b)) / len(recs), 1),
            "mcnemar": fz.mcnemar(a, b), "sign_flip_passages": sign_flip(list(nets.values()))}


def decision(c):
    """The plan's rule for H3."""
    favours_a = c["a_hits"] > c["b_hits"]
    if favours_a and c["sign_flip_passages"]["p"] < ALPHA:
        return "supported"
    if favours_a and c["mcnemar"]["p"] < ALPHA:
        return "supported at the question level, inconclusive at the passage level"
    return "not supported"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="heldout3", choices=["heldout2", "heldout3"])
    ap.add_argument("--out", type=Path, default=fz.RES)
    args = ap.parse_args()
    ret = fz.get_retriever()
    assert ret._ensure_dense(), "embeddings unavailable"
    rng = np.random.default_rng(SEED)

    dev = [r for s in fz.DEV for r in fz.retrieval_records(s, ret)]
    for three, planned in ((True, ETA3), (False, ETA2)):       # the constants of the plan, recomputed from development data
        hits = {e: sum(rrf_hit(r, e, three) for r in dev) for e in ETAS}
        chosen = sorted((e for e in ETAS if hits[e] == max(hits.values())), key=lambda e: (abs(e - DEFAULT), e))[0]
        assert chosen == planned, f"development sets now choose eta={chosen}, the plan fixed {planned}"
    dev_cc = {a: sum(fz.cc_hits(r, a, ret.chunks)[0] for r in dev) for a in fz.ALPHAS}
    alpha = sorted((a for a in fz.ALPHAS if dev_cc[a] == max(dev_cc.values())), key=lambda a: (abs(a - 0.5), a))[0]

    recs = fz.retrieval_records(args.target, ret)
    for r in recs:
        fz.fill(r, "cc", fz.cc_order(r, alpha), ret.chunks)
    assert all(r["labelled"] for r in recs), "a question has no answer-bearing passage"
    by_cluster = defaultdict(list)
    for r in recs:
        by_cluster[r["cluster"]].append(r)
    clusters = list(by_cluster.values())

    hit = {"rrf3_eta1": [rrf_hit(r, ETA3, True) for r in recs], "rrf3_eta60": [rrf_hit(r, DEFAULT, True) for r in recs],
           "rrf2_eta5": [rrf_hit(r, ETA2, False) for r in recs], "rrf2_eta60": [rrf_hit(r, DEFAULT, False) for r in recs],
           "dense": [r["hit"]["dense"] for r in recs], "dense_lex": [r["hit"]["dense_lex"] for r in recs]}
    assert hit["rrf3_eta60"] == [r["hit"]["hybrid"] for r in recs], "three-way RRF path differs from the system's"
    assert hit["rrf2_eta60"] == [r["hit"]["rrf2"] for r in recs], "two-way RRF path differs from the frozen script's"

    def boot_diff(a, b):
        idx = {id(r): i for i, r in enumerate(recs)}
        stat = lambda rs: 100.0 * sum(int(a[idx[id(r)]]) - int(b[idx[id(r)]]) for r in rs) / len(rs)   # noqa: E731
        return fz.cluster_boot(clusters, stat, rng)

    h3 = contrast(recs, hit["rrf3_eta1"], hit["rrf3_eta60"])
    h3["decision"] = decision(h3)
    by_doc = defaultdict(int)
    for r, x, y in zip(recs, hit["rrf3_eta1"], hit["rrf3_eta60"]):
        by_doc[r["expected_source"]] += int(x) - int(y)
    h3["per_document_net"] = dict(sorted(by_doc.items()))

    s3 = {}
    for name, key in (("dense_vs_rrf3_eta1", "rrf3_eta1"), ("dense_vs_rrf2_eta5", "rrf2_eta5")):
        c = contrast(recs, hit["dense"], hit[key])
        c["cluster_ci"] = boot_diff(hit["dense"], hit[key])
        s3[name] = c

    modes = list(fz.MODES) + list(fz.EXPLORATORY)
    table = {}
    for m in modes:
        w = fz.wilson(sum(r["hit"][m] for r in recs), len(recs))
        w["cluster_ci"] = fz.cluster_boot(clusters, lambda rs, m=m: fz.rate(rs, m), rng)
        w["doc_at_k"] = fz.wilson(sum(r["doc"][m] for r in recs), len(recs))
        table[m] = w
    for key in ("rrf3_eta1", "rrf2_eta5"):
        w = fz.wilson(sum(hit[key]), len(recs))
        idx = {id(r): i for i, r in enumerate(recs)}
        w["cluster_ci"] = fz.cluster_boot(clusters, lambda rs, key=key: 100.0 * sum(hit[key][idx[id(r)]] for r in rs) / len(rs), rng)
        table[key] = w

    out = {
        "plan": "evaluation/E3_PLAN.md", "target": args.target, "n": len(recs), "n_clusters": len(clusters),
        "eta": {"three_way": ETA3, "two_way": ETA2, "default": DEFAULT}, "cc_alpha": alpha, "top_k": fz.TOP_K,
        "dataset_sha256": sha(fz.EVAL / fz.FILES[args.target]),
        "sections_sha256": sha(fz.EVAL / fz.FILES[args.target].replace("_questions", "_sections")),
        "script_sha256": sha(__file__), "code_commit": git("rev-parse", "HEAD"),
        "code_dirty": bool(git("status", "--porcelain", "--", "app", "scripts", "evaluate.py", "evaluation")),
        "H3_rrf3_eta1_vs_eta60": h3,
        "S1_rrf2_eta5_vs_eta60": contrast(recs, hit["rrf2_eta5"], hit["rrf2_eta60"]),
        "S2_dense_vs_rrf3_eta60": contrast(recs, hit["dense"], hit["rrf3_eta60"]),
        "S3": s3,
        "S4_grid": {"etas": ETAS,
                    "three_way": {str(e): int(sum(rrf_hit(r, e, True) for r in recs)) for e in ETAS},
                    "two_way": {str(e): int(sum(rrf_hit(r, e, False) for r in recs)) for e in ETAS}},
        "S4_retrievers": table,
        "S5_final_vs_rrf2_eta5": fz.mcnemar(hit["dense_lex"], hit["rrf2_eta5"]),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{args.target}_analysis.json".replace("heldout2_analysis", "heldout2_as_e3_check")).write_text(
        json.dumps(out, indent=1), encoding="utf-8")

    def line(name, c):
        return (f"{name}: {c['a_hits']} vs {c['b_hits']} of {c['n']}  ({c['diff_pts']:+.1f} pts)  McNemar {c['mcnemar']['a_only']} vs "
                f"{c['mcnemar']['b_only']} p={c['mcnemar']['p']:.5f}  sign-flip over passages p={c['sign_flip_passages']['p']:.5f} "
                f"({c['sign_flip_passages']['nonzero']} non-zero of {c['sign_flip_passages']['clusters']})")

    print(f"target={args.target}  n={len(recs)}  passages={len(clusters)}  commit={out['code_commit'][:7]} dirty={out['code_dirty']}")
    print(line("H3  three-way eta=1 vs eta=60", h3), "->", h3["decision"])
    print(line("S1  two-way  eta=5 vs eta=60", out["S1_rrf2_eta5_vs_eta60"]))
    print(line("S2  dense vs three-way eta=60", out["S2_dense_vs_rrf3_eta60"]))
    for k, c in s3.items():
        print(line(f"S3  {k}", c), "cluster CI", c["cluster_ci"])
    print("S4  three-way grid", out["S4_grid"]["three_way"], "| two-way grid", out["S4_grid"]["two_way"])
    print("S4  retrievers", {m: f"{w['k']}/{w['n']}" for m, w in table.items()})
    print("S5  final design vs two-way eta=5:", out["S5_final_vs_rrf2_eta5"])


if __name__ == "__main__":
    main()
