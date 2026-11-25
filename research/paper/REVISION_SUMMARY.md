# Revision summary

This file accompanies `DanceGPT_IEEE_Revised.docx`. It separates editorial changes from open experimental gaps. Appendix C of the manuscript is synthetic. Nothing in that appendix is a DanceGPT measurement.

## Major technical and structural changes

- Replaced the single 28 October 2026 headline (9/10, 90.0%) with two unpooled runs. The abstract now quotes the later run: 8/11 policy agreement (72.7%, Wilson 95% interval 43.4–90.3%) and 0/20 chunk-level tier leaks.
- Corrected the retrieval description to match the source: LanceDB full-text search under the predicate, BM25 only as a dense-pool fallback, the level penalty discarded, and pre-filtering attempted with a client fallback.
- Added the BM25 formula actually implemented, 1-indexed reciprocal rank fusion, the cognitive ceiling, and the verifier conjunction.
- Documented the parametric dance fallback and the earlier-tier branch as current-source behavior. The stored refusal strings and judge steps do not show those branches firing in Runs A and B. The dirty tree is stated as a reproducibility gap.
- Added an explicit metric ledger. Precision@k, recall@k, MRR, nDCG, faithfulness, answer relevancy, context precision, context recall, retrieval latency, and token counts are marked not computed.
- Added the HTTP check (11/12, 91.7%) and the verifier pilot (8/10, 80.0%) as separate protocols, including the pilot's false accept of above-tier elaboration.
- Rebuilt the figures from the audit and the two evaluation files. The ablation chart is watermarked and confined to Appendix C.
- Reported the contract suite re-executed on 15 November 2026: 37 passed in 4.16 seconds.
- Removed comparative-superiority language. The discussion explains why a pre-retrieval predicate is designed to block tier leaks, and it states that the comparison has not been run.
- Set the manuscript in IEEE conference form: US Letter, Times New Roman, a full-width title block, two-column body text, and wide figures and tables spanning both columns. Author names remain unset.

## Experimental weaknesses that remain

- Twelve unreviewed cases, one trial, and provider errors. The policy interval on Run B is 43.4–90.3%.
- No executed ablation, so no evidence that fusion, reranking, the judge, or the verifier changes any score.
- No relevance labels, so rank metrics and RAGAS metrics cannot be computed honestly.
- Run B retrieved context on only 4 of 11 completed cases. Zero CBVR is then automatic for the empty cases.
- The same five jatiswaram identifiers produced a refusal in Run A and an answer in Run B.
- The verifier pilot accepted an above-tier elaboration (1 false accept in 8/10).
- Corpus: Senior 8 chunks, 84 duplicate rows, 12 cross-tier duplicate groups, source provenance 0/539, PostgreSQL linkage 0/32.
- End-to-end latency only. No retrieval latency, token count, or cost.
- Dirty commit 06ee363a3e6de2f5ba484cff9edec42a2c3f0d1b, unpinned embedding and reranker revisions, and a current source that can leave the closed corpus through a parametric fallback.
- One model family judges itself. No blinded human ratings and no inter-rater agreement.
- Rights to the syllabus scans are unresolved, so the corpus cannot be redistributed.

## Additional experiments that would materially strengthen the paper

1. Rebuild a provenance-complete, deduplicated index with usable Preliminary and Senior coverage.
2. Collect examiner-approved development and held-out sets, at least 30 cases per tier, plus passage relevance labels.
3. Run the four-row ablation for at least three trials and publish paired intervals. Add a predicate-versus-penalty arm if the design claim is to be tested.
4. Compute precision@k, recall@k, MRR, and nDCG from the new labels. Estimate faithfulness and context metrics only beside human ratings.
5. Log split latency, tokens, and cost. Pin model revisions and freeze a clean commit with the fallback disabled or separately reported.
6. Blind at least two examiners to score correctness, support, curriculum fit, clarity, and refusal.
7. Re-test curriculum safety on above-tier elaborations of the kind the pilot missed.

## Figure files

Measured figures are in `research/paper/figures/ieee/`. `figS1_SYNTHETIC_NOT_MEASURED` belongs only to Appendix C.
