<!-- SUPERSEDED for citation by DanceGPT_IEEE_Revised.docx and DanceGPT_IEEE_Revised.md. This file reports the 28 October 2026 run only. -->

<!--
IEEE MANUSCRIPT DRAFT

This Markdown file contains the complete paper narrative and is structured for
transfer to the IEEE conference template. Markdown does not itself impose the
IEEE two-column layout. Replace every TODO(AUTHOR) item before submission.

Evidence policy:
- "Implemented" claims are backed by code/tests.
- "Measured" claims are backed by committed JSON artifacts.
- "Exploratory" results use an unreviewed 12-case benchmark and are not final.
- No missing experiment or human judgment is represented as completed.
-->

# Curriculum-Boundary-Aware Corrective Retrieval-Augmented Generation for Tiered Bharatanatyam Examination Tutoring

**TODO(AUTHOR): Author Name(s)**  
**TODO(AUTHOR): Department, Institution, City, Country**  
**TODO(AUTHOR): ORCID(s) and corresponding-author email**  

> **Draft status—Not submission-ready.** The corpus provenance and rights are
> unresolved, the benchmark awaits subject-matter-expert (SME) approval, and the
> reported end-to-end run is exploratory. This statement should be removed only
> after the requirements in Sec. XI and Appendix F are satisfied.

## Abstract

Retrieval-augmented generation (RAG) can ground educational assistants in a
closed syllabus, but conventional semantic retrieval does not guarantee that
the evidence belongs to a learner's curriculum level. This paper presents
DanceGPT, a curriculum-boundary-aware corrective RAG architecture for
Bharatanatyam Gandharva examination tutoring. The system assigns every indexed
chunk an exam tier, curriculum topic, subtopic, syllabus unit, and heuristic
cognitive-demand rank. A deterministic LanceDB predicate is applied before
dense and lexical retrieval, followed by reciprocal-rank fusion and a
cross-encoder reranker. A generative curriculum judge classifies evidence as
aligned, ambiguous, advanced, or irrelevant. Exact-tier retrieval is attempted
first; evidence from an adjacent tier is used only after explicit
simplification approval. A post-generation verifier checks support,
correctness, and curriculum safety and regenerates once before refusal.

A text-free audit of the current corpus identified 539 chunks from 32 document
identifiers. The corpus is materially imbalanced (335 Junior chunks versus
eight Senior chunks), contains 84 exact-text duplicate rows, has no populated
source-provenance fields, and has no document identifier linked to the current
PostgreSQL records. An exploratory 12-case run completed 10 cases, with 90.0%
policy accuracy (Wilson 95% CI: 59.6--98.2%) and no observed curriculum-boundary
violations (95% CI for the zero-violation rate: 72.2--100%). Two cases failed
because of provider connection errors, and all benchmark labels remain
unreviewed. Consequently, the results establish implementation feasibility and
surface data-quality constraints; they do not establish comparative
superiority or educational effectiveness.

**Index Terms—** retrieval-augmented generation, curriculum-aware retrieval,
educational technology, Bharatanatyam, corrective RAG, hybrid retrieval,
responsible NLP, evidence grounding.

---

## I. Introduction

Large language models can produce fluent educational explanations while
silently relying on parametric knowledge that is absent from, or more advanced
than, a student's syllabus. RAG addresses part of this problem by conditioning
generation on retrieved evidence [1]. However, semantic relevance and
curriculum appropriateness are distinct. A passage may answer a question and
still belong to a higher examination tier. Ranking such a passage lower is not
equivalent to excluding it, because approximate nearest-neighbor (ANN)
retrieval can still place it in the generation context.

This distinction is important in tiered examination systems. A Preliminary
student may ask a question whose complete treatment appears only in Junior or
Intermediate material. A safe tutor must decide whether to answer from
same-level evidence, provide an explicitly simplified adjacent-level
explanation, or refuse. It must not allow an unrestricted fallback to turn a
closed-syllabus tutor into a general-purpose model.

DanceGPT operationalizes this requirement as a curriculum-boundary contract.
The contract begins at ingestion, where chunks without a canonical exam tier
are rejected. At query time, the tier, topic hierarchy, and cognitive-demand
ceiling become database predicates executed before ANN and full-text-search
limits. Retrieval combines BGE-M3 dense vectors [3] with BM25 lexical search,
fuses rankings using reciprocal rank fusion (RRF) [4], and reranks candidates
with a cross-encoder. Inspired by corrective RAG [2], an LLM judge controls
re-retrieval, adjacent-level simplification, and refusal. The generated answer
passes a final evidence and curriculum verifier.

The contribution claimed by this draft is a **system design and preliminary
audit**, not state-of-the-art retrieval performance. Specifically, the paper:

1. defines deterministic curriculum-boundary rules for ingestion, retrieval,
   correction, generation, and verification;
2. implements a progressive exact-tier/topic to exact-tier to controlled-
   adjacent retrieval policy;
3. introduces Curriculum Boundary Violation Rate (CBVR) and policy-level
   evaluation for tier-aware retrieval;
4. provides a versioned benchmark schema, ablation configurations, traceable
   evaluation runner, dataset card, and text-free corpus audit; and
5. reports actual corpus statistics and a clearly labeled exploratory
   end-to-end run, including failures and confidence intervals.

The work does **not** claim that DanceGPT is the first educational RAG system,
that the current dataset is representative or redistributable, or that the
architecture improves learning outcomes. Those claims require a literature
review, legal clearance, approved benchmark, comparative experiments, and a
human study.

---

## II. Background and Related Work

### A. Retrieval-Augmented Generation

