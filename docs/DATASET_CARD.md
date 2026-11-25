# DanceGPT syllabus corpus — dataset card

## Status

This card describes the local LanceDB corpus fingerprinted as
`sha256:1a52676171dc532c6ec36574a682e7b54486d23b0d5f42f9f0afbe138e1c9d25`.
It is a **development corpus**, not a publication-ready dataset release.
Statistics come from `research/artifacts/dataset_audit.json`, generated on
2026-10-27 by `scripts/audit_research_dataset.py`.

## Intended use

- Retrieval and grounded question answering for Bharatanatyam Gandharva exam
  preparation.
- Evaluation of curriculum-boundary filtering across Preliminary, Junior,
  Intermediate, and Senior levels.
- Research on safe adjacent-level simplification within this syllabus.

It is not intended to certify dance knowledge, grade students, replace a
teacher, answer medical/legal questions, or serve as a general Bharatanatyam
knowledge base.

## Composition

- 539 embedded chunks from 32 LanceDB document identifiers.
- 1024-dimensional `BAAI/bge-m3` dense vectors.
- 500-character windows with 50-character overlap at ingestion.
- English and transliterated Sanskrit/Indian-language terminology; OCR may
  contain spelling and layout errors.
- Level distribution:
  - Preliminary: 21 chunks (3.9%)
  - Junior: 335 chunks (62.2%)
  - Intermediate: 175 chunks (32.5%)
  - Senior: 8 chunks (1.5%)
- 360 chunks (66.8%) have broad `General` or `QuestionPaper` topic labels.
- 370 chunks (68.6%) have no subtopic.
- Cognitive-demand labels are heuristic, not human annotations:
  `explanation=411`, `recall=112`, `analysis=9`, `application=6`,
  `advanced_interpretation=1`.

## Provenance and collection

The current index does not preserve sufficient provenance for publication:

- all 539 `source` fields are empty;
- none of the 32 LanceDB `doc_id` values matches the two rows currently in the
  PostgreSQL `documents` table;
- PostgreSQL contains two `ocr_done` documents and no linked indexed record;
- page numbers exist, but cannot be independently resolved to a named source
  without the missing source mapping.

Before release, the authors must create a document register containing source
title, creator/publisher, edition/date, acquisition URL or archive identifier,
license/permission, language, checksum, exam level, pages used, and the
LanceDB `doc_id`. Re-ingestion should populate `source` and restore PostgreSQL
foreign-key traceability.

## Preprocessing

1. PDF pages are rasterized.
2. Google Cloud Vision `document_text_detection` performs OCR.
3. Text is split into overlapping character windows.
4. Exam level, topic, subtopic, syllabus unit, difficulty, and heuristic
   cognitive demand are attached.
5. Chunks with non-canonical exam levels are rejected.
6. BGE-M3 produces normalized dense vectors.
7. LanceDB stores vectors and creates a text full-text index.

Exact commands are documented in `README.md`; implementation is in
`scripts/ocr_ingest.py`, `scripts/chunk_and_index.py`, and
`scripts/batch_ingest.py`.

## Quality findings

- 455 unique normalized texts among 539 rows.
- 84 exact-text duplicate rows in 84 duplicate groups.
- 12 duplicate groups cross exam-tier boundaries.
- Vector dimensions and canonical tier fields are complete.
- The runtime retrieval path removes duplicate text before generation, but
  corpus-level evaluation must still report both raw and deduplicated counts.
- Preliminary and especially Senior coverage are too small for balanced
  level-to-level claims.

## Privacy, cultural context, and risks

The corpus is educational rather than user-generated, but a formal scan for
personal names, contact details, handwritten identifiers, and copyrighted
material has not been recorded. Bharatanatyam concepts and transliterations
can vary by lineage, institution, language, and teacher; the corpus should not
be described as culturally exhaustive or universally authoritative.

Required before public release:

1. copyright and permission review for every source document;
2. PII and sensitive-content scan with recorded procedure;
3. review by a qualified Bharatanatyam/Gandharva subject-matter expert;
4. documented dispute/correction process for cultural or factual errors.

## Licensing and distribution

No dataset license has been selected, and source-document redistribution
rights are unverified. Therefore `data/uploads`, OCR outputs, and LanceDB files
must remain private and are intentionally ignored by Git.

Do not publish this corpus or claim it is an open dataset until rights are
verified. A paper can still release:

- the text-free audit report;
- the benchmark questions if independently authored and SME-approved;
- ingestion and evaluation code;
- document checksums and metadata when legally permissible.

## Splits and benchmark

The retrieval corpus has no train/dev/test split because no model is trained
on it. The separate benchmark at
`research/benchmarks/curriculum_boundary_v1.jsonl` is versioned and hashed,
but every case is currently marked `needs_sme_review`. It must not be reported
as a gold test set until review status becomes `sme_approved` with reviewer
identity (or anonymized reviewer code), date, and adjudication notes.

## Maintenance

Run after every ingestion or metadata change:

```bash
ai/.venv/bin/python scripts/audit_research_dataset.py
```

Treat a changed corpus fingerprint as a new dataset version. Keep benchmark
results paired with the exact fingerprint, code commit, model IDs, and
configuration that produced them.
