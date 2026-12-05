# Analysis plan for held-out question set 2 (experiment E2)

This is the plan as it stood when the question set was frozen, copied verbatim from the project's
experiment plan (sha256 of that file at the freeze: `a727759a687978ec144b4abcc4a3fd8031ec432481c9f105edddbe0480095d33`).

- The plan was written on 2026-12-05 **before the question set existed**.
- Amendment A1 was added after an independent review of the manuscript, before the question file was opened.
- Amendment A2 was added after the question writer delivered its file and report, before any retriever or
  model was run on the questions.
- Freeze: `heldout2_questions.csv` sha256 `44aed3926e1c7515c96e8fcb701989bc8e305ea26cfe42e6a3e67ffaea55154d`,
  `heldout2_sections.csv` sha256 `caf5c42787b0a4cdce6ba0fd6f2eba9305546e620617020574c645bb274716c8`,
  analysis script `scripts/heldout2_analysis.py` sha256 `90740a064b0ea20e9b5b608878fe86a25fe8e16f39c7b2a27d3c9976de67729f`.
- No external registry was used: this file and the hashes are the record.
- The text refers to a few internal project files (a decisions log, a review report, an earlier statistics
  script) that are not part of this repository.

## E2 — Second held-out test (pre-registered 2026-12-05)

Written before the question set was generated and before any system was run on it. Nothing in this
section may change after the freeze; any deviation goes to `16_RESULTS/RESULTS_LOG.md` (Deviations).