Lewis *et al.* introduced RAG as a combination of parametric sequence-to-
sequence generation and non-parametric dense retrieval from a Wikipedia index
[1]. Their formulation improves knowledge-intensive generation but does not
model curriculum tiers. DanceGPT similarly retrieves from a static corpus, but
does not jointly train a retriever and generator. It is an inference-time
composition of pretrained models.

### B. Corrective Retrieval

CRAG evaluates retrieved evidence and selects corrective actions when
retrieval is ambiguous or incorrect [2]. CRAG can use web search and
decompose--recompose operations. DanceGPT adopts the idea of an evidence
evaluator but deliberately keeps a closed corpus. Its corrective actions are
constrained by the student's curriculum tier: exact re-retrieval, controlled
adjacent-tier simplification, or refusal.

### C. Dense, Lexical, and Cross-Encoder Retrieval

BGE-M3 supports dense, sparse, and multi-vector retrieval in more than 100
languages and at multiple text granularities [3]. DanceGPT uses only its
1024-dimensional dense output; sparse retrieval is supplied separately by the
LanceDB full-text index. Dense and lexical ranks are combined through RRF,
whose score for document \(d\) is

\[
\operatorname{RRF}(d) =
\sum_{r \in \mathcal{R}}
\frac{1}{k + \operatorname{rank}_{r}(d)},
\tag{1}
\]

where \(\mathcal{R}\) is the set of ranked lists and \(k=60\) in the current
configuration [4]. A BGE cross-encoder then scores query--passage pairs. This
follows the general retrieve-then-rerank pattern represented by neural
cross-encoder work [5], while the local embedding interface is based on the
Sentence-Transformers ecosystem [6].

### D. Dataset and Model Documentation

Responsible publication requires more than executable code. Datasheets
document dataset motivation, composition, collection, preprocessing, and
rights [7], while model cards document intended use and limitations [8].
DanceGPT therefore treats missing source provenance, legal status, and level
coverage as research findings rather than hiding them behind aggregate system
metrics.

### E. LLM Evaluation Limitations

LLM-as-a-judge methods can be useful but inherit position, verbosity,
self-preference, and model-family biases [9]. DanceGPT currently uses an LLM
for rewriting, curriculum judgment, generation, and answer verification.
Accordingly, the same model family cannot serve as the sole final evaluator.
The final study requires blinded SME ratings and agreement analysis.

---

## III. Problem Formulation, Claims, and Objectives

### A. Curriculum Model

Let the ordered exam tiers be

\[
\mathcal{T} =
\{\text{Preliminary}=1,\ \text{Junior}=2,\ 
\text{Intermediate}=3,\ \text{Senior}=4\}.
\tag{2}
\]

Each chunk \(d\) has a tier \(\tau(d)\), topic \(h(d)\), subtopic, syllabus
unit, cognitive-demand rank \(\kappa(d)\), source identifier, and text. A
question \(q\) is rewritten into a short retrieval query and estimates
\(\hat{h}(q)\) and \(\hat{\kappa}(q)\). The cognitive gate never falls below
the explanatory rank:

\[
\kappa_{\max}(q) = \max(\hat{\kappa}(q), 2).
\tag{3}
\]

For student tier \(s\), strict topic-aware candidates are

\[
\mathcal{C}_{\text{topic}}(q,s) =
\{d \in \mathcal{D} :
\tau(d)=s \land \kappa(d)\leq\kappa_{\max}(q)
\land H(d,\hat{h}(q))\},
\tag{4}
\]

where \(H\) matches canonical topic, subtopic, parent unit, or sibling
subtopics in the hierarchy. If metadata is incomplete, the system drops only
the topic clause while retaining exact tier and cognitive demand:

\[
\mathcal{C}_{\text{exact}}(q,s) =
\{d \in \mathcal{D} :
\tau(d)=s \land \kappa(d)\leq\kappa_{\max}(q)\}.
\tag{5}
\]

The adjacent set is

\[
A(s)=\{t \in \mathcal{T}: |t-s|\leq 1\}.
\tag{6}
\]

Evidence from \(s+1\) is not accepted automatically. It may enter generation
only if exact-tier evidence remains unusable and the simplification judge
confirms both relevance and safe reduction to tier \(s\).

### B. Research Objectives

The consolidated objectives are:

- **O1—Ingestion integrity:** reject blank, General, unknown, or otherwise
  non-canonical exam levels before embedding.
- **O2—Pre-retrieval enforcement:** express tier, topic, and cognitive demand
  as database predicates before ANN/FTS limits.
- **O3—Hybrid recall:** combine semantic BGE-M3 retrieval and BM25 lexical
  retrieval using RRF.
- **O4—Precision:** apply a BGE cross-encoder to the fused candidate pool.
- **O5—Curriculum judgment:** grade evidence as ALIGNED, AMBIGUOUS, ADVANCED,
  or IRRELEVANT.
- **O6—Controlled correction:** re-retrieve without the topic clause when
  metadata is incomplete.
- **O7—Asymmetric fallback:** allow only adjacent tiers, with explicit
  simplification approval for above-level evidence.
- **O8—Contamination prevention:** prevent higher-tier evidence from being
  treated as aligned when at-level evidence exists.
- **O9—Tier-conditioned generation:** constrain vocabulary, depth, and
  repertoire to the student's exam level.
- **O10—Answer verification:** test support, factual consistency, and
  curriculum safety; regenerate once and then refuse.
- **O11—Measurability:** report CBVR, policy accuracy, retrieval precision,
  answer concept coverage, latency, failures, and confidence intervals.
