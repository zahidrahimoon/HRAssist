"""
Post-hoc check. NOT part of the frozen analysis of held-out set 2 (scripts/heldout2_analysis.py).

After the test the greeting rule was changed: a message that greets and then asks a question no
longer receives only the welcome text (commit "Treat a greeting followed by a question as a
question"). This script summarises one run of the frozen question set made after that change and
pairs it with the test run. The rule was changed with these questions in view, so nothing written
here is a test result; it only shows that the change does what it was meant to do and what else moved.

    .venv/bin/python scripts/heldout2_posthoc.py        # writes results/heldout2_posthoc.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from heldout2_analysis import RES, load_run, mcnemar, run_summary  # noqa: E402  (the frozen script's own functions)

STEM = "heldout2_questions"
TEST, POST = f"{STEM}_dense_lex_online_run1", f"{STEM}_dense_lex_online_posthoc_greeting"


def main():
    test, post = load_run(TEST), load_run(POST)
    assert test and post, "both run files are needed"
    assert [r["question"] for r in test] == [r["question"] for r in post]
    meta = json.loads((RES / f"summary_{POST}.json").read_text(encoding="utf-8"))
    changed = [{"id": i, "question": a["question"], "out_of_scope": a["oos"], "test": {"handling": a["h"], "correct": a["ok"]},
                "posthoc": {"handling": b["h"], "correct": b["ok"]}}
               for i, (a, b) in enumerate(zip(test, post), 1) if a["ok"] != b["ok"] or a["h"] != b["h"]]
    out = {
        "note": "Post-hoc: the greeting rule was changed after the test with these questions in view. Not a test result.",
        "code_commit": meta["code_commit"], "code_dirty": meta["code_dirty"], "dataset_sha256": meta["dataset_sha256"],
        "effort": meta["tokens"].get("effort"), "claude_timeout_s": meta["claude_timeout_s"],
        "posthoc": run_summary(post),
        # a_only: correct after the change and not in the test run; b_only: the reverse
        "posthoc_vs_test": mcnemar([r["ok"] for r in post], [r["ok"] for r in test]),
        "questions_whose_handling_or_outcome_changed": changed,
    }
    (RES / "heldout2_posthoc.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    s = out["posthoc"]
    print(f"post-hoc: accuracy {s['answer_accuracy']['k']}/{s['answer_accuracy']['n']} {s['answer_accuracy']['pct']}%  "
          f"handling of answerable questions {s['handling_answerable']}  fallbacks {s['fallbacks']}")
    print(f"vs test run: {out['posthoc_vs_test']['a_only']} gained, {out['posthoc_vs_test']['b_only']} lost; {len(changed)} questions changed")


if __name__ == "__main__":
    main()