```text
Objective:
  (a) Test, with adequate power, the retrieval difference that the first held-out set (36 answerable
      questions) left inconclusive: dense retrieval vs three-way reciprocal rank fusion (RRF).
  (b) Give the FINAL system configuration a clean test on questions it has never seen (its only
      held-out number so far is post-hoc, because it was tuned after seeing held-out set 1).
  (c) Measure run-to-run variation of the end-to-end results (so far each configuration ran once).

Hypotheses (confirmatory family, Holm-corrected, alpha = 0.05, two-sided):
  H1: AiC@4 is higher for dense retrieval than for three-way RRF (TF-IDF + BM25 + dense, k_RRF = 60).
  H2: AiC@4 is higher for dense retrieval than for the original TF-IDF retriever.
  Test: exact McNemar (two-sided binomial test on discordant pairs), paired by question.
  What would count against them: a Holm-adjusted p >= 0.05, or more questions favouring the other
  retriever. Either outcome is reported; the paper's claim is then limited to what held-out set 2 shows.

Dataset (+ version, licence, split):
  evaluation/heldout2_questions.csv, columns as in heldout_questions.csv.
  144 questions: 120 answerable (20 per policy document, 6 documents) and 24 out of scope
  (12 that sound like HR questions the documents do not answer, 12 unrelated to HR).
  Writer: a separate AI agent with a fresh context that is given ONLY the six policy documents (copied
  to an isolated folder); it does not see the code, the other question sets, the paper or any result.
  Instructions to the writer: everyday wording, not the policy's terms; one fact per question; a
  different fact for each question where the document allows; expected keywords are short strings
  copied verbatim from one bullet or paragraph of the source document.
  Licence: written for this project (fictional company); released with the code.

Preprocessing / validation BEFORE the freeze (no retriever or model is run on the questions):
  1. Format check (columns, category values, counts per document).
  2. Every expected keyword must occur verbatim (case-insensitive) in its expected source document.
     Rows that fail go back to the writer agent to correct; nobody else edits a question or a label.
  3. A question whose normalised text (lower case, punctuation and spaces collapsed) equals a question
     in the standard, reworded or first held-out set is removed; the count is reported.
  Then the file is frozen: sha256 recorded in DECISIONS_LOG, file committed, no edits afterwards.

Baselines (and why they are the right ones):
  Original TF-IDF (the first version's retriever; the weak baseline), improved TF-IDF, BM25,
  three-way RRF (the first design, a common default), dense only, and the final configuration
  (dense top-4 plus BM25's best passage when dense missed it).

Independent variable: retriever.  Dependent variable: AiC@4 per question (binary).
Controlled: corpus, chunking, k = 4, embedding model (BAAI/bge-small-en-v1.5), question set.

Metrics (and why):
  AiC@4 (answer passage in context): share of answerable questions for which at least one of the
  passages given to the model comes from the expected document and contains every expected keyword.
  Computed without the scope threshold, exactly as in 16_RESULTS/analysis/stats.py for set 1 (all
  answerable questions in the denominator; questions with no answer-bearing passage anywhere in the
  corpus count as misses for every retriever, and their number is reported). It is model-free.
  Document-level Top-1 is reported beside it for contrast.

Statistical analysis:
  - AiC@4 per retriever with 95% Wilson intervals, and with a cluster bootstrap that resamples whole
    answer passages (2,000 draws, fixed seed 20261205, percentile interval), because several questions
    target the same passage. The paired difference dense - RRF gets the same cluster bootstrap.
  - H1, H2: exact McNemar, Holm over the two.
  - Per-document breakdown of the dense - RRF difference (does one document carry it?).
  - Sensitivity: the same comparison restricted to questions that have an answer-bearing passage.
  - Held-out sets 1 and 2 pooled: descriptive only, no test (set 1 has already been looked at).
  Power (simulation, 4,000 draws, exact McNemar): if the discordant rates of set 1 (7/36 dense-only,
  2/36 RRF-only) are the true rates, 120 questions give power 0.85 at alpha 0.05 and 0.76 at 0.025
  (the Holm threshold for the smaller p). Set 1 itself had power 0.26. If the true effect is half as
  large, power at 120 questions is only about 0.26, so a null result would be inconclusive, and the
  paper would say so.

SECONDARY (end to end, with the language model; reported with intervals, labelled secondary):
  Final configuration: retriever dense_lex, k = 4, MIN_SEMANTIC_SCORE 0.45, prompt v2, router and code
  at the commit recorded at freeze time, model alias "sonnet" (resolved id recorded per call), effort
  medium, CLAUDE_TIMEOUT_S 150. THREE runs on set 2: run 1 is the test; runs 2 and 3 only measure
  run-to-run variation (range and per-question agreement).
  First design end to end: retriever hybrid (three-way RRF), everything else identical, ONE run.
  Outcomes per run: answer accuracy (keyword rule of evaluate.py), answerable questions escalated,
  out-of-scope questions escalated, answers passing the figure check, AiC in the pipeline, each with
  a 95% Wilson interval. Paired comparison final (run 1) vs first design on answer correctness and on
  escalation of answerable questions: exact McNemar, reported as secondary.
  Failure attribution (the paper's diagnostic): answerable questions that reached retrieval are
  cross-tabulated by answer passage in context (yes / no) and outcome (correct / declined / other).
  Router: number of answerable policy questions the rule-based router took over.
  Model-call failures: a call that fails and falls back to the raw passage counts as INCORRECT in
  every set-2 analysis and is reported. A run with fallbacks on more than 5% of questions is
  discarded, kept under results/_integrity/, and re-run once.

EXPLORATORY (retrieval only, labelled exploratory in table and text; no confirmatory claim):
  - RRF over BM25 + dense (one lexical, one dense vote) and three-way RRF with the dense ranking
    counted twice: do the two lexical rankings outvote the dense one?
  - Convex combination of min-max-normalised BM25 and dense scores, alpha * dense + (1 - alpha) * BM25,
    alpha tuned on the two DEVELOPMENT sets only (grid 0.0, 0.1, ..., 1.0; maximise total AiC@4 hits
    over standard + reworded; ties broken by the alpha closest to 0.5, then the smaller alpha), then
    applied unchanged to held-out sets 1 and 2.

Setup / hardware / software: the project's laptop CPU; Python 3.12 venv of 17_CODE/hrassist;
  versions recorded in the result summaries; retrieval analysis is deterministic.
Number of runs: retrieval analysis once; end to end as above (4 runs, about 110 model calls each).
Expected output files: results/heldout2_retrieval.json (per-question hits per retriever),
  results/evaluation_results_heldout2_questions_*_online*.csv and summary_*.json,
  results/stats.json (extended), all under 17_CODE/hrassist/results/.

Threats to validity (known before the run):
  - The writer is an AI agent of the same model family as the answering model; questions may be
    easier than real users' questions. Unchanged from set 1 and stated in the paper.
  - One small fictional corpus (32 passages): no claim beyond it.
  - Questions on the same passage are not independent: hence the passage-cluster bootstrap.
  - The final configuration was tuned on the development sets and on held-out set 1; set 2 is clean
    for it only if nothing is changed after the freeze, which is the rule above.

Reporting commitment: every E2 outcome is reported whatever its direction, next to the set-1 results,
  which stay in the paper.
```

---

## E2 — Amendment A1 (2026-12-05, before the freeze)