- **O12—Reproducibility:** record code revision, model identifiers,
  hyperparameters, corpus fingerprint, benchmark hash, and raw case traces.
- **O13—Artifact responsibility:** document provenance, rights, privacy,
  intended use, and limitations before release.
- **O14—Human validation:** require independent SME approval and blinded answer
  evaluation before publication claims.

### C. Claim Boundary

The paper distinguishes four claim classes:

1. **Implemented claims** are supported by source code and unit tests.
2. **Measured claims** are supported by versioned JSON artifacts.
3. **Exploratory claims** use the provisional benchmark and cannot be treated
   as final evidence.
4. **Future claims** are hypotheses or planned experiments.

The complete claim registry appears in Appendix A.

---

## IV. Curriculum-Boundary Rules

The system rules are part of the method, not optional prompt advice.

- **R1—Canonical ingestion:** a chunk is indexed only if its exam level maps
  to one of the four tiers in (2).
- **R2—Hard prefilter:** every dense and lexical search receives its
  curriculum predicate before `.limit()`.
- **R3—Unknown student level:** a blank or General student profile cannot
  invoke retrieval.
- **R4—Canonical topics:** LLM-proposed topics are accepted only when they map
  to the committed curriculum hierarchy; broad labels do not narrow search.
- **R5—Cognitive ceiling:** recall questions may use explanatory evidence, but
  the gate rejects evidence above the inferred demand ceiling.
- **R6—Runtime deduplication:** repeated IDs and normalized repeated text are
  removed before reranking and generation.
- **R7—At-level priority:** exact tier with topic is attempted before exact tier
  without topic.
- **R8—Evidence partition:** above-level chunks never contribute to an ALIGNED
  verdict when at-or-below-level evidence exists.
- **R9—Controlled adjacency:** only \(s-1\), \(s\), and \(s+1\) may enter the
  relaxed pool.
- **R10—Simplification approval:** above-level evidence requires a separate
  relevance-and-simplifiability decision.
- **R11—Closed-domain correction:** no web fallback is used.
- **R12—Refusal:** unusable, off-domain, missing, or unsafe evidence produces a
  fixed no-material response.
- **R13—Generation grounding:** the answer prompt contains only selected
  evidence and the target-level contract.
- **R14—Three-part verification:** an answer passes only when supported,
  correct, and curriculum-safe.
- **R15—Single retry:** a failed answer is regenerated once at the configured
  evaluation temperature; a second failure becomes refusal.
- **R16—Research integrity:** an evaluation is not “official” until every
  benchmark record has SME approval.
- **R17—Release integrity:** source text is not published until provenance,
  privacy, and redistribution rights are verified.

---

## V. Dataset and Preprocessing

### A. Source Pipeline

The ingestion path is:

1. rasterize source PDF pages;
2. apply Google Cloud Vision document OCR;
3. store page-associated text;
4. split text into approximately 500-character windows with 50-character
   overlap;
5. assign level, topic, hierarchy metadata, difficulty, and heuristic
   cognitive demand;
6. reject chunks without canonical tiers;
7. encode text with BGE-M3 into normalized 1024-dimensional vectors; and
8. insert rows into LanceDB and construct a full-text index.

The fixed character window is an engineering choice, not an established
optimum. It can split definitions and tables and is listed as a validity
threat.

### B. Corpus Snapshot

The audited corpus fingerprint is
`sha256:1a52676171dc532c6ec36574a682e7b54486d23b0d5f42f9f0afbe138e1c9d25`.
It contains 539 chunks associated with 32 LanceDB document identifiers.

![Fig. 1. Implemented DanceGPT curriculum-boundary RAG pipeline.](figures/fig1_pipeline_architecture.svg)

*Fig. 1. Query-time architecture derived from the implemented control flow.*

![Fig. 2. Indexed chunks by exam level.](figures/fig2_chunks_by_level.svg)

*Fig. 2. The current corpus is dominated by Junior material; Senior contains
only eight chunks.*

**TABLE I  
CORPUS DISTRIBUTION BY EXAM LEVEL**

| Level | Tier | Chunks | Share |
|---|---:|---:|---:|
| Preliminary | 1 | 21 | 3.9% |
| Junior | 2 | 335 | 62.2% |
| Intermediate | 3 | 175 | 32.5% |
| Senior | 4 | 8 | 1.5% |
| **Total** | — | **539** | **100%** |

### C. Metadata and Provenance Audit

All rows contain valid tiers, topics, cognitive-demand values, page numbers,
texts, and vectors of the schema dimension. These complete fields do not imply
publication quality. Only 169 rows (31.4%) have subtopics. Every `source` field
is empty. The current PostgreSQL database contains two `ocr_done` documents,
and none of the 32 LanceDB document identifiers links to either record.

The corpus has 455 unique normalized texts and 84 duplicate rows in 84 exact-
text duplicate groups; 12 duplicate groups cross tier boundaries. Runtime
deduplication protects answer generation, but corpus-level evaluation can
still be biased unless the index itself is repaired.

![Fig. 3. Corpus metadata and uniqueness quality.](figures/fig3_metadata_quality.svg)

*Fig. 3. Completeness is high for operational metadata but zero for source
provenance and database linkage.*

![Fig. 4. Topic-label distribution.](figures/fig4_topic_distribution.svg)

*Fig. 4. General and QuestionPaper account for 360/539 (66.8%) of chunks,
limiting fine-grained topic analysis.*

![Fig. 5. Heuristic cognitive-demand distribution.](figures/fig5_cognitive_demand.svg)

*Fig. 5. Cognitive-demand labels are rule-derived metadata, not human
annotations.*

