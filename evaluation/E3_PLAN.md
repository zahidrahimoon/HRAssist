# Analysis plan for held-out question set 3 (experiment E3)

Copied verbatim from the project's experiment plan. This file was committed and pushed before the question set
existed; the repository history shows the order. The text refers to a few internal project files (a decisions
log, a results log) that are not part of this repository.

## E3 — Third held-out test: is the loss of rank fusion tied to its constant? (pre-registered 2026-12-05)

Written after experiment E2 and after a post-hoc grid on held-out set 2 (17_CODE/hrassist/scripts/heldout2_followup.py),
and BEFORE the question set below exists. This section is committed and pushed to the public code repository
(evaluation/E3_PLAN.md) before the questions are written, so that the order can be checked from outside.

```text
Why:
  E2's pre-specified test showed dense retrieval ahead of three-way RRF at RRF's default constant (60).
  A post-hoc grid on the same questions showed the difference vanishing when the constant is small
  (three-way: 89/120 at 60, 104/120 at 1; two-way BM25 + dense: 89/120 at 60, 107/120 at 5; dense 105/120).
  A post-hoc finding needs a test on questions that played no part in finding it.

Objective:
  Test on new questions whether a small RRF constant, chosen on the development sets, puts the answer
  passage in the top 4 more often than the default constant.

Fixed in advance, from development data only:
  eta = 1 for three-way RRF and eta = 5 for two-way RRF.
  Rule: the value in {1, 2, 5, 10, 20, 40, 60, 100} with the most hits on the standard and reworded
  development sets together; ties go to the value nearest 60.
  (Three-way: 76 development hits at 1, the unique maximum. Two-way: 77 at 1, 2 and 5; tie broken to 5.)

Hypothesis (confirmatory; the only one, so no multiplicity correction):
  H3: AiC@4 of three-way RRF (improved TF-IDF + BM25 + dense) is higher with eta = 1 than with eta = 60.
  Primary test: exact two-sided sign-flip test on the net difference per answer passage. The unit is the
  passage, because questions on one passage are not independent. alpha = 0.05.
  Reported alongside: exact McNemar over questions.
  Decision rule: H3 is called supported only if the passage-level p < 0.05 and the difference favours
  eta = 1. If only the question-level p is below 0.05, the result is reported as "supported at the question
  level, inconclusive at the passage level". Any other outcome is reported as not supported.
  Power: on held-out set 2, where the effect was found, the passage-level p was 0.040 and the question-level
  p 0.003. With 32 passages the passage-level test has limited power, so p >= 0.05 there will be read as
  inconclusive, not as evidence of no effect.

Secondary, pre-specified, reported whichever way they fall, no claim of confirmation:
  S1  two-way RRF (BM25 + dense): eta = 5 against eta = 60, same two tests.
  S2  replication of E2's H1: dense against three-way RRF at eta = 60, same two tests.
  S3  dense against three-way RRF at eta = 1, and dense against two-way RRF at eta = 5: difference in points
      with a passage-cluster bootstrap interval (2,000 draws, seed 20261205) and the discordant counts.
      No equivalence margin is set, so "no difference" will not be claimed; the interval is reported.
  S4  the whole grid (eight constants, both fusions) and the retrievers of the paper's Table I, descriptively.
  S5  the final design (dense + BM25's best passage) against two-way RRF at eta = 5: discordant counts only.

Dataset (+ version, licence, split):
  evaluation/heldout3_questions.csv: 120 answerable questions, 20 per policy document. No out-of-scope
  questions, because no language model is run. Same writer instructions as held-out set 2: a separate AI
  agent with a fresh context that is given ONLY the six policy documents; everyday wording, not the policy's
  terms; one fact per question, answered by one bullet or paragraph; a different fact for each question
  where the document allows; one to three keywords copied verbatim from that bullet or paragraph; the
  question must not contain its own keyword. The numbered section each question targets is recorded in
  evaluation/heldout3_sections.csv. The writer is told not to have any model answer its questions.
  The result therefore holds for questions worded differently from the policies, as in set 2.
  Licence: written for this project (fictional company); released with the code.

Validation BEFORE the freeze (no retriever is run on the questions):
  scripts/validate_questions.py: format, 20 per document, every keyword verbatim in its source document, no
  repeated question or keyword set, no question equal to one in an earlier set. Rows that fail go back to
  the writer; nobody else edits a question or a label.

Freeze:
  sha256 of both files and of scripts/heldout3_analysis.py recorded in DECISIONS_LOG and committed before
  the script is run on the questions. Beforehand the script is checked on held-out set 2, where it must
  reproduce the post-hoc figures (three-way 19 vs 4 questions; two-way 18 vs 0).

Code and runs:
  The retrieval code of commit 1d1235e (app/retriever.py and app/embeddings.py are unchanged since the E2
  freeze, commit 5786f9f). No language model. One run.

Reporting commitment:
  Every outcome above is reported whichever way it falls. What the paper says about the RRF constant is
  limited to what set 3 shows; the post-hoc grid on set 2 stays labelled post-hoc.

Threats to validity:
  One small fictional corpus (32 passages bound the number of independent units); questions written by an AI
  agent of the answering model's family and worded to avoid the policy's terms; eta was chosen on
  development questions written by the authors; the grid of constants was chosen after seeing set 2.
```