Added after an independent adversarial review of the current manuscript (14_REVIEWS/pre_e2_review.md)
and BEFORE the set-2 file was opened, validated or run: at this point only its existence is known.
Nothing above is removed; H1 and H2 and their tests are unchanged. All additions are descriptive,
sensitivity or secondary analyses and will be labelled as such.

```text
A1.1 Document-level recall at the SAME cutoff. Doc@k = share of answerable questions for which at
     least one passage given to the model comes from the expected document. Reported beside AiC@k for
     every retriever and set. Doc@k - AiC@k is the share of questions where the right document was
     reached but no answer-bearing passage was. Descriptive, no test. (The reviewer showed that the
     manuscript compared Top-1 document accuracy with AiC@4, i.e. two cutoffs at once.)

A1.2 Strict keyword matching (sensitivity for H1). AiC recomputed with whole-token matching: a keyword
     must not be directly preceded or followed by a letter or digit, so "20" no longer matches "200".

A1.3 Unseen-facts subset (sensitivity for H1). A set-2 question counts as re-asking an earlier fact when
     one of its keywords contains, or is contained in, a keyword of a standard, reworded or held-out-1
     question with the same expected document (case-insensitive). H1's comparison is repeated on the
     questions that do not; the size of the subset is reported.

A1.4 A second, coarser clustering for the paired difference dense - RRF: resampling whole policy
     documents (6 clusters), reported next to the passage-cluster interval.

A1.5 Full-corpus baseline (SECONDARY, end to end, ONE run): the model receives every passage of the
     corpus (dense order, TOP_K = number of passages), with the same prompt, scope threshold, router,
     model and effort as the final configuration. By construction no answer passage can be missing, so
     this run bounds what retrieval can cost and tests the manuscript's statement that a better prompt
     or model would not have fixed the remaining errors. Reported with the same outcomes and its
     tokens per call; paired with final run 1 on answer correctness (exact McNemar, secondary). It is a
     baseline the final system may lose to, and it is reported either way.

A1.6 Error accounting for final run 1: every incorrect question is assigned to exactly one category
     and the table must sum to the number of incorrect questions.
       answerable: taken over by the router | declined, answer passage not in context | declined,
       answer passage in context | answered, keyword missing, passage in context | answered, keyword
       missing, passage not in context | model call failed | greeting or sensitive-topic message
       out of scope: answered instead of escalated | greeting | sensitive-topic message | router

A1.7 Harness: evaluate.py also stores, for every question, the passages given to the model (source
     file and heading), so each AiC label can be audited from the result file.

A1.8 Runs after this amendment (all on the frozen file, at the frozen commit):
     retrieval analysis (once); final configuration x3; first design (RRF) x1; full corpus x1.
```

---

## E2 — Amendment A2 (2026-12-05, before the freeze)

Added after the question writer delivered its file and report, and BEFORE any retriever or model was run
on the questions. At this point the file had passed the label checks of scripts/validate_questions.py
(format, counts, every keyword verbatim in its source document, no duplicate of an earlier question);
no question or label was edited by anyone but the writer.

```text
A2.1 Disclosure of an unrequested step by the writer. Before delivering, the writer had two separate
     agents answer all 144 questions from the six documents alone (no keywords shown), and used their
     answers to find fragile keywords and ambiguous questions: it shortened 11 keywords and reworded 9
     questions. Consequences, to be stated in the paper: (a) set-2 keyword labels were checked against
     answers written by models of the answering model's family with the whole corpus in view, so set-2
     answer accuracy is less of a lower bound than set-1's, and cross-set comparisons of answer
     accuracy are not like-for-like; (b) this could favour the full-corpus baseline (A1.5) slightly.
     Retrieval measures (AiC, Doc@k) do not depend on any model answer and are unaffected except
     through the shorter keywords, which apply equally to every retriever.

A2.2 Section-level label (sensitivity for H1; validates the keyword proxy). The writer's generator
     records, for each answerable question, the numbered section of the document it targets; this is
     exported unchanged to evaluation/heldout2_sections.csv and frozen with the questions.
     AiC-section@k: among the passages given to the model there is one from the expected document
     whose heading is the intended section and which contains every keyword. Reported for every
     retriever on set 2; H1's comparison is repeated with it; the share of (question, retriever) pairs
     on which the keyword-only label and the section-level label agree is reported.
     Reason: the writer reported that some keywords recur elsewhere in the same document (for example
     "10 days", "48 hours"), so a keyword match alone does not always prove the right passage.

A2.3 The writer's own notes on weak labels (bare numbers, one-word keywords, near-miss out-of-scope
     questions) are kept with the dataset card; no row is dropped or changed because of them.
```