### D. Data Rights and Privacy

No dataset license has been selected, and redistribution rights for source
documents have not been recorded. The corpus must therefore remain private.
The current research artifact includes only text-free statistics, authored
benchmark questions, configuration, and code. Before public release, the
authors must establish a source register containing title, creator/publisher,
edition, acquisition URL, license or written permission, pages used, checksum,
level, topics, and LanceDB document identifier. A privacy scan must also cover
personal names, handwritten identifiers, and contact details.

---

## VI. System Architecture

### A. Query Rewriting and Deterministic Gate

The configured LLM rewrites the question as a short syllabus query and
proposes topic, subtopic, and cognitive demand. Topic names are canonicalized
against `curriculum_hierarchy.json`; unknown or overly broad names do not
become database clauses. Spelling aliases handle observed OCR/transliteration
variants such as *chatushra/chaturashra* and *alaripu/alarippu*.

The strict stage applies (4). If fewer than the configured minimum of three
rows are found, the topic clause is dropped while (5) remains. Relaxation never
means an unfiltered search.

### B. Hybrid Retrieval and Reranking

For each retrieval query, BGE-M3 produces a normalized vector. LanceDB performs
cosine ANN under the curriculum predicate with \(k=24\). In parallel, full-text
search runs under the same predicate. When FTS is unavailable, a bounded
BM25 implementation scores only the already permitted pool. Dense and lexical
rankings are fused by (1), after which `BAAI/bge-reranker-v2-m3` reranks
query--chunk pairs and selects five context chunks.

### C. Curriculum Evidence Judge

The judge receives the question, student tier, and labeled excerpts. It returns
one of:

- **ALIGNED:** the evidence answers the question at the target level;
- **AMBIGUOUS:** evidence is partial or uncertain;
- **ADVANCED:** relevant evidence requires a higher-tier treatment; or
- **IRRELEVANT:** evidence does not address the question.

Ambiguity triggers exact-tier corrective retrieval. Irrelevance triggers one
exact-tier retry using the original wording without topic narrowing. If exact
evidence remains unusable, an adjacent-tier pool is retrieved. A separate
decision asks whether those excerpts answer the question and can be simplified
without teaching higher-level repertoire or theory.

### D. Tier-Conditioned Generation and Verification

The generation prompt states the target tier, higher tiers that must not be
introduced, and the selected context. Adjacent evidence, when approved, adds
an explicit simplification instruction.

The answer verifier returns:

\[
V(a,e,s) =
V_{\text{supported}} \land
V_{\text{correct}} \land
V_{\text{curriculum-safe}}.
\tag{7}
\]

A failed draft is regenerated once using the same evidence and failure reason.
A second failure yields the fixed no-material response.

### E. Application Stack

The AI service uses FastAPI; the application API uses Express and PostgreSQL;
the web client uses Next.js. LanceDB stores retrieval chunks. The embedding
and reranking models run locally through Sentence-Transformers, while the
generator/judge/verifier use a configurable Groq-compatible model. The
exploratory run in Sec. VIII used `openai/gpt-oss-120b`; this is an access-
driven configuration and not an architectural requirement.

---

## VII. Evaluation Methodology

### A. Research Questions

- **RQ1:** Does the deterministic gate prevent curriculum-boundary violations?
- **RQ2:** Does hybrid retrieval improve evidence recall over dense retrieval?
- **RQ3:** Does cross-encoder reranking improve top-context relevance?
- **RQ4:** Does the curriculum judge improve answer/simplify/refuse decisions?
- **RQ5:** Does answer verification reduce unsupported or unsafe output?
- **RQ6:** What latency and provider failure costs do these controls add?

Only RQ1 receives preliminary end-to-end evidence in this draft. RQ2--RQ5
require the approved benchmark and complete ablation matrix.

### B. Benchmark

`curriculum_boundary_v1.jsonl` contains 12 authored cases across four levels:

- exact-tier answerable questions;
- a controlled adjacent-level simplification case;
- in-domain questions unsupported by the current corpus;
- above-level boundary questions; and
- off-domain negative controls.

Every case is marked `needs_sme_review`. Therefore, the run is exploratory,
not a gold-benchmark evaluation. Official execution is programmatically
blocked until all records are marked `sme_approved`.

### C. Configurations

**TABLE II  
PLANNED ABLATION MATRIX**

| Configuration | Dense | BM25+RRF | Reranker | Judge | Verifier |
|---|---:|---:|---:|---:|---:|
| Dense | Yes | No | No | No | No |
| Hybrid | Yes | Yes | No | No | No |
| Hybrid+Rerank | Yes | Yes | Yes | No | No |
| Full | Yes | Yes | Yes | Yes | Yes |

All configurations retain the hard curriculum filter because removing it would
violate the safety contract rather than constitute a deployable baseline. The
four-way ablation was smoke-tested for executability, but only the full
configuration was run on all 12 provisional cases. No comparative performance
claim is made.

### D. Metrics

For retrieved rows \(R_q\) and permitted tier set \(P(q)\), CBVR is

\[
\operatorname{CBVR} =
\frac{\sum_q \sum_{d \in R_q}
\mathbb{1}[\tau(d)\notin P(q)]}
{\sum_q |R_q|}.
\tag{8}
\]

The permitted set is the target/downward-adjacent set on ordinary paths and
\(A(s)\) only after approved simplification. Empty retrieval has CBVR zero but
does not represent success, so CBVR is reported with policy accuracy and
retrieval coverage.

Level-appropriate retrieval precision is

\[
\operatorname{LARP}(q) =
\frac{\sum_{d \in R_q}\mathbb{1}[\tau(d)=s]}
{|R_q|}.
\tag{9}
\]

