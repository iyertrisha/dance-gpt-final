# Research submission readiness audit

## Verdict

As of 2026-10-27, DanceGPT is a working research prototype with a defensible
curriculum-gating architecture, but it is **not yet ready for an empirical
paper submission**. The largest gap is evidence, not implementation: dataset
provenance, balanced coverage, gold labels, executed baselines/ablations,
human evaluation, and statistical analysis are missing.

This audit is venue-neutral and maps to the common requirements in:

- [NeurIPS Paper Checklist](https://neurips.cc/public/guides/PaperChecklist)
- [NeurIPS Code and Data Submission Guidelines](https://neurips.cc/public/guides/CodeSubmissionPolicy)
- [ACL Responsible NLP Research Checklist](https://aclrollingreview.org/responsibleNLPresearch/)
- [ACM Artifact Review and Badging](https://www.acm.org/publications/policies/artifact-review-and-badging-current)

The selected venue's current page limits, anonymity rules, mandatory forms,
format, and deadlines must be checked separately.

## What is already strong

- Hard ingestion rejection for non-canonical levels.
- Pre-retrieval LanceDB predicates rather than post-ranking tier penalties.
- Dense and lexical retrieval with RRF, followed by a cross-encoder.
- Explicit curriculum evidence grades and controlled adjacent-tier
  simplification.
- Post-generation supported/correct/curriculum-safe verifier with one retry.
- Runtime traces containing predicates, retrieved IDs/tiers, judge path,
  verifier result, and experiment configuration.
- Unit tests for hard tier boundaries, curriculum metadata, duplicate-text
  handling, answer verification, and research metrics.
- A text-free corpus audit and versioned provisional benchmark.

These features support a systems contribution. They do not, by themselves,
establish improved accuracy or safety relative to alternatives.

## Submission blockers

### 1. Dataset provenance and rights — critical

The live audit found:

- 539 chunks from 32 LanceDB document IDs;
- 0/539 populated `source` fields;
- 0/32 LanceDB document IDs linked to PostgreSQL;
- only two PostgreSQL document rows, both `ocr_done`;
- no recorded copyright/license or redistribution permission.

Consequences: a reviewer cannot trace evidence to a source, reproduce the
corpus, verify page citations, or assess whether data may legally be shared.

Required action: create a source register, verify rights, populate immutable
source IDs/checksums, re-ingest, and regenerate the audit. See
`docs/DATASET_CARD.md`.

### 2. Corpus imbalance and metadata quality — critical

Level counts are Preliminary 21, Junior 335, Intermediate 175, Senior 8.
Senior therefore represents 1.5% of the corpus. In addition, 66.8% of chunks
are labelled `General` or `QuestionPaper`, 68.6% lack subtopics, and 84/539
rows duplicate another normalized text.

Consequences: per-tier comparisons are underpowered, retrieval metrics can be
inflated by duplicates, and failures may reflect missing data rather than the
architecture. Claims should currently be limited to this corpus snapshot.

Required action: deduplicate at corpus construction, add source-aware grouping,
balance levels and topics, and report both raw and deduplicated statistics.

### 3. No approved gold evaluation set — critical

Existing tests use synthetic rows and four live smoke questions. They verify
contracts but do not measure research performance. The new 12-case benchmark
is intentionally marked `needs_sme_review`; the evaluator blocks
`--official` until all records are approved.

Required action: obtain blinded SME annotation, separate development and
held-out test cases, add passage relevance judgments for Recall@k/nDCG, and
publish the annotation protocol and agreement.

### 4. Baseline and ablation results absent — critical

`docs/ARCHITECTURE.md` compares DanceGPT conceptually with Lewis RAG, CRAG,
and BGE-M3. Those systems have not been run on this dataset, so they are
related work, not empirical baselines.

The repository now defines four executable implementation ablations: dense,
hybrid, hybrid+reranker, and full. They still need to be run on the frozen,
approved benchmark for multiple trials.

Required action: execute the matrix in `docs/EXPERIMENT_PROTOCOL.md`, preserve
raw result JSON, and report paired confidence intervals and significance tests.

### 5. Human evaluation absent — critical

The same class of hosted LLM participates in query rewriting, curriculum
judging, generation, and answer verification. An LLM cannot be the sole
arbiter of its own correctness.

Required action: two or more qualified, blinded raters; correctness,
grounding, curriculum fit, clarity, and refusal labels; adjudication and
inter-rater agreement.

### 6. Reproducibility package incomplete — major

- Python dependencies have lower bounds rather than a frozen environment.
- Local model revisions are not pinned.
- No one-command experiment orchestrator existed before this audit.
- Compute, token use, API cost, and per-query latency were not recorded.
- The corpus and hosted generator are not independently accessible.

The evaluator now records code revision, benchmark hash, model/config trace,
per-case latency, and results. A clean lock file, container or environment
specification, token/cost logging, anonymized artifact package, and archival
DOI remain.

### 7. Claims and documentation conflict — major

The README describes only Junior/Senior and hard-codes Llama 3.3, while the
application supports four tiers and the active Groq account uses a configurable
model. `docs/SYSTEM_DESIGN.md` still names DeepSeek, and
`docs/VERIFICATION_AGAINST_SYSTEM_DESIGN.md` describes a pre-RAG stub.
`docs/ARCHITECTURE.md` also contains stale downward-ceiling language.

Required action: treat `docs/ARCHITECTURE.md` as canonical, mark historical
documents as superseded, and report the exact model used for each experiment
from result artifacts rather than making a timeless model claim.

### 8. Licensing and archival release unresolved — major

The README's “Academic / project use — adjust as needed” is not a software
license. Dataset rights are also unknown. This prevents a clean open artifact
release and ACM Artifacts Available status.

Required author decision: choose a code license with the institution, document
third-party model/data licenses, keep restricted source material private, and
archive permitted artifacts in Zenodo/Figshare/OSF with a DOI.

## Work added by this audit

- `scripts/audit_research_dataset.py`: text-free corpus quality/provenance
  report and fingerprint.
- `research/artifacts/dataset_audit.json`: current audit result.
- `research/benchmarks/curriculum_boundary_v1.jsonl`: versioned provisional
  benchmark with explicit SME status.
- `research/configs/ablation_matrix.json`: machine-readable ablations.
- `scripts/evaluate_research.py`: benchmark validation, official-run guard,
  multi-trial/config execution, result traces, Wilson confidence intervals,
  latency, and strict safety checks.
- `ai/research_metrics.py` and tests.
- `docs/DATASET_CARD.md` and `docs/EXPERIMENT_PROTOCOL.md`.
- Configurable generation temperature/seed and full configuration recording in
  each RAG trace.
- `.github/workflows/research-checks.yml` and a frozen minimal test
  environment, enforcing compilation, tests, and benchmark-schema validation.

## Minimum path to submission

1. Choose the venue and copy its current submission checklist into the paper
   work plan.
2. Resolve corpus rights and provenance; re-ingest with source IDs.
3. Deduplicate and expand Preliminary/Senior coverage.
4. Have SMEs approve and enlarge development/test benchmarks.
5. Add passage relevance judgments and human-answer evaluation.
6. Freeze code, corpus, benchmark, environment, and model revisions.
7. Run all ablations for at least three trials.
8. Perform paired statistical analysis and error analysis.
9. Write limitations, ethics, data statement, compute/cost statement, and
   artifact availability statement.
10. Anonymize the repository/artifacts for review, then archive the permitted
    camera-ready package with a DOI.

Until steps 2–8 are complete, the defensible paper framing is “system design
and preliminary case study,” not “state-of-the-art” or a general proof of
improved educational correctness.
