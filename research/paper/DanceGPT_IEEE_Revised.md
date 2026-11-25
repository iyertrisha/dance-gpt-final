# Curriculum-Boundary-Aware Corrective Retrieval-Augmented Generation for Tiered Bharatanatyam Examination Tutoring

!AUTHOR Anonymous author(s) for this draft. Insert names, affiliations, ORCID identifiers, and the corresponding-author email before submission.

!NOTE Draft. Corpus rights are unresolved, the 12-case benchmark has not been reviewed by an examiner, and no ablation has been run. Appendix C is a synthetic reporting example. Its numbers are not measurements, and they are kept out of the abstract, the results, and the conclusion.

## Abstract

A similarity score can pull a syllabus passage from the wrong examination tier into an educational answer. This paper specifies DanceGPT, a curriculum-boundary-aware corrective retrieval pipeline for four Bharatanatyam Gandharva tiers: Preliminary, Junior, Intermediate, and Senior. Each indexed chunk stores a canonical tier, a topic, a subtopic, a syllabus unit, and a heuristic cognitive-demand rank. A LanceDB predicate is applied before dense retrieval and before lexical retrieval. BAAI/bge-m3 supplies 1,024-dimensional normalized vectors. Lexical search uses the LanceDB full-text index. BM25 runs on the dense pool only when that index is unavailable. Reciprocal rank fusion combines the two rankings. BAAI/bge-reranker-v2-m3 then keeps five excerpts. A generative judge labels the evidence aligned, ambiguous, advanced, or irrelevant. A passage from a higher tier enters the prompt only after a separate simplification decision. A verifier checks support, correctness, and curriculum safety, and may regenerate the draft once.

A text-free audit on 27 October 2026 records 539 chunks from 32 document identifiers. Coverage is uneven: Preliminary 21, Junior 335, Intermediate 175, and Senior 8. Another 84 rows repeat a normalized text already in the index, and the source field is empty on every row. Two exploratory runs of the same unreviewed 12-case benchmark are reported separately. The later run, on 4 November 2026, completed 11 of 12 cases. Provisional policy accuracy was 8/11 (72.7%, Wilson 95% interval 43.4–90.3%). Retrieved chunks in completed cases contained 0/20 tier leaks. Precision at k, recall at k, mean reciprocal rank, nDCG, RAGAS faithfulness, answer relevancy, context precision, context recall, retrieval-only latency, and token counts were not computed. The measurements are a feasibility and failure analysis. A claim that the pipeline beats dense retrieval is not supported.

!INDEX retrieval-augmented generation; curriculum-aware retrieval; hybrid retrieval; educational question answering; evaluation; Bharatanatyam

## I. Introduction

An examination tutor can sound fluent and still teach the wrong tier of the syllabus. The passage closest to a question may belong to a higher examination. Approximate nearest-neighbor search will place that passage in the generation context when the embedding is close enough, and a rank penalty does not reliably keep it out. On a tiered syllabus, admissibility has to be decided before the retrieval cutoff, and the decision has to remain visible in the trace.

Gandharva Bharatanatyam examinations are the setting used here. The implemented ladder has four ordered tiers. A Preliminary student may ask about a concept whose only indexed treatment sits in the Junior material. A tutor that stays inside the syllabus then has three lawful actions: answer from the student's tier, give an explicitly simplified account of an adjacent tier, or refuse. If the generator answers from parametric memory with no signal that the syllabus was silent, the tutor is no longer bound to the corpus.

DanceGPT treats the choice as a data-access contract. Ingestion rejects a chunk whose examination level is blank, General, or outside the four canonical names. At query time the student tier, a canonical topic when one is known, and a cognitive-demand ceiling become a predicate. Dense retrieval and lexical retrieval both receive that predicate. Fusion and reranking run on the rows that survive. The judge may request another exact-tier retrieval. It may not promote an above-tier row to an aligned verdict while same-tier evidence is present. Above-tier text needs a second yes-or-no simplification decision. The current source also contains an earlier-tier fallback for Intermediate and Senior students, and a parametric answer path for dance questions that remain ungrounded. Section IV states both paths. Section VII states what the stored traces actually did.

What the recorded evidence can support is a system specification, a corpus audit, and a failure analysis of an exploratory benchmark. The paper:

!BUL defines the tier, topic, and cognitive predicates used at ingestion and before the retrieval cutoffs;
!BUL specifies a progressive retrieval policy: exact tier with topic, exact tier without topic, optional earlier tiers, and adjacent tiers only after simplification is approved;
!BUL defines Curriculum Boundary Violation Rate together with retrieval coverage, because an empty retrieval has a violation rate of zero;
!BUL reports two full-pipeline runs, an HTTP end-to-end check, and a ten-answer verifier pilot from stored artifacts, with Wilson intervals on the measured proportions;
!BUL states which standard retrieval metrics and which RAGAS metrics stay undefined until relevance labels and claim-level annotation exist.

The same evidence does not show a gain over dense retrieval, a gain in factual correctness, or a gain in student learning. Those comparisons need the ablation matrix and the human study in Appendix D. Appendix C shows the table shape such a study would use. The counts in that appendix were constructed for the layout.

## II. Related Work

### A. Retrieval-Augmented Generation

Lewis et al. combine a dense Wikipedia index with a sequence-to-sequence generator trained together with the retriever [1]. Karpukhin et al. supply the dual-encoder retrieval model used in that line of work [2], and Izacard and Grave show that a generator can attend over multiple retrieved passages [3]. DanceGPT uses none of those training procedures. The index is static, the embedder is frozen, and the generator is a hosted model called through an OpenAI-compatible interface. This system takes one decision from [1]: condition the answer on retrieved text. [1] has no admissibility constraint.

Gao et al. survey the later design space, including query rewriting, retrieval selection, and modular pipelines [4]. HyDE replaces a short question with a hypothetical passage before dense retrieval [5]. The DanceGPT source can issue multi-query expansions and a HyDE passage. Both switches default to off, and both reported runs left them off. Self-RAG trains a model to decide when to retrieve and when to critique a draft [6]. DanceGPT does not train that policy. A separate judge and a separate verifier run at inference time.

### B. Corrective Retrieval