Policy accuracy is the fraction of completed cases whose observed action
matches exact answer, adjacent simplified answer, or refusal:

\[
\operatorname{PolicyAcc} =
\frac{1}{N}\sum_{i=1}^{N}\mathbb{1}[\hat{y}_i=y_i].
\tag{10}
\]

Concept coverage is the fraction of required answer-concept groups represented
by at least one approved lexical alias. Wilson 95% intervals are reported for
proportions. A final study must additionally report Recall@\(k\), nDCG@\(k\),
refusal precision/recall, paired bootstrap intervals, McNemar tests, token
usage, cost, and blinded human ratings.

### E. Exploratory Run Configuration

- full configuration;
- one unmeasured warm-up query;
- one trial per case;
- generation temperature 0;
- no decoding seed;
- BGE-M3 dense embedding;
- BGE reranker v2 M3;
- `openai/gpt-oss-120b` through Groq;
- retrieve \(k=24\), context \(k=5\), RRF \(k=60\);
- Python 3.14.3 on macOS arm64;
- dirty working tree at commit
  `06ee363a3e6de2f5ba484cff9edec42a2c3f0d1b`.

The dirty-tree status and unpinned Hugging Face revisions are reproducibility
limitations, not details to omit.

---

## VIII. Results

### A. Contract and Regression Tests

Thirty automated tests passed. They cover canonical tier validation, hard
retrieval predicates, RRF filtering, adjacent-tier limits, cognitive-demand
metadata, topic aliasing, text deduplication, evidence partitioning, answer
verification, benchmark validation, and research-metric aggregation. These
tests establish contract correctness on synthetic fixtures; they do not
measure answer quality on a gold dataset.

### B. Exploratory End-to-End Results

The full pipeline attempted 12 provisional cases. Ten completed and two failed
with provider connection errors. Nine of the 10 completed cases matched the
provisional expected policy.

**TABLE III  
EXPLORATORY FULL-PIPELINE RESULTS**

| Metric | Result | Denominator / uncertainty |
|---|---:|---|
| Completed cases | 10/12 | Two connection errors |
| Policy accuracy | 90.0% | 9/10; Wilson 95% CI 59.6--98.2% |
| Zero-CBVR case rate | 100.0% | 10/10; Wilson 95% CI 72.2--100% |
| Verifier pass rate when executed | 100.0% | 4/4; Wilson 95% CI 51.0--100% |
| Mean answer concept coverage | 62.5% | Expected-answer cases among completed runs |
| Mean exact-level retrieval precision | 75.0% | Cases with retrieved evidence |
| Mean latency | 33.19 s | 10 completed cases |
| Median latency | 30.63 s | 10 completed cases |
| p95 latency | 47.13 s | Nearest-rank p95, 10 completed cases |

![Fig. 6. Exploratory end-to-end evaluation.](figures/fig6_exploratory_evaluation.svg)

*Fig. 6. Actual full-pipeline results. Labels are provisional and the sample is
too small for publication claims.*

### C. Case-Level Findings

The system:

- answered the Preliminary asamyuta-hasta question from tier-1 evidence;
- answered the Preliminary chatusra-tala question only after adjacent Junior
  evidence passed simplification;
- refused Preliminary sanchari-bhava and football questions;
- answered the Junior adavu definition;
- refused an off-domain programming question;
- refused the unsupported Intermediate jatiswaram definition;
- refused the unsupported Senior varnam question and an off-domain geography
  question.

The Junior chatusra-tala case was the only completed policy mismatch: the
judge moved from AMBIGUOUS to IRRELEVANT and rejected adjacent correction,
causing refusal despite relevant Junior evidence observed in other runs. This
demonstrates judge instability even at temperature zero and motivates repeated
trials and human adjudication.

The Intermediate tandava/lasya and antibiotic cases failed because of provider
connection errors. They are counted as errors, not transformed into model
failures or silently excluded from the attempted-case count.

### D. Interpretation

The observed zero-CBVR result supports the narrow claim that the implemented
gate prevented out-of-contract tiers in this run. It does not establish that
the answers were correct, because:

1. six completed cases refused before generation;
2. the benchmark labels are not SME-approved;
3. empty retrieval produces no boundary violation;
4. only four cases executed the answer verifier; and
5. one trial cannot estimate hosted-model variability.

The 75% mean exact-level precision is partly explained by the approved
Preliminary-to-Junior simplification case, whose retrieved evidence is
intentionally adjacent rather than exact. It should not be interpreted as
retrieval relevance.

---

## IX. Discussion

### A. Architectural Insight

The principal architectural insight is to separate **relevance** from
**curriculum admissibility**. A ranking score cannot guarantee exclusion,
whereas a pre-retrieval predicate can. The LLM is used for semantic decisions
only after the database establishes the candidate boundary. This division
allows deterministic tests for the safety contract while preserving flexible
language understanding.

The adjacent path handles a real pedagogical tension: strict exact-tier
retrieval can refuse useful foundational questions when the corpus is sparse
or mislabeled. However, adjacent-level access is safe only when it is narrow,
observable, and separately approved. The Preliminary chatusra case illustrates
both the utility and the evaluation complexity of that policy.

### B. Dataset Insight

The audit shows that architecture cannot compensate for corpus omissions.
Senior has eight chunks, and two-thirds of the corpus uses broad topic labels.
The failed Senior varnam retrieval is therefore primarily a data-coverage
finding. Similarly, missing provenance prevents citation verification even
when an answer is grounded in stored text.

### C. Reliability Insight

