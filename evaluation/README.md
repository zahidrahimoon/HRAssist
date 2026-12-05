# Question sets

Five sets of questions about the six policy documents in `knowledge_base/` (a fictional company).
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
| `heldout3_questions.csv` (held-out 3) | 120 | 120 / 0 | a third AI agent that saw only the policy documents | third test (retrieval only); its plan was published before the questions were written |

Other files: `router_questions.csv` (personal requests labelled with the expected action),
`live_demo_questions.tsv` (questions for a live demonstration), `heldout2_sections.csv` and `heldout3_sections.csv` (the numbered section of the document each answerable
question targets, as recorded by its writer), `heldout3_NOTES.md` (the writer's own list of weak labels in
held-out 3).

The writers of the three held-out sets were told to use everyday wording and not the policy's terms, and never
to put a keyword in the question. The sets therefore test questions worded differently from the documents.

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

## Held-out set 3

- 120 answerable questions, 20 per policy document, no out-of-scope questions: it is used for retrieval only.
- Its plan, [`E3_PLAN.md`](E3_PLAN.md), with one hypothesis and its decision rule, was committed and pushed
  before the questions were written.
- Four questions came out word for word the same as questions of held-out 2, written by a different agent. The
  validator caught them and the writer reworded them before the freeze; nobody else edited a question or a label.
- Frozen before any retriever was run on it. sha256 of `heldout3_questions.csv`:
  `a3c4af920f4b1158ede2fc707297f4d0958c367195d4e65df885002c8e9aaf45`; of `heldout3_sections.csv`:
  `d70b854ee92cbbcb2ba762531944780c41bb1adf9e2ac45fe6efa659c2b0ebf2`; of `scripts/heldout3_analysis.py`:
  `ec1fa462c260009c9d1fa5d0463582cb1ff18814a06e6649c52a86cc33a364c1`.
- The writer was told not to have any model answer its questions, and did not.
- Run once, at commit `9528b4e` (clean working tree), after the freeze had been pushed. Result: the hypothesis is
  supported by the plan's rule (107 vs 91 of 120; sign-flip test over answer passages p = 0.024). All secondary
  results are in `results/heldout3_analysis.json`; a post-hoc description (per document, wording, questions that
  re-ask a fact of an earlier set: 108 of 120) is in `results/heldout3_posthoc.json`.

## Checking and reproducing

```bash
python scripts/validate_questions.py evaluation/heldout2_questions.csv --per-document 20 --oos 24
python scripts/heldout2_analysis.py           # retrieval analysis (no language model); writes results/
python scripts/validate_questions.py evaluation/heldout3_questions.csv --per-document 20 --oos 0
python scripts/heldout3_analysis.py           # the third test (no language model); writes results/
python evaluate.py --retriever dense_lex --dataset evaluation/heldout2_questions.csv --run-label run1
```

The reported results on held-out set 2 come from the version tagged `e2-evaluated`. The greeting rule in
`app/intents.py` was changed after the test, so a run of the current code is a post-hoc run:
`scripts/heldout2_posthoc.py` compares one (run label `posthoc_greeting`) with the test run.

## Limits

The held-out questions were written by AI agents of the same model family as the answering model, not
by employees. The corpus is small (2,623 words, 32 passages) and fictional.