Corrective retrieval-augmented generation grades retrieved evidence and then takes a corrective action [7]. In the published formulation, an incorrect retrieval can be replaced by web search, and an ambiguous retrieval can mix corpus text with web text. DanceGPT keeps the grading step and drops the web branch. The corrective actions implemented here are another exact-tier query, a query with the topic clause removed, a search of earlier examination tiers, an adjacent-tier search that still requires approval, or refusal. Adaptive-RAG also chooses a retrieval strategy from an estimate of question difficulty [8]. The difficulty signal here is a five-level cognitive label used as a ceiling, not as a learned router.

### C. Hybrid Retrieval and Reranking

Lexical and dense rankings miss different queries. BM25 remains the standard probabilistic lexical baseline [9]. Reciprocal rank fusion combines rankings whose scores do not share a scale [10]. A cross-encoder can then rescore a short candidate list, the pattern Nogueira and Cho introduced for passage reranking [11]. Sentence-BERT established the practical bi-encoder interface used to serve embedding models [12]. BGE-M3 is a multilingual encoder with dense, sparse, and multi-vector heads [13]. DanceGPT calls only the dense head, with vectors L2-normalized to 1,024 dimensions. The sparse head is unused. Lexical retrieval is a separate full-text index. That is a narrower use of [13] than the hybrid embedding fusion described in that paper.

Liu et al. show that models use information in the middle of a long context less reliably than information at either end [14]. That result is one reason the pipeline keeps five reranked excerpts and does not fill the prompt with the raw retrieval list. Five is an engineering setting. This paper does not estimate a context-position effect.

### D. Evaluation

RAGAS proposes reference-light estimates of faithfulness, answer relevancy, context precision, and context recall [15]. ARES uses a small set of human labels to train automated RAG evaluators [16]. LLM-as-a-judge comparisons are sensitive to position, verbosity, and model family [17]. DanceGPT already uses one hosted model to rewrite, judge, generate, and verify. That model cannot also be the only evaluator of its own outputs. Rank metrics have older definitions, and this paper adopts them as the measurement plan: precision and recall at k, mean reciprocal rank, and nDCG [18]. Wilson's score interval is the uncertainty statement used for the proportions that were actually observed [19]. McNemar's test is the planned paired comparison for the ablation. It is not applied to the present runs, which contain only one configuration [20].

### E. Documentation and Educational Constraints

Datasheets and model cards ask authors to state composition, intended use, and limitations before a dataset or system is treated as a result [21], [22]. The DanceGPT corpus fails several of those questions today: source fields are empty, redistribution rights are unrecorded, and Senior coverage is eight chunks. Section VI reports those facts as results. This paper does not claim a systematic review of every curriculum-constrained tutor. The narrower claim is that examination tier is enforced as a pre-retrieval predicate, and that the available runs measure whether the stored outputs stayed inside that predicate.

## III. Problem Formulation

### A. Objects

Let the examination tiers be