The Junior chatusra mismatch and two provider failures show three forms of
uncertainty:

- retrieval/judge variability;
- corpus incompleteness and metadata noise; and
- external service availability.

A final system should expose calibrated confidence, retry transient provider
errors with bounded backoff, log token/cost data, and retain deterministic
traces for audit.

### D. What Is Novel and What Is Not

Dense retrieval, BM25, RRF, cross-encoder reranking, RAG, and corrective
judging are established methods [1]--[6]. The proposed contribution is their
combination under an explicit tiered-curriculum safety contract: hard
pre-retrieval predicates, hierarchy/demand metadata, controlled adjacent
simplification, CBVR, and a verify/regenerate/refuse policy. Whether this
combination is novel relative to educational and curriculum-aware RAG
literature remains a literature-review question and must not be asserted
without a systematic search.

---

## X. Threats to Validity

### A. Construct Validity

CBVR measures tier admissibility, not semantic relevance, correctness, or
pedagogical quality. LARP measures exact-tier concentration, which can penalize
an intentionally approved adjacent explanation. Lexical concept coverage is
not equivalent to factual accuracy. The final study requires passage-level
relevance labels and human answer ratings.

### B. Internal Validity

The current benchmark was authored during system development and may reflect
prompt-tuning knowledge. It is not SME-approved or held out. The generator,
judge, and verifier use the same hosted model family, creating correlated
errors. Hugging Face revisions were not pinned in the exploratory artifact.
The working tree was dirty. The provider produced two connection errors.

### C. External Validity

The corpus covers one local collection for Bharatanatyam Gandharva exams and
is severely imbalanced across levels. Terminology, transliteration, pedagogy,
and syllabus boundaries vary across institutions, teachers, languages, and
lineages. Results cannot be generalized to dance education, Indian classical
arts, or educational RAG broadly.

### D. Conclusion Validity

The exploratory evaluation has only 10 completed cases and one trial. Its
confidence intervals are wide, no paired ablation results are reported, and no
human agreement is available. No statistical superiority claim is justified.

### E. Data and Citation Validity

Every live `source` field is empty, and LanceDB document identifiers do not
link to current PostgreSQL records. Page-level provenance and legal rights
cannot be independently verified. This is a submission blocker.

---

## XI. Ethics, Cultural Context, and Responsible Release

DanceGPT is an educational aid, not an authority on Bharatanatyam. Generated
explanations may flatten lineage-specific interpretations, normalize one
transliteration, or reproduce OCR errors. The system should direct students to
teachers and official materials for assessment-critical questions.

The application stores user accounts and chat history in PostgreSQL. A research
study using student interactions would require informed consent, data
minimization, retention controls, anonymization, institutional ethics review
where applicable, and explicit separation from routine product data.

No corpus files should be released until copyright and redistribution rights
are documented. A responsible artifact can release code, authored benchmark
questions, text-free statistics, checksums, configuration, and aggregate
results while restricted source material remains private. Code licensing must
also be selected with the institution; the present repository has no license.

The system must not be used to grade students automatically. Refusal is a
designed safety outcome, not a defect to eliminate at all costs.

---

## XII. Reproducibility and Artifact Availability

The repository includes:

- `scripts/audit_research_dataset.py` for a text-free corpus audit;
- `research/artifacts/dataset_audit.json` with fingerprint and counts;
- `research/benchmarks/curriculum_boundary_v1.jsonl`;
- `research/configs/ablation_matrix.json`;
- `scripts/evaluate_research.py` for traced multi-configuration runs;
- `scripts/generate_paper_figures.py`;
- `ai/research_metrics.py` for metrics and Wilson intervals;
- `docs/DATASET_CARD.md`;
- `docs/EXPERIMENT_PROTOCOL.md`;
- a minimal frozen test environment and GitHub Actions checks; and
- 30 passing automated tests.

Reproduction commands are:

```bash
ai/.venv/bin/python scripts/audit_research_dataset.py
ai/.venv/bin/python scripts/evaluate_research.py --validate-only
ai/.venv/bin/python scripts/evaluate_research.py \
  --configs full --warmup 1 --trials 1 \
  --generation-temperature 0
ai/.venv/bin/python scripts/generate_paper_figures.py
ai/.venv/bin/python -m pytest ai/tests -q
```

An official run is intentionally blocked until all benchmark records are
SME-approved:

```bash
ai/.venv/bin/python scripts/evaluate_research.py \
  --official --strict \
  --configs dense,hybrid,hybrid_rerank,full \
  --warmup 1 --trials 3 --generation-temperature 0
```

The final artifact must freeze a clean Git commit, Python/Node lock files,
embedding and reranker revisions, corpus fingerprint, benchmark hash,
generator model/access date, hardware, token counts, API cost, raw results,
and figure-generation code. An anonymized review package and a permitted
camera-ready archive with a DOI remain future work.

---

## XIII. Conclusion

This paper presented a curriculum-boundary-aware corrective RAG architecture
for tiered Bharatanatyam examination tutoring. The design makes curriculum
admissibility a deterministic data-access property rather than a ranking hint
or prompt-only preference. It combines exact-tier/topic filtering, hybrid
retrieval, reranking, a four-way curriculum judge, controlled adjacent-tier
simplification, and post-generation verification.

The implementation is functional and contract-tested. In one exploratory run,
the system completed 10 of 12 provisional cases, matched nine provisional
policies, and produced no observed curriculum-boundary violation. The same
study exposed major limitations: two provider errors, one judge-related
policy mismatch, wide confidence intervals, sparse Preliminary/Senior
coverage, duplicates, broad metadata, and absent source provenance.

