# Milestone 2 — Consolidated testing report
**12 December 2026 | Tested new implementation snapshot: cd2429e**

## Executive summary
Initial regression infrastructure is operational. The latest verified regression run (20261212T050333358083Z) contains 68 cases: 49 passed, 14 failed and 5 skipped. Among 63 executed cases, 77.78% passed. This is a test-suite pass rate, not agent accuracy. No application source changes were made in the testing workflow.

## Customer simulation
New implementation: existing tests 19/19; independent contract 7/10; tone 2/7. Demo benchmark: 36 conversations, 288 turns, all executed successfully; 84 duplicate turns (29.17%). Defect categories: invalid hidden clue accepted, non-object JSON raises uncontrolled exception, arbitrary emotion label accepted, negation-insensitive tone scoring, missed dismissive language. Demo results do not establish live OpenAI quality. Earlier live baseline: 96/96 turns, mean latency 1.521 s; different implementation, not a direct comparison.

## Sentiment and intention
30 synthetic benchmark messages; earlier held-out 25 cases yielded intent accuracy 68% and sentiment accuracy 88% (including execution failure). Persona polarity invariance 15/15, contextual accuracy 2/4. New standalone agent not located in inspected snapshot. Contract validator 13/13 passed; five agent-facing tests skipped. Emotion, frustration and trend accuracy remain unmeasured for the new agent.

## Knowledge recommendation
Frozen retrieval benchmark: 50 questions, 45 answerable, 23 indexed chunks. Hit@1 71.11%, Hit@3 95.56%, Hit@5 97.78%, MRR 0.823, mean retrieval 1.018 s. Context experiment Hit@3 5/5 with history, small sample. All five unanswerable raw retrieval queries returned chunks; threshold experiment was exploratory.

New generation benchmark (20261212T051112338398Z): 50/50 successful and nonempty, mean 6.668 s. Corrected citation evaluation: 129/130 valid identifiers (99.23%), 47/50 responses with valid references, 45/45 answerable responses with valid references, strict format compliance 0%. Five of five unanswerable responses had heuristic abstention signals; two also contained valid references. Citation identity does not establish factual support or correct abstention. Generation alone exceeds the suggested five-second combined analysis/retrieval target.

Independent RAG tests 4/10 passed; client tests 4/4. Six observed defensive-check failures: fabricated citation, missing citation, unsupported claim, empty output, irrelevant mock extraction, provider exception propagation at chain level. Mock injection establishes missing checks, not live hallucination frequency. Backend client preserves chunks but does not expose summary through that interface.

## Method and limitations
Python, pytest, pytest-asyncio, JSONL/CSV, pandas, scikit-learn, Groq, Pinecone, NVIDIA embeddings, BM25 and hybrid retrieval. Separate offline contracts, live benchmarks and human review. Preserve raw evidence and versioned commits. Initial RAG generation run failed due to adapter status mismatch; corrected before successful benchmark. Initial citation parser missed chunk-only references; rescored without API calls. Updated reusable parser syntax-checked but not yet rerun locally. Synthetic labels and relevance mappings need independent review. Live simulator, standalone sentiment benchmark, independent ratings and end-to-end integration remain pending. Framework delivery is not production acceptance.
