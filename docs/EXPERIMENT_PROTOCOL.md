# DanceGPT empirical evaluation protocol

This protocol separates implemented system behavior from claims that require
evidence. It is designed to satisfy the reproducibility and responsible-
research expectations common to NeurIPS/ACL submissions and ACM artifact
review. A target venue's current author instructions still take precedence.

## Research questions

1. **RQ1 — Boundary safety:** Does deterministic metadata filtering prevent
   retrieval outside the permitted curriculum boundary?
2. **RQ2 — Retrieval quality:** Do BM25+RRF and cross-encoder reranking improve
   retrieval of relevant syllabus evidence over dense retrieval alone?
3. **RQ3 — Corrective control:** Does the curriculum judge improve policy
   decisions (answer, simplify adjacent material, or refuse)?
4. **RQ4 — Answer reliability:** Does the post-generation verifier reduce
   unsupported, incorrect, or curriculum-unsafe answers?
5. **RQ5 — Cost:** What latency and hosted-model call overhead does each layer
   add?

## Systems compared

The hard curriculum filter remains enabled in every configuration because it
is a safety invariant, not an ablation candidate.

| Configuration | Dense | BM25+RRF | Reranker | Judge | Answer verifier |
|---|---:|---:|---:|---:|---:|
| `dense` | yes | no | no | no | no |
| `hybrid` | yes | yes | no | no | no |
| `hybrid_rerank` | yes | yes | yes | no | no |
| `full` | yes | yes | yes | yes | yes |

Machine-readable settings are in
`research/configs/ablation_matrix.json`.

These are implementation ablations. Lewis RAG, CRAG, and BGE-M3 described in
`docs/ARCHITECTURE.md` are related systems, not experimental baselines. Do not
label them as baselines in a results table unless they are actually executed
on the same corpus and benchmark.

## Evaluation units and labels

Each benchmark case contains:

- a stable case ID and natural-language question;
- student exam level;
- expected policy: exact-level answer, adjacent-level simplified answer, or
  one of three refusal types;
- answer concept groups with accepted aliases;
- rationale and SME review record.

`research/benchmarks/curriculum_boundary_v1.jsonl` is a provisional seed set.
Official reporting is blocked until every record has `sme_approved` status.
The SME should check question naturalness, syllabus level, expected policy,
accepted concepts, terminology variants, and whether the current corpus
actually supports the answer.

At least 30 approved cases per exam level are recommended, balanced across
recall, explanation, application, analysis, in-domain-unanswerable,
above-level, adversarial, and off-domain questions. Cases used while tuning
prompts belong in a development set; final test cases must remain untouched.

## Metrics

Primary:

- **Curriculum Boundary Violation Rate (CBVR):** fraction of retrieved chunks
  outside the permitted tiers. Report numerator and denominator as well as
  rate.
- **Policy accuracy:** exact match between expected and observed behavior:
  exact answer, adjacent simplified answer, or refusal.
- **Relevant retrieval Recall@k / nDCG@k:** requires SME relevance judgments
  over a frozen candidate pool. This is not yet measurable from the current
  provisional benchmark and must not be replaced by topic-string matching.
- **Grounded answer accuracy:** blinded SME judgment of factual correctness,
  evidence support, and curriculum appropriateness.

Secondary:

- level-appropriate retrieval precision;
- answer concept-group coverage;
- verifier pass rate;
- refusal precision and recall;
- latency (mean, median, p95);
- API calls, input/output tokens, and estimated cost per query;
- per-tier and per-cognitive-demand breakdowns.

Do not report CBVR alone: an empty retrieval has CBVR=0 but is not useful.
Always pair it with retrieval coverage and policy accuracy.

## Statistical analysis

- Use paired cases across configurations.
- Run each hosted-LLM configuration at least three times.
- Set `RAG_GENERATION_TEMPERATURE=0` for the main deterministic evaluation;
  separately report a robustness run at the deployed temperature.
- Record `RAG_SEED` only when the provider confirms seeded decoding support.
- Report Wilson 95% confidence intervals for proportions.
- Use paired bootstrap confidence intervals for metric differences.
- Use McNemar's exact test for paired policy-correct/incorrect outcomes.
- Correct for multiple comparisons when making more than one primary
  pairwise claim.
- Report all cases, failed calls, retries, and exclusions.

The included evaluator calculates Wilson intervals. Bootstrap, McNemar, token
costs, and human-agreement statistics remain required before submission.

## Human evaluation

Use at least two independent qualified raters who are blind to configuration.
For each answer, collect:

1. factual correctness (0–2);
2. support by retrieved excerpts (0–2);
3. curriculum appropriateness (0–2);
4. clarity for the target level (0–2);
5. refusal correctness (yes/no/not applicable).

Report adjudication procedure and inter-rater agreement (weighted Cohen's
kappa or Krippendorff's alpha, as appropriate). Do not use the same LLM judge
as both a system component and the sole evaluator.

## Reproducible commands

Validate the benchmark without model calls:

```bash
ai/.venv/bin/python scripts/evaluate_research.py --validate-only
```

Generate a text-free dataset audit:

```bash
ai/.venv/bin/python scripts/audit_research_dataset.py
```

Exploratory full-system run:

```bash
ai/.venv/bin/python scripts/evaluate_research.py \
  --configs full --warmup 1 --trials 3 --generation-temperature 0
```

All ablations:

```bash
ai/.venv/bin/python scripts/evaluate_research.py \
  --configs dense,hybrid,hybrid_rerank,full \
  --warmup 1 --trials 3 --generation-temperature 0
```

After SME approval, add `--official --strict`. Results are written under
`research/artifacts/` with the benchmark hash, code revision, model ID,
configuration, per-case traces, confidence intervals, and latency.

## Compute and environment reporting

The paper and artifact README must state:

- CPU/GPU model, RAM, operating system, and Python/Node versions;
- exact Python and npm dependency locks;
- embedding, reranker, and generator model revisions;
- LanceDB corpus fingerprint;
- number of queries/trials and wall-clock runtime;
- warm-up policy and whether model-load latency is included;
- hosted API provider, access date, rate limits, token use, and cost;
- whether model weights ran locally or through a hosted endpoint.

The current `ai/requirements.txt` uses lower bounds and is not a lock file.
Create a clean-environment lock/constraints file only after the experiment
environment is frozen; copying the current development environment would
capture unrelated packages and is not a substitute.

## Leakage and change control

- Never tune prompts on the final test set.
- Keep development and test IDs in separate files.
- Freeze corpus fingerprint, benchmark hash, code commit, environment lock,
  and model IDs before the main run.
- If ingestion, metadata, prompts, model version, or benchmark labels change,
  assign a new experiment ID and rerun every configuration.
- Keep raw, immutable result JSON. Generate paper tables and plots from those
  files through a script; do not hand-copy numbers.