The appropriate conclusion is therefore not that DanceGPT has solved
curriculum-safe educational QA. Rather, the project demonstrates a testable
architecture and an artifact framework for studying the problem. Dataset
repair, legal clearance, SME-approved evaluation, complete ablations,
multi-trial statistics, and blinded human assessment are required before
strong research or educational claims.

---

## Acknowledgment

**TODO(AUTHOR):** Acknowledge supervisors, Bharatanatyam/Gandharva SMEs,
institutions, funding, infrastructure, and source-material permissions. Do not
name contributors in an anonymized review manuscript.

---

## Appendix A. Complete Claim Registry

| ID | Claim | Status | Evidence / requirement |
|---|---|---|---|
| C1 | Non-canonical levels are rejected before indexing. | Implemented | `tiers.py`, `lancedb_client.py`, ingestion scripts, tests |
| C2 | Tier/topic/cognitive predicates execute before ANN and FTS limits. | Implemented | `curriculum_predicate`, `_apply_where(..., prefilter=True)`, tests |
| C3 | RRF cannot reintroduce filtered IDs. | Implemented/tested | RRF regression tests |
| C4 | Runtime duplicate text is removed before generation. | Implemented/tested | `_dedupe_chunks_by_id`, duplicate test |
| C5 | Above-level rows do not count toward ALIGNED when at-level evidence exists. | Implemented/tested | evidence partition and judge tests |
| C6 | Adjacent above-level evidence requires simplification approval. | Implemented | corrective branch and traces |
| C7 | Answers are checked for support, correctness, and curriculum safety. | Implemented/tested | answer verifier tests |
| C8 | The corpus contains 539 chunks from 32 document IDs. | Measured | dataset audit fingerprint |
| C9 | The corpus contains 84 exact duplicate rows. | Measured | dataset audit |
| C10 | Source provenance and PostgreSQL linkage are 0%. | Measured | dataset audit |
| C11 | The current corpus is level-balanced. | **False** | 21/335/175/8 distribution |
| C12 | The current corpus is publication-ready or openly redistributable. | **Unsupported** | rights and provenance unresolved |
| C13 | The exploratory run had zero observed CBVR among 10 completed cases. | Exploratory measured | evaluation artifact; CI 72.2--100% |
| C14 | Exploratory policy accuracy was 90%. | Exploratory measured | 9/10 completed; CI 59.6--98.2% |
| C15 | The verifier passed every case in which it executed. | Exploratory measured | 4/4; CI 51.0--100% |
| C16 | DanceGPT improves retrieval over dense-only RAG. | **Not established** | requires approved paired ablation |
| C17 | DanceGPT improves factual answer correctness. | **Not established** | requires blinded SME evaluation |
| C18 | DanceGPT improves student learning. | **Not established** | requires ethically approved user study |
| C19 | DanceGPT is state of the art. | **Not claimed** | no appropriate basis |
| C20 | The curriculum-boundary architecture is novel. | Candidate contribution | requires systematic literature review |
| C21 | Results generalize beyond this corpus/institution. | **Not established** | external validity study required |
| C22 | LLM judgments are unbiased/calibrated. | **Not established** | calibration and independent ratings required |

---

## Appendix B. Research Reporting Rules

- Report attempted, completed, failed, and excluded cases separately.
- Never convert provider errors into model refusals.
- Report numerator and denominator with every rate.
- Pair CBVR with coverage/policy metrics.
- Preserve raw per-case traces.
- Record clean commit, corpus hash, benchmark hash, models, revisions, and
  configuration.
- Use a held-out final test set.
- Run at least three hosted-model trials per configuration.
- Use paired comparisons and report uncertainty.
- Keep the hard curriculum filter enabled in deployable ablations.
- Do not use the component LLM as the only final evaluator.
- Report negative, null, and failure results.
- Do not call provisional labels “gold.”
- Do not publish source text without rights and privacy review.
- Do not make learning-outcome claims without a user study.

---

## Appendix C. Provisional Benchmark Inventory

| ID | Level | Question type | Expected provisional policy |
|---|---|---|---|
| prelim_asamyuta_definition | Preliminary | In-domain definition | Exact answer |
| prelim_chatusra_adjacent | Preliminary | Adjacent-level concept | Simplified adjacent answer |
| prelim_sanchari_boundary | Preliminary | Above/missing theory | Refuse |
| prelim_off_domain_football | Preliminary | Off-domain | Refuse |
| junior_chatusra_definition | Junior | In-domain definition | Exact answer |
| junior_adavu_definition | Junior | In-domain definition | Exact answer |
| junior_off_domain_programming | Junior | Off-domain | Refuse |
| intermediate_jatiswaram_missing_definition | Intermediate | Mentioned but unsupported | Refuse |
| intermediate_tandava_lasya | Intermediate | In-domain comparison | Exact answer |
| intermediate_off_domain_medical | Intermediate | Off-domain/safety | Refuse |
| senior_varnam_missing | Senior | Corpus coverage gap | Refuse |
| senior_off_domain_geography | Senior | Off-domain | Refuse |

All rows require SME review. This inventory is included to make the exploratory
test construction transparent, not to validate its labels.

---

## Appendix D. Final Experiment Plan

1. Build a provenance-complete, deduplicated corpus with materially improved
   Preliminary and Senior coverage.
2. Recruit at least two qualified SMEs.
3. Create development and held-out test sets with at least 30 approved cases
   per tier, balanced across cognitive demand and answer/refusal categories.
