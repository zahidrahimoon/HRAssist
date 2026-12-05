"""
Passage-level retrieval ablation (no LLM calls).

A passage is answer-bearing when it comes from the expected file and contains every expected
keyword. Document-level Top-1 can be correct while the answer-bearing passage is missing from the
context the model receives; this script measures the latter ("answer in context", AiC@k).

Run once per embedding model (the model is read from the environment at import time):
  EMBEDDING_MODEL=BAAI/bge-small-en-v1.5 .venv/bin/python scripts/passage_ablation.py evaluation/x.csv ...
Appends nothing: writes results/passage_ablation_<model>.json in full.
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import EMBEDDING_MODEL, RESULTS_DIR  # noqa: E402
from app.embeddings import embed_texts  # noqa: E402
from app.retriever import RRF_K, get_retriever  # noqa: E402

KS = (3, 4, 6)


def load(path):
    rows = []
    for r in csv.DictReader(open(path, encoding="utf-8")):
        kws = [k.strip().lower() for k in r["expected_keywords"].split(";") if k.strip()]
        rows.append({"q": r["question"], "src": r["expected_source_file"], "kws": kws,
                     "oos": r["expected_source_file"] in ("out_of_scope.md", "none", "")})
    return rows


def ranks_of(scores):
    r = np.empty(len(scores), dtype=int)
    r[np.argsort(-scores)] = np.arange(1, len(scores) + 1)
    return r


def main(paths):
    ret = get_retriever()
    assert ret._ensure_dense(), "embeddings unavailable"
    chunks = ret.chunks
    texts = [f"{c.heading}\n{c.text}".lower() for c in chunks]
    out = {"embedding_model": EMBEDDING_MODEL, "n_chunks": len(chunks), "datasets": {}}
    for path in paths:
        items = load(path)
        name = Path(path).stem
        qv = embed_texts([i["q"] for i in items], "RETRIEVAL_QUERY")
        per_mode = {m: {k: 0 for k in KS} for m in ("baseline", "tfidf", "bm25", "dense", "hybrid", "hybrid_dense2")}
        n_ans, unlabelable, sem_in, sem_oos = 0, [], [], []
        for item, q in zip(items, qv):
            dense = ret.doc_embeddings @ q
            (sem_oos if item["oos"] else sem_in).append(float(dense.max()))
            if item["oos"]:
                continue
            gold = {i for i, c in enumerate(chunks)
                    if c.source == item["src"] and all(k in texts[i] for k in item["kws"])}
            if not gold:
                unlabelable.append(item["q"])
                continue
            n_ans += 1
            from sklearn.metrics.pairwise import cosine_similarity
            lex = cosine_similarity(ret.vectorizer.transform([item["q"]]), ret.tfidf_matrix).flatten()
            base = cosine_similarity(ret.baseline_vectorizer.transform([item["q"]]), ret.baseline_matrix).flatten()
            bm = ret.bm25.scores(item["q"])
            fused = sum(1.0 / (RRF_K + ranks_of(s)) for s in (lex, bm, dense))
            fused2 = sum(1.0 / (RRF_K + ranks_of(s)) for s in (lex, bm)) + 2.0 / (RRF_K + ranks_of(dense))
            for m, s in (("baseline", base), ("tfidf", lex), ("bm25", bm), ("dense", dense),
                         ("hybrid", fused), ("hybrid_dense2", fused2)):
                order = list(np.argsort(-s))
                for k in KS:
                    per_mode[m][k] += bool(gold & set(order[:k]))
        out["datasets"][name] = {
            "n_answerable_labelled": n_ans, "unlabelable": unlabelable,
            "aic_pct": {m: {str(k): round(100 * v / n_ans, 1) for k, v in d.items()} for m, d in per_mode.items()},
            "aic_hits": {m: {str(k): v for k, v in d.items()} for m, d in per_mode.items()},
            "sem_in_min": round(min(sem_in), 4), "sem_oos_max": round(max(sem_oos), 4) if sem_oos else None,
        }
    dest = RESULTS_DIR / f"passage_ablation_{EMBEDDING_MODEL.replace('/', '_')}.json"
    dest.write_text(json.dumps(out, indent=1))
    print(json.dumps({d: v["aic_pct"] | {"n": v["n_answerable_labelled"], "unlab": len(v["unlabelable"]),
                                          "in_min": v["sem_in_min"], "oos_max": v["sem_oos_max"]}
                      for d, v in out["datasets"].items()}, indent=0))


if __name__ == "__main__":
    main(sys.argv[1:])
