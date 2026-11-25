# DanceGPT research artifacts

This directory contains text-free or author-created artifacts that can be
shared independently of the restricted syllabus source documents.

## Contents

- `benchmarks/curriculum_boundary_v1.jsonl` — provisional evaluation cases.
  Every record currently requires subject-matter-expert review.
- `configs/ablation_matrix.json` — dense, hybrid, reranked, and full system
  settings.
- `artifacts/dataset_audit.json` — generated corpus counts, completeness,
  quality gates, and fingerprint. It contains no chunk text.
- `artifacts/evaluation_*.json` — generated experiment results (after running
  the evaluator).

## Integrity rules

- Do not change benchmark labels after viewing final test results. Create a
  new version instead.
- Do not mark a record `sme_approved` without an actual independent review.
- Keep the corpus fingerprint and benchmark SHA-256 with every reported result.
- Preserve raw result JSON; generate paper tables from it.
- Do not add syllabus PDFs, OCR text, LanceDB files, keys, user data, or
  copyrighted source passages to an artifact package.

## Commands

```bash
# Validate cases without API/model calls
ai/.venv/bin/python scripts/evaluate_research.py --validate-only

# Refresh corpus statistics
ai/.venv/bin/python scripts/audit_research_dataset.py

# Exploratory run (unreviewed benchmark)
ai/.venv/bin/python scripts/evaluate_research.py --configs full --trials 1

# Official run is intentionally blocked until every case is SME-approved
ai/.venv/bin/python scripts/evaluate_research.py \
  --official --strict \
  --configs dense,hybrid,hybrid_rerank,full \
  --warmup 1 --trials 3
```

See `docs/EXPERIMENT_PROTOCOL.md`, `docs/DATASET_CARD.md`, and
`docs/RESEARCH_READINESS.md`.