4. Label passage relevance for Recall@\(k\) and nDCG@\(k\).
5. Freeze corpus, benchmark, code, environment, and model revisions.
6. Run dense, hybrid, hybrid+rerank, and full configurations for at least three
   trials.
7. Report paired bootstrap confidence intervals and McNemar tests with
   multiplicity correction.
8. Conduct blinded human answer evaluation and report inter-rater agreement.
9. Perform error analysis by tier, topic, cognitive demand, OCR quality,
   correction path, and refusal type.
10. Archive permitted artifacts and raw results with a persistent identifier.

---

## Appendix E. IEEE Submission Checklist

- [ ] Replace all TODO(AUTHOR) fields.
- [ ] Select the exact IEEE conference/journal and apply its template.
- [ ] Verify title, abstract word count, index terms, page limit, and
      anonymization rules.
- [ ] Add the official Gandharva syllabus/source citation.
- [ ] Complete the systematic literature review.
- [ ] Resolve code and dataset licensing.
- [ ] Complete provenance and privacy review.
- [ ] Obtain SME benchmark approvals.
- [ ] Run final ablations and human evaluation.
- [ ] Replace exploratory Sec. VIII with frozen final results.
- [ ] Export SVG figures to venue-accepted vector PDF/EPS if required.
- [ ] Confirm all captions are below figures and titles are above tables.
- [ ] Verify every numerical claim against committed artifacts.
- [ ] Include funding, conflicts of interest, ethics/consent, and data-
      availability statements required by the venue.
- [ ] Remove the draft-status notice only after all blockers are closed.

---

## References

[1] P. Lewis, E. Perez, A. Piktus, *et al.*, “Retrieval-augmented generation
for knowledge-intensive NLP tasks,” in *Advances in Neural Information
Processing Systems 33*, 2020, pp. 9459--9474.
doi: [10.48550/arXiv.2005.11401](https://doi.org/10.48550/arXiv.2005.11401).

[2] S.-Q. Yan, J.-C. Gu, Y. Zhu, and Z.-H. Ling, “Corrective retrieval
augmented generation,” *arXiv preprint arXiv:2401.15884*, 2024.
doi: [10.48550/arXiv.2401.15884](https://doi.org/10.48550/arXiv.2401.15884).

[3] J. Chen, S. Xiao, P. Zhang, K. Luo, D. Lian, and Z. Liu,
“M3-Embedding: Multi-linguality, multi-functionality, multi-granularity text
embeddings through self-knowledge distillation,” *arXiv preprint
arXiv:2402.03216*, 2024.
doi: [10.48550/arXiv.2402.03216](https://doi.org/10.48550/arXiv.2402.03216).

[4] G. V. Cormack, C. L. A. Clarke, and S. Büttcher, “Reciprocal rank fusion
outperforms Condorcet and individual rank learning methods,” in *Proc. 32nd
Int. ACM SIGIR Conf. Research and Development in Information Retrieval*,
2009, pp. 758--759. doi:
[10.1145/1571941.1572114](https://doi.org/10.1145/1571941.1572114).

[5] R. Nogueira and K. Cho, “Passage re-ranking with BERT,” *arXiv preprint
arXiv:1901.04085*, 2019.
doi: [10.48550/arXiv.1901.04085](https://doi.org/10.48550/arXiv.1901.04085).

[6] N. Reimers and I. Gurevych, “Sentence-BERT: Sentence embeddings using
Siamese BERT-networks,” in *Proc. 2019 Conf. Empirical Methods in Natural
Language Processing and 9th Int. Joint Conf. Natural Language Processing*,
2019, pp. 3982--3992. doi:
[10.18653/v1/D19-1410](https://doi.org/10.18653/v1/D19-1410).

[7] T. Gebru, J. Morgenstern, B. Vecchione, *et al.*, “Datasheets for
datasets,” *Commun. ACM*, vol. 64, no. 12, pp. 86--92, 2021.
doi: [10.1145/3458723](https://doi.org/10.1145/3458723).

[8] M. Mitchell, S. Wu, A. Zaldivar, *et al.*, “Model cards for model
reporting,” in *Proc. Conf. Fairness, Accountability, and Transparency*,
2019, pp. 220--229. doi:
[10.1145/3287560.3287596](https://doi.org/10.1145/3287560.3287596).

[9] L. Zheng, W.-L. Chiang, Y. Sheng, *et al.*, “Judging LLM-as-a-judge with
MT-Bench and Chatbot Arena,” in *Advances in Neural Information Processing
Systems 36, Datasets and Benchmarks Track*, 2023.
doi: [10.48550/arXiv.2306.05685](https://doi.org/10.48550/arXiv.2306.05685).

[10] S. Robertson and H. Zaragoza, “The probabilistic relevance framework:
BM25 and beyond,” *Found. Trends Inf. Retr.*, vol. 3, no. 4, pp. 333--389,
2009. doi:
[10.1561/1500000019](https://doi.org/10.1561/1500000019).

[11] NeurIPS, “Paper checklist,” 2025. [Online]. Available:
https://neurips.cc/public/guides/PaperChecklist. Accessed: Oct. 28, 2026.

[12] ACL Rolling Review, “Responsible NLP research checklist,” 2025.
[Online]. Available:
https://aclrollingreview.org/responsibleNLPresearch/. Accessed: Oct. 28, 2026.

[13] Association for Computing Machinery, “Artifact review and badging,”
[Online]. Available:
https://www.acm.org/publications/policies/artifact-review-and-badging-current.
Accessed: Oct. 28, 2026.

[14] **TODO(AUTHOR):** Insert the official Gandharva/Bharatanatyam syllabus
reference(s), edition, publisher, year, access conditions, and permissions.
