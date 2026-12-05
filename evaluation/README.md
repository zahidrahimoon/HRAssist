# Question sets

Four sets of questions about the six policy documents in `knowledge_base/` (a fictional company).
Every file has the columns `question, expected_source_file, expected_keywords, category`.

- An **answerable** question names the policy document that answers it and one to three keywords
  (separated by `;`) copied verbatim from that document. A passage is *answer-bearing* when it comes
  from that document and contains every keyword; an answer is counted correct when it contains every
  keyword.
- An **out-of-scope** question has `expected_source_file = out_of_scope.md` and no keywords; the
  correct behaviour is to hand it to HR.

| File | Questions | Answerable / out of scope | Written by | Role |
|---|---|---|---|---|
| `test_questions.csv` (standard) | 55 | 50 / 5 | the authors | development |
| `paraphrase_questions.csv` (reworded) | 35 | 30 / 5 | the authors, worded to share few words with the policies | development |
| `heldout_questions.csv` (held-out 1) | 48 | 36 / 12 | an AI agent that saw only the policy documents | first test, frozen before its run |
| `heldout2_questions.csv` (held-out 2) | 144 | 120 / 24 | a fresh AI agent that saw only the policy documents | second test, analysis specified in advance |

Other files: `router_questions.csv` (personal requests labelled with the expected action),
`live_demo_questions.tsv` (questions for a live demonstration), `heldout2_sections.csv` (for held-out 2,
the numbered section of the document each answerable question targets, as recorded by its writer).

## Held-out set 2

- 20 answerable questions per policy document, plus 12 out-of-scope questions that sound like HR
  questions and 12 that are unrelated to HR.
- The analysis was written down before the questions existed: see [`E2_PLAN.md`](E2_PLAN.md).
- Frozen before any retriever or model was run on it. sha256:
  `44aed3926e1c7515c96e8fcb701989bc8e305ea26cfe42e6a3e67ffaea55154d`.
- Before delivering the file, its writer had two separate agents answer every question from the
  documents alone and then shortened 11 keywords and reworded 9 questions. Answer accuracy on this set
  is therefore measured with cleaner keywords than on held-out 1.
- 61 of the 120 answerable questions ask about a fact that no earlier set asks; 59 re-ask a fact in new
  words. No question repeats the text of an earlier question.
- Some keywords are deliberate word stems (`performance review`, `Contract`) and a few also occur
  elsewhere in the same document (`10 days`, `48 hours`); `heldout2_sections.csv` exists to check these.

## Checking and reproducing

```bash
python scripts/validate_questions.py evaluation/heldout2_questions.csv --per-document 20 --oos 24
python scripts/heldout2_analysis.py           # retrieval analysis (no language model); writes results/
python evaluate.py --retriever dense_lex --dataset evaluation/heldout2_questions.csv --run-label run1
```

The reported results on held-out set 2 come from the version tagged `e2-evaluated`. The greeting rule in
`app/intents.py` was changed after the test, so a run of the current code is a post-hoc run:
`scripts/heldout2_posthoc.py` compares one (run label `posthoc_greeting`) with the test run.

## Limits

The held-out questions were written by AI agents of the same model family as the answering model, not
by employees. The corpus is small (2,623 words, 32 passages) and fictional.