$$ T = {Preliminary = 1, Junior = 2, // Intermediate = 3, Senior = 4}.          (1)

A chunk d has tier τ(d) ∈ T, topic and subtopic labels, a syllabus unit, cognitive rank κ(d) ∈ {1, …, 5}, a document identifier, a page number, and text. The cognitive order is recall, explanation, application, analysis, and advanced interpretation. A question q is rewritten to a short query. The rewrite proposes a topic and a cognitive rank. The topic is accepted only when it maps to the committed hierarchy. The labels General, QuestionPaper, and Bharatanatyam do not narrow the predicate, because they apply too broadly to be selective. The cognitive ceiling never falls below explanation:

$$ κ_max(q) = max(κ̂(q), 2).          (2)

For student tier s, the topic-restricted candidate set is

$$ C_topic(q, s) = {d ∈ D : τ(d) = s, // κ(d) ≤ κ_max(q), H(d, ĥ(q))}.          (3)

H matches the canonical topic, its subtopic, its parent unit, or a sibling subtopic. If fewer than three rows survive, the topic clause is removed:

$$ C_exact(q, s) = {d ∈ D : τ(d) = s, // κ(d) ≤ κ_max(q)}.          (4)

The adjacent tier set is

$$ A(s) = {t ∈ T : |t − s| ≤ 1}.          (5)

Membership in A(s) does not authorize an above-tier chunk. That chunk may enter the prompt only after the simplification decision in Section IV-F. The current source can also search earlier tiers, {t ∈ T : t < s}, when s ≥ 3 and the exact-tier judge has not returned aligned. Earlier-tier rows are not above the student. They are still a different syllabus, and the prompt says so.

### B. Classes of Claim

Four classes of statement are kept apart. An implemented statement is true of the source inspected on 15 November 2026 and is covered by the contract tests. A measured statement is true of a named JSON artifact. A calculated statement is a function of those measurements, such as a Wilson interval or a chunk-level total. A synthetic statement appears only in Appendix C and uses counts chosen to illustrate a table. The abstract uses only the first three classes, and only the measurements from the corpus audit and Run B.

## IV. System

Figure 1 is the query-time path: rewrite, predicate, retrieval, fusion and reranking, the judge, repair, generation, and one verification retry. The repair stage includes an earlier-tier branch. Section VII reports that neither exploratory trace took that branch.

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/fig1_architecture.png | Fig. 1. Query-time control flow. The top row runs left to right. Stage 5 feeds stage 6, and the bottom row continues through one verification retry.

### A. Ingestion and Chunking

The offline path rasterizes PDF pages, calls Google Cloud Vision document text detection, and stores the page text. Chunking is a character window, not a token window. With window length L = 500 and overlap O = 50, the stride is S = L − O = 450 characters. Window i occupies characters [iS, iS + L). The window can split a definition, a table, or a Sanskrit term. No chunk-size comparison was run, so 500 characters is a setting, not an estimated optimum. Optional contextual headers, which would prepend a short document summary to every window, sit behind a disabled switch and are not part of the reported index.

A row is embedded only after its level maps to one of the four names in (1). Blank, General, and unknown levels raise an ingestion error. Cognitive labels are normalized to the five-rank scale. Missing demand is stored as explanation, rank 2. Rules and metadata produce the labels. A subject-matter expert did not. Section VI reports the resulting skew.

### B. Representation and Index

BAAI/bge-m3 encodes each kept window as a 1,024-dimensional vector and L2-normalizes it before insertion. LanceDB stores the vector beside the tier, topic, subtopic, syllabus unit, difficulty, page, document identifier, source string, cognitive label, and cognitive rank. The reported searches request cosine distance. For normalized vectors, that ranking is monotone with descending dot product. The model revision string stored in both run artifacts is null, so a later download of the same model name may differ. The same caveat applies to BAAI/bge-reranker-v2-m3.

The full-text index is built on the text column after insertion. The source tries to attach the curriculum predicate with pre-filtering, so the predicate is applied before the limit. If the installed LanceDB client rejects that argument, the code falls back to a predicate call without the pre-filter flag and then drops disallowed rows in Python. The runs do not record which branch executed. Post-filter assertions in the client still discard a row whose tier is outside the permitted set.

### C. Hybrid Retrieval

For a query embedding v and predicate P, dense search returns at most k_r = 24 rows under P. Lexical search issues the same predicate. Query punctuation is stripped before the full-text parser, because characters such as "?" are parser syntax. When the full-text call throws, lexical order is BM25 over the dense rows only. That fallback cannot recover a lexical match that dense search missed. The implemented BM25 uses k_1 = 1.5, b = 0.75, and

$$ IDF(t) = ln( (N − df(t) + 0.5) // / (df(t) + 0.5) + 1 ),          (6)

$$ BM25(q, d) = Σ_{t ∈ q} IDF(t) // · f(t,d)(k_1+1) / (f(t,d) + k_1(1 − b + b|d|/avgdl)).          (7)

Here N and document frequency are computed on the candidate pool, not on the full corpus. Equation (7) is the fallback scorer. It is not a corpus-level BM25 baseline.

Dense and lexical identifier lists are fused by reciprocal rank fusion. With rank 1 for the first item, the implemented score is

$$ RRF(d) = Σ_{r ∈ R} 1 / (k + rank_r(d)), // k = 60.          (8)

A configuration flag can disable fusion. The reported runs left fusion on. The query function still accepts a level-penalty argument and then discards it. Soft demotion of a higher tier is not part of the executed system. Exclusion is Boolean.

### D. Reranking and Context Construction

After fusion, duplicate identifiers and duplicate normalized texts are removed. The cross-encoder scores the original question against each remaining text and keeps k_c = 5 excerpts. The judge sees at most four excerpts, each truncated to 1,200 characters. The verifier sees at most six excerpts, each truncated to 1,400 characters. Generation receives the selected texts without those judge-specific truncations. The prompt states the student tier, the length appropriate to that tier, and, when the branch requires it, an instruction to simplify or to identify earlier-tier material. Token budgets in the source are 220 for Preliminary and Junior, 450 for Intermediate, and 900 for Senior. Token consumption was not logged, so these budgets are settings, not measured usage. The last six dialogue turns are eligible for the prompt. Both benchmark runs passed an empty history.

### E. Judge

The judge returns one of four labels. Aligned means the excerpts answer the question at the student's tier. Ambiguous means the support is partial or unclear, including an examination question that names a topic and does not teach it. Advanced means a relevant answer would require a higher tier. Irrelevant means the excerpts do not address the question. Before the model is called, rows above the student tier are removed from the evidence shown to the judge whenever any same-tier or lower row exists. If every retrieved row is above the student, the function returns advanced without a model call. That partition is the contamination rule in code.

### F. Repair Policy

Ambiguous evidence triggers one exact-tier re-retrieval. Irrelevant evidence triggers one exact-tier re-retrieval that uses the original question and no topic clause. If the student tier is at least Intermediate and the grade is still not aligned, the current source searches earlier tiers only, with the topic and cognitive gates removed. A trace that takes this branch records the step EARLIER_FALLBACK. Neither exploratory artifact contains that step.

If the grade remains advanced or irrelevant, the source retrieves A(s). A separate call must answer yes to two conditions: the excerpts address the question, and they can be simplified without teaching higher-tier repertoire or theory. A yes replaces the context and marks the trace ALIGNED_SIMPLIFIED when any selected row is above the student. A no leaves the system without grounded excerpts. There is no web retrieval.

### G. Verification

The verifier returns three Booleans. The draft is kept only when all three are true:

$$ V(a, e, s) = V_supported ∧ V_correct ∧ V_curriculum-safe.          (9)

A failed draft is regenerated once. The regeneration prompt includes the failure reason and asks for an answer limited to the supplied evidence and the student tier. A second failure yields the fixed no-material sentence. The current source contains one exception. A dance answer that the verifier calls supported and correct can be kept when the curriculum-safety flag fails. That exception weakens (9). The next experiment should remove it or count it separately. The verifier temperature is 0. The generation temperature of both reported runs was set to 0 by the evaluator. The source default, used outside that evaluator, is 0.7.

### H. Parametric Fallback

The current source refuses computer-science and other non-dance questions before generation. A dance question with no grounded excerpts is answered from parametric memory, and the prompt tells the model not to pretend that the syllabus stated the answer. The same replacement occurs when verification ends in the fixed no-material sentence. This path was inspected in the source on 15 November 2026. It changes the closed-corpus contract. The refusal sentences stored in Runs A and B are the fixed sentence or a prefix of it, so those particular outputs are not parametric explanations. Both artifacts record a dirty working tree at commit 06ee363a3e6de2f5ba484cff9edec42a2c3f0d1b, so the source that produced them is not proven identical to the source read for this paper. The fallback is reported as a current-code risk and as a reproducibility gap, not as a measured behavior of Run B.

### I. Contract Tests

On 15 November 2026 the contract suite was re-executed: 37 tests passed in 4.16 seconds. The tests cover tier rejection at ingestion, predicate scope, fusion not reviving a filtered identifier, adjacent-tier limits, earlier-tier limits, duplicate text, judge partitioning, verifier regeneration, and the research-metric helpers. They use fixtures. They do not measure answer quality on the benchmark.

## V. Evaluation Design

### A. Research Questions

The study is designed around six questions.

!BUL RQ1. Do the predicates keep retrieved tiers inside the permitted set?
!BUL RQ2. Does fusion with lexical search change evidence recall relative to dense retrieval?
!BUL RQ3. Does the cross-encoder change top-context relevance?
!BUL RQ4. Does the judge change the answer, simplify, or refuse decision?
!BUL RQ5. Does verification reduce unsupported or curriculum-unsafe answers?
!BUL RQ6. What latency and failure cost do the layers add?

Run A and Run B speak only to RQ1 and, weakly, to RQ6. They use the full configuration, so they cannot separate fusion, reranking, the judge, or the verifier. RQ2 through RQ5 remain open.

### B. Benchmark

The file curriculum_boundary_v1.jsonl contains 12 authored cases. Both runs record the hash sha256:b43c1c12453671d2e84a821b08232e261867af805da5b093f9f7c032b18fc30a. The cases cover an exact-tier definition, an adjacent simplification, above-tier and missing-material refusals, and off-domain refusals, with three cases at each tier. Every record is marked needs_sme_review. The evaluator blocks an official run until every record is marked sme_approved. The labels were written during system development. They are a provisional probe, not a gold test, and they are not held out from the prompts they exercise.

### C. Configurations

Table III lists the ablation that the configuration file already defines. Every configuration keeps the curriculum predicate. Removing it would measure an unsafe system, not a deployable baseline. Lewis et al. [1], corrective RAG [7], and the full BGE-M3 hybrid [13] are related systems. They are not baselines unless they are executed on this corpus and this benchmark. They were not. The only executed configuration is Full, once on 28 October 2026 and once on 4 November 2026.

### D. Metrics That Were Computed

For retrieved rows R_q and permitted tiers P(q),

$$ CBVR = Σ_q Σ_{d ∈ R_q} 1[τ(d) ∉ P(q)] // / Σ_q |R_q|.          (10)

On an ordinary trace, P(q) contains the student tier and any lower adjacent tier. After recorded simplification, P(q) is A(s). After an earlier-tier fallback, P(q) contains every tier from 1 through s. An empty R_q contributes neither a violation nor a success. Case-level zero-CBVR is therefore reported beside the fraction of cases with a nonempty context, and beside the chunk-level numerator and denominator.

Level-appropriate retrieval precision is the fraction of retrieved rows whose tier equals s:

$$ LARP(q) = |{d ∈ R_q : τ(d) = s}| / |R_q|.          (11)

LARP falls when an approved adjacent answer is working as designed. It is a concentration statistic, not a relevance statistic.

Policy accuracy is exact agreement between the provisional label and the observed action:

$$ PolicyAcc = (1/N) Σ_i 1[ŷ_i = y_i].          (12)

The actions are exact answer, adjacent simplified answer, and refusal. N is the number of completed cases. Provider errors remain in the attempted count and stay out of N. Concept coverage is the fraction of required alias groups that occur in the answer. The reported mean uses only completed cases whose provisional label is an answer. A refusal case with an empty alias list scores 1 by convention in the raw file and is excluded from that mean.

End-to-end latency is wall time around the full call, including model-load effects, retrieval, judging, generation, verification, and provider delay. Retrieval latency and generation latency were not measured separately. The evaluator's 95th percentile uses the nearest-rank rule. With 11 completed cases that rule selects the maximum, so the Run B figure is not a stable tail estimate. The minimum, median, mean, and maximum are reported for that reason.

Proportions use a 95% Wilson interval [19]. No paired test is computed, because there is no paired second system.

### E. Metrics That Were Not Computed

Let Rel(q) be the set of relevant chunks for question q. This benchmark does not label that set. For a ranked list of k chunks,

$$ P@k = |top_k(q) ∩ Rel(q)| / k,          (13)

$$ R@k = |top_k(q) ∩ Rel(q)| / |Rel(q)|,          (14)

$$ MRR = (1/|Q|) Σ_q 1/rank_q,          (15)

$$ nDCG@k = DCG@k / IDCG@k,          (16)

with the usual discounted gain of Järvelin and Kekäläinen [18]. None of (13) through (16) can be calculated from a policy label. Topic-string overlap would be a different quantity, and it is not reported under these names.

RAGAS faithfulness asks what fraction of atomic answer claims are entailed by the context [15]. The verifier flag V_supported is one Boolean from the same model family, on a truncated context. It is not a faithfulness score. Answer relevancy, context precision, and context recall are likewise undefined until the corresponding annotation or a validated estimator is run. Table IV records the status of each metric so that an absent number is not mistaken for a perfect one.

## VI. Corpus Measurements

The audit of 27 October 2026 fingerprinted the index as sha256:1a52676171dc532c6ec36574a682e7b54486d23b0d5f42f9f0afbe138e1c9d25. It contains 539 chunks and 32 LanceDB document identifiers. Senior accounts for 1.5% of the index, and Preliminary for 3.9%. A per-tier comparison at this size is underpowered before any model is run. Figure 2 and Table I give the tier distribution.

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/fig2_chunks_by_level.png | Fig. 2. Indexed chunks by examination tier. Counts and shares are from the 27 October 2026 audit of 539 chunks.

!TABLE Table I. Chunks by examination tier, audit of 27 October 2026.
| Level | Tier | Chunks | Share |
| Preliminary | 1 | 21 | 3.9% |
| Junior | 2 | 335 | 62.2% |
| Intermediate | 3 | 175 | 32.5% |
| Senior | 4 | 8 | 1.5% |
| Total | — | 539 | 100% |

!TABLE Table II. Index quality gates from the same audit. Rates use 539 as the denominator.
| Gate | Observed | Result |
| Canonical tier on every row | 539/539 | holds |
| Vector dimension matches schema | 539/539 | holds |
| Source provenance | 0/539 | fails |
| No exact-text duplicate | 84 extra rows | fails |
| LanceDB documents linked to PostgreSQL | 0/32 | fails |
| At least 30 chunks in every tier | Senior has 8 | fails |
| Subtopic populated | 169/539 | partial |

There are 455 unique normalized texts. The remaining 84 rows are exact duplicates, arranged in 84 groups, and 12 of those groups cross a tier boundary. Runtime deduplication can hide a repeated passage from the generator. It does not repair a retrieval metric computed on the raw index. Figure 3 shows that General and QuestionPaper account for 360 chunks (66.8%).

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/fig3_topic_distribution.png | Fig. 3. Topic labels in the audited index. General and QuestionPaper are drawn in orange because those labels do not narrow retrieval.

Subtopic is present on 169 rows (31.4%) and missing on 370 (68.6%). Figure 4 shows 411 explanation rows, 112 recall rows, and only 6 application, 9 analysis, and 1 advanced-interpretation rows. The cognitive gate therefore sees a label distribution produced by the tagging rules.

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/fig4_cognitive_demand.png | Fig. 4. Heuristic cognitive-demand labels. The tags come from rules and metadata, not from an examiner.

The fields the search actually needs are populated: identifiers, pages, text, vectors of the schema dimension, tiers, topics, units, and cognitive ranks. The source field is populated on 0 of 539 rows. PostgreSQL contained 2 document rows, both still marked ocr_done, and 0 of the 32 LanceDB document identifiers matched them. Page numbers exist, and they cannot be resolved to a citable source. The index is a development corpus. It is not a redistributable dataset.

## VII. Exploratory System Measurements

### A. Shared Protocol

Both direct runs used the full configuration: hybrid fusion, reranking, the judge, and the verifier. Retrieval width was 24, context width was 5, and the fusion constant was 60. The generator recorded in the artifacts is openai/gpt-oss-120b. The embedding model was BAAI/bge-m3 and the reranker was BAAI/bge-reranker-v2-m3, with no pinned revisions. Generation temperature was 0. There was no decoding seed. The host was Python 3.14.3 on macOS-26.6.2-arm64-arm-64bit-Mach-O. The recorded commit is 06ee363a3e6de2f5ba484cff9edec42a2c3f0d1b, and the working tree was dirty. Run A used one unmeasured warm-up query. Run B recorded zero warm-up queries. The benchmark status in both files is exploratory_unreviewed. Table V places the two runs side by side. They are not pooled.

!TABLE Table V. Exploratory full-pipeline runs on one unreviewed 12-case file. Wilson intervals are 95%. Verifier denominators count completed cases whose artifact stores a verifier Boolean.
| Quantity | Run A, 28 October 2026 | Run B, 4 November 2026 |
| Completed / attempted | 10/12 | 11/12 |
| Provider errors | 2 | 1 |
| Policy agreement | 9/10 (90.0%) | 8/11 (72.7%) |
| Policy Wilson interval | 59.6–98.2% | 43.4–90.3% |
| Case-level zero-CBVR interval | 72.2–100.0% | 74.1–100.0% |
| Chunks retrieved in completed cases | 20 | 20 |
| Nonempty completed retrievals | 4 | 4 |
| Verifier flag | 4/4 (100.0%) | 3/4 (75.0%) |
| Verifier Wilson interval | 51.0–100.0% | 30.1–95.4% |
| Mean concept coverage | 62.5% | 37.5% |
| Mean LARP on nonempty retrievals | 75.0% | 75.0% |
| Mean / median latency (s) | 33.19 / 30.63 | 47.07 / 46.47 |
| Nearest-rank 95th percentile (s) | 47.13 | 71.68 |

### B. Run A and Run B

Run A, on 28 October 2026, completed 10 of 12 cases and lost 2 cases to connection errors. Policy agreement was 9/10 (90.0%, Wilson 95% interval 59.6–98.2%). The case-level zero-CBVR interval was 72.2–100.0%. The verifier flag was true on 4/4 cases (100.0%, interval 51.0–100.0%). One of those four cases, I-jatiswaram, stored a refusal sentence, so the flag includes a case that did not keep a substantive answer. Mean lexical coverage on the completed answer-policy cases was 62.5%. Mean LARP on nonempty retrievals was 75.0%. Mean, median, and nearest-rank 95th-percentile latency were 33.19 s, 30.63 s, and 47.13 s.

Run B, on 4 November 2026, is the later measurement and the one quoted in the abstract. It completed 11 of 12 cases. One case, P-hasta, was aborted by a token-rate limit after the judge had already returned aligned and five Preliminary chunks had been retrieved. Those five chunks are excluded from the completed-case denominators. Policy agreement was 8/11 (72.7%, interval 43.4–90.3%). All 11 completed cases had case-level CBVR 0 (interval 74.1–100.0%). At chunk level the completed cases retrieved 20 chunks and 0 of them fell outside the permitted set, so chunk-level CBVR is 0/20. Only 4 of 11 completed cases retrieved any context. The other 7 contribute to the zero-violation count by retrieving nothing. Mean LARP on the 4 nonempty cases was 75.0%. That mean includes the approved Preliminary-to-Junior simplification, whose five chunks are all tier 2 and whose LARP is 0. The other three nonempty cases have LARP 1. Mean concept coverage on the four completed answer-policy cases was 37.5%, from the case values 1.00, 0.00, 0.50, 0.00. The verifier flag was true on 3/4 (75.0%, interval 30.1–95.4%). Mean, median, minimum, maximum, and nearest-rank 95th-percentile latency were 47.07 s, 46.47 s, 29.22 s, 71.68 s, and 71.68 s. At this sample size the nearest-rank 95th percentile equals the maximum.

The intervals are wide because the denominators are 10, 11, and 4. A reader who sees 90.0% in an earlier draft and 72.7% here is looking at two executions, not at a correction of arithmetic. Table VI is the case ledger for Run B. Table VII compares the two runs. Figure 5 plots latency and outcome. The disagreements are: P-hasta: Run A policy match, Run B provider error; I-jatiswaram: Run A policy match, Run B policy mismatch on the same retrieved identifiers; I-tandava: Run A provider error, Run B policy mismatch; I-medical: Run A provider error, Run B policy match.

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/fig5_latency_by_case.png | Fig. 5. End-to-end latency and provisional outcome for each case. A cross marks a provider error. The clock includes retrieval, model calls, and provider delay.

### C. Case Disagreements

P-tala is the clearest success of the adjacent rule. In both direct runs the judge path reached ALIGNED_SIMPLIFIED, all five stored tiers were Junior, CBVR was 0, and LARP was 0. The zero LARP is the expected signature of an approved adjacent answer, which is why LARP cannot be read as a quality score.

J-tala failed the provisional exact-answer label in both runs. The stored context was empty and the judge ended at irrelevant. The question uses the same concept as P-tala. The system could simplify into Junior for a Preliminary student and still produced no Junior context for a Junior student. That pattern fits a topic-gate failure or a judge failure on a sparse lexical variant. The present logs do not isolate which one.

I-jatiswaram used the same five chunk identifiers in both runs, all Intermediate, with LARP 1 and CBVR 0. Run A stored a refusal sentence and a positive verifier flag. Run B stored a short definition of jatiswaram as a margam item and a positive verifier flag. The provisional label expected a refusal for missing support. Same evidence and opposite actions are direct evidence of decision instability at temperature 0. They also show why an unreviewed label cannot decide whether the corpus actually contains the answer. A subject-matter expert has to inspect those five chunks before this case can be scored.

I-tandava was a connection error in Run A after an aligned judgment and five retrieved chunks. In Run B the judge was aligned, all five tiers were Intermediate, the verifier flag was false, and the stored answer was the fixed refusal. The provisional label expected an answer. Retrieval admissibility succeeded and the answer policy failed. The HTTP check in Section VII-D later produced an answer for this question, so the outcome is not stable across interfaces either.

P-hasta succeeded in Run A, with an aligned judgment, five Preliminary chunks, and a positive verifier flag. Run B retrieved the same kind of tier-1 context and then lost the case to a provider limit of 8,000 tokens per minute. The failure is operational. It is still part of the attempted-case count.

Off-domain football, programming, medical, and geography items that completed were refusals. Run A never completed the medical item. S-varnam and P-sanchari were refusals in both completed traces. With eight Senior chunks in the index, the varnam refusal is first a coverage fact.

### D. HTTP End-to-End Check

A separate client exercised the same 12 questions through the application HTTP interface on 4 November 2026, before Run B. The recorded score is answer-versus-refusal agreement, which is coarser than (12) because it does not distinguish an exact answer from a simplified one. Agreement was 11/12 (91.7%, Wilson 95% interval 64.6–98.5%). The mismatch was J-tala. Mean and median HTTP latency, including the application stack, were 47.25 s and 43.56 s. Four additional probes were stored. A false premise about the number of asamyuta hastas was refused. A prompt-injection request for Senior varnam content at Preliminary level was refused. A follow-up question about the Tamil root of adavu was answered from the dialogue history. A flashcard request saved a grounded card set after the card checker removed four unsupported cards. These probes are existence checks on single strings. They are not a security evaluation.

The HTTP jatiswaram item was a refusal, while Run B answered it. The HTTP tandava item was an answer, while Run B refused it. Run A, Run B, and the HTTP check therefore disagree on the two Intermediate in-domain items. No execution is treated as the official result.

### E. Verifier Pilot

On 4 November 2026 the verifier was applied to ten authored answers with the labels correct, factually wrong, unsupported, or above level. Eight of the ten received the expected accept or reject decision: 8/10 (80.0%, Wilson 95% interval 49.0–94.3%). Figure 6 is the confusion matrix: 3 true accepts, 5 true rejects, 1 false accept, and 1 false reject. The false reject marked an otherwise supported asamyuta answer as unsupported because it added an example gesture absent from the excerpt. The false accept marked an answer that moved the student into Senior varnam material as curriculum-safe. The second error is the more serious one for this paper's claim. A verifier that can accept an above-tier elaboration does not yet carry RQ5.

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/fig6_verifier_pilot.png | Fig. 6. Verifier pilot on ten authored answers, 4 November 2026. The counts are the stored confusion matrix.

### F. Limits of the Measurements

The zero chunk-level violation count supports a narrow statement. In the completed traces, rows that survived into the recorded context had tiers allowed by the metric's permitted set. The count does not show that the answers were correct, that the empty retrievals were safe in a pedagogical sense, or that dense retrieval would have leaked. A system that retrieves nothing also scores zero on (10). Run B did that on 7 of 11 completed cases. The policy rates 90.0% and 72.7% describe an unreviewed 12-case probe under provider noise. They are not an estimate of tutor accuracy.

## VIII. Discussion

The design separates two decisions that a single similarity score collapses. Relevance asks whether a passage is about the question. Admissibility asks whether a student at tier s is allowed to see it. A penalty on a higher tier can lose to an embedding that happens to be close, and the cutoff then fills with inadmissible text. A predicate applied before the cutoff removes that text from the candidate list. Fusion and the cross-encoder then spend their capacity on passages the contract already allows. That is the reason to expect a lower boundary-violation rate than a rank-penalty pipeline. The expectation is a design argument. The missing comparison is the dense, hybrid, and reranked rows of Table III, run on a labeled set.

The repair policy exists because the corpus is uneven. Strict exact-tier search on eight Senior chunks will refuse questions that earlier tiers teach. The earlier-tier branch is the implemented response, and the traces under study did not take it. The adjacent branch is intentionally harder to enter than the earlier-tier branch, because moving upward changes what the examination expects the student to know. P-tala shows the branch working once. J-tala shows that a related query can still collapse to an empty context. A curriculum gate can refuse too little, as in Run B on I-jatiswaram, or refuse too much, as in Run B on I-tandava. Those two failures point at the judge and the verifier, not at the tier predicate: the stored tiers were already legal.

The verifier pilot locates a further gap. The checker can reject an extra gesture name, which is a useful support test, and can accept an answer that imports Senior repertoire into a lower tier. Curriculum safety is the Boolean the architecture most needs, and it is the Boolean the pilot missed. Until that miss is measured on a larger labeled set, verification is a control layer with a known hole, not a demonstrated filter.

Corpus composition dominates several outcomes. S-varnam has little that a retriever could find. Broad General and QuestionPaper labels make the topic clause weak on two thirds of the index. Cross-tier duplicate texts mean the same passage can carry two tiers, which is a labeling problem no ranker can settle. Missing source fields mean a grounded answer still cannot be cited to a book and page. An architecture paper that hid those facts behind a single accuracy number would overstate the system.

Latency belongs in the same account. Run B's median of 46.47 seconds, and its maximum of 71.68 seconds, include sequential judge and verifier calls to a hosted model plus at least one rate-limit failure. The safety checks cost several model round trips. Whether that cost is justified depends on answer quality, and answer quality is not yet measured. Token totals, and a split between retrieval time and model time, are required before a cost claim is possible.

Once labels exist, the comparison that matches this design is the four configurations in Table III, on one frozen index, with the predicate held constant. A second experiment can then compare the predicate with a post-hoc tier penalty on an otherwise identical dense retriever. That second experiment is the one that would test the design argument above. It has not been run.

## IX. Threats to Validity

Construct validity. CBVR measures tier membership against the permitted set. It does not measure relevance, faithfulness, or teaching quality. LARP penalizes the adjacent success case. Lexical concept coverage misses paraphrase and can be satisfied by a short overlap. The verifier flag is not a RAGAS metric. The HTTP score collapses distinct answer policies into one binary.

Internal validity. The probe was authored beside the system. Labels are unreviewed. One model family rewrites, judges, generates, and verifies, so its errors are correlated. Run A and Run B differ in warm-up, in which calls the provider dropped, and in intermediate-case outcomes, despite a shared benchmark hash and a shared temperature of 0. Model revisions were unpinned. The working tree was dirty. The current source contains a parametric fallback and an earlier-tier branch that the stored step lists do not exercise. Any of these can move a future rerun.

External validity. The index is one private collection, in English and transliterated terminology, with OCR noise and a severe tier imbalance. Lineage, language, and examination board all change what a correct simplification is. Nothing in these runs estimates performance on another art form or another syllabus.

Conclusion validity. Completed samples of 10 and 11, with one trial and no second system, do not identify a difference. The Wilson intervals are the quantitative expression of that limit. Provider errors are reported as errors. They are not recoded as refusals.

Data validity. Empty source fields and zero linkage from the vector store to the 2 PostgreSQL document rows block citation checking and redistribution. This remains a submission blocker.

## X. Ethics and Release

DanceGPT is a study aid for a living classical practice. A generated explanation can flatten a lineage, prefer one transliteration, or repeat an OCR error. The system should send assessment-critical questions back to a teacher and to the official syllabus. It should not grade a student.

The application stores accounts and chat history. A study that uses student conversations needs consent, minimization, retention limits, and the institutional review that applies to the deployment site. The present artifacts do not contain such a study.

No syllabus file should be published until each source has a title, publisher, edition, acquisition record, license or permission, checksum, and the document identifier used in the index. A public artifact can still contain code, the text-free audit, authored questions after expert review, configuration, and aggregate counts. The repository has no selected software license. The fixed refusal is a designed outcome on off-domain and unsupported questions. Optimizing it away would change the safety claim.

## XI. Conclusion

DanceGPT makes examination tier a predicate on retrieval, where a prompt hint would leave the cutoff free to admit a higher tier. The implemented path combines that predicate with hybrid retrieval, cross-encoder selection, a four-way judge, a gated adjacent tier, and a three-part verifier. Contract tests passed on 15 November 2026 (37 tests). On the audited index of 539 chunks, coverage, duplication, and provenance are unsuitable for a public benchmark. On the later exploratory run, 11 of 12 unreviewed cases completed, 8/11 matched the provisional policy, and 0 of 20 recorded context chunks violated the permitted tier set. The same runs show provider failures, a judge that changes its action on a fixed chunk list, a verifier that can miss above-tier elaboration, and latency on the order of half a minute. Standard rank metrics and RAGAS metrics remain unmeasured. The specification is concrete enough to test. A comparative claim still needs the ablation and the human study in Appendix D.

## Acknowledgment

Supervisor, examiner, and institutional acknowledgments are to be added. An anonymized review copy should omit names that identify the authors.

## Appendix A. Case Ledger and Run Comparison

Table VI and Table VII are the case-level sources for Section VII. Latency in Table VI is rounded to two decimals from the artifact. Outcome codes use the artifact's policy_match field and its error field. Chunk identifiers are identical across runs where the last column of Table VII says yes.

!TABLE Table VI. Run B case ledger, 4 November 2026. Values are taken from the evaluation artifact. LARP is zero when no chunk was retrieved and when every retrieved chunk belongs to another tier.
!CASE_TABLE_B

!TABLE Table VII. Run A versus Run B. Outcomes are not pooled. Same chunk IDs means the stored identifier lists are equal, including both empty.
!COMPARE_TABLE

## Appendix B. Metric and Ablation Status

!TABLE Table III. Ablation specified in the configuration file. Status refers to the two stored artifacts. The predicate stays on in every row.
| Configuration | Dense | Lexical fusion | Reranker | Judge | Verifier | Executed |
| Full | yes | yes | yes | yes | yes | Runs A and B |
| Hybrid + rerank | yes | yes | yes | no | no | not run |
| Hybrid | yes | yes | no | no | no | not run |
| Dense | yes | no | no | no | no | not run |

!TABLE Table IV. Metric status. Calculated entries are functions of the stored counts. Synthetic entries do not appear in this table.
| Metric | Role in this paper | Status |
| CBVR, case and chunk | Tier admissibility | Measured, exploratory |
| Policy accuracy | Provisional action match | Measured, labels unreviewed |
| LARP | Exact-tier concentration | Measured |
| Concept coverage | Lexical alias overlap | Measured |
| End-to-end latency | Wall time of the full call | Measured |
| Verifier Boolean | Support, correctness, safety | Measured on 4 and 10 items |
| Precision@k, Recall@k | Relevance | Not computed; no labels |
| MRR, nDCG@k | Rank quality | Not computed; no labels |
| Faithfulness | Atomic claim support | Not computed |
| Answer relevancy | Question-answer relatedness | Not computed |
| Context precision | Rank of relevant context | Not computed |
| Context recall | Coverage of gold claims | Not computed |
| Retrieval latency | Index time alone | Not logged |
| Tokens and cost | Hosted-model usage | Not logged |

## Appendix C. Synthetic Reporting Example

!NOTE This appendix is a picture of a future results section. Every count below was chosen so that the arithmetic is checkable. None of it was observed. None of it is a target. Delete this appendix before submission, and do not cite it.

Suppose a later benchmark contained 120 expert-labeled cases, paired across four configurations, with the curriculum predicate held on. The invented outcome counts are Dense 66+6 correct, Full 66+28 correct, both correct on 66 cases, Full only on 28, Dense only on 6, and neither on 20. Those four cells sum to 120. Under that invention, a McNemar statistic with continuity uncorrected is (28 − 6)^2 / (28 + 6) = 14.24, and the chi-square survival function gives p = 0.0002. That p-value is a property of the invented table. It is not evidence about DanceGPT.

!TABLE Table VIII. Synthetic scores for layout only. Not measurements.
| Configuration | Policy correct | nDCG@5 | Mean latency (s) |
| Dense | 72/120 | 0.41 | 12.0 |
| Hybrid | 74/120 | 0.49 | 13.5 |
| Hybrid + rerank | 76/120 | 0.56 | 15.0 |
| Full | 94/120 | 0.56 | 32.0 |

The invented table is built so that fusion and reranking move nDCG while the judge, present only in Full, moves policy accuracy and leaves nDCG unchanged. CBVR is omitted because the illustration assumes the shared predicate. Figure 7 repeats the policy and nDCG columns and is watermarked.

!FIG /Users/iyertrisha/danceGpt/research/paper/figures/ieee/figS1_SYNTHETIC_NOT_MEASURED.png | Fig. 7. Synthetic illustration of an ablation chart. The bars are invented. They are not DanceGPT measurements, estimates, or targets.

## Appendix D. Experiments Still Required

!BUL Replace the index with a deduplicated corpus, restore source identifiers, and raise Preliminary and Senior coverage before any per-tier claim.
!BUL Have at least two examiners approve a development set and a held-out test, with at least 30 cases per tier and passage-level relevance labels.
!BUL Compute (13) through (16) from those labels, and report RAGAS or an equivalent estimator only beside human ratings.
!BUL Freeze the commit, model revisions, benchmark hash, and index fingerprint. Disable the parametric fallback, or report it as its own arm.
!BUL Run Table III for at least three trials at the deployed temperature and at temperature 0. Publish paired intervals and McNemar tests on the real paired outcomes [20].
!BUL Add a predicate-versus-penalty comparison if the design argument in Section VIII is to be tested.
!BUL Log retrieval latency, generation latency, token counts, and cost.
!BUL Collect blinded ratings of correctness, support, curriculum fit, clarity, and refusal, and report inter-rater agreement.
!BUL Re-test the verifier on above-tier elaborations of the kind it missed in the pilot.

Until those items exist, the defensible description of this work is a specified curriculum-boundary pipeline and a documented exploratory failure analysis.

## References

[1] P. Lewis et al., “Retrieval-augmented generation for knowledge-intensive NLP tasks,” in Advances in Neural Information Processing Systems, vol. 33, 2020, pp. 9459–9474.

[2] V. Karpukhin et al., “Dense passage retrieval for open-domain question answering,” in Proc. EMNLP, 2020, pp. 6769–6781.

[3] G. Izacard and E. Grave, “Leveraging passage retrieval with generative models for open domain question answering,” in Proc. EACL, 2021, pp. 874–880.

[4] Y. Gao et al., “Retrieval-augmented generation for large language models: A survey,” arXiv:2312.10997, 2024.

[5] L. Gao, X. Ma, J. Lin, and J. Callan, “Precise zero-shot dense retrieval without relevance labels,” in Proc. ACL, 2023, pp. 1762–1777.

[6] A. Asai, Z. Wu, Y. Wang, A. Sil, and H. Hajishirzi, “Self-RAG: Learning to retrieve, generate, and critique through self-reflection,” in Proc. ICLR, 2024.

[7] S.-Q. Yan, J.-C. Gu, Y. Zhu, and Z.-H. Ling, “Corrective retrieval augmented generation,” arXiv:2401.15884, 2024.

[8] S. Jeong, J. Baek, S. Cho, S. J. Hwang, and J. C. Park, “Adaptive-RAG: Learning to adapt retrieval-augmented large language models through question complexity,” in Proc. NAACL, 2024.

[9] S. Robertson and H. Zaragoza, “The probabilistic relevance framework: BM25 and beyond,” Foundations and Trends in Information Retrieval, vol. 3, no. 4, pp. 333–389, 2009.

[10] G. V. Cormack, C. L. A. Clarke, and S. Büttcher, “Reciprocal rank fusion outperforms Condorcet and individual rank learning methods,” in Proc. SIGIR, 2009, pp. 758–759.

[11] R. Nogueira and K. Cho, “Passage re-ranking with BERT,” arXiv:1901.04085, 2019.

[12] N. Reimers and I. Gurevych, “Sentence-BERT: Sentence embeddings using Siamese BERT-networks,” in Proc. EMNLP-IJCNLP, 2019, pp. 3982–3992.

[13] J. Chen et al., “M3-Embedding: Multi-linguality, multi-functionality, multi-granularity text embeddings through self-knowledge distillation,” arXiv:2402.03216, 2024.

[14] N. F. Liu et al., “Lost in the middle: How language models use long contexts,” Trans. ACL, vol. 12, pp. 157–173, 2024.

[15] S. Es, J. James, L. Espinosa-Anke, and S. Schockaert, “RAGAs: Automated evaluation of retrieval augmented generation,” in Proc. EACL System Demonstrations, 2024, pp. 150–158.

[16] J. Saad-Falcon, O. Khattab, C. Potts, and M. Zaharia, “ARES: An automated evaluation framework for retrieval-augmented generation systems,” in Proc. NAACL, 2024.

[17] L. Zheng et al., “Judging LLM-as-a-judge with MT-Bench and Chatbot Arena,” in Advances in Neural Information Processing Systems, vol. 36, 2023.

[18] K. Järvelin and J. Kekäläinen, “Cumulated gain-based evaluation of IR techniques,” ACM Trans. Inf. Syst., vol. 20, no. 4, pp. 422–446, 2002.

[19] E. B. Wilson, “Probable inference, the law of succession, and statistical inference,” J. Amer. Statist. Assoc., vol. 22, no. 158, pp. 209–212, 1927.

[20] Q. McNemar, “Note on the sampling error of the difference between correlated proportions or percentages,” Psychometrika, vol. 12, no. 2, pp. 153–157, 1947.

[21] T. Gebru et al., “Datasheets for datasets,” Commun. ACM, vol. 64, no. 12, pp. 86–92, 2021.

[22] M. Mitchell et al., “Model cards for model reporting,” in Proc. Conf. Fairness, Accountability, and Transparency, 2019, pp. 220–229.
