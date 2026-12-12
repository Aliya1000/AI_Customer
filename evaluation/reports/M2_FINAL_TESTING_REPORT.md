# Milestone 2 — Final Testing Contribution

**Project:** AI Customer Support Coaching Assistant — Infosys Springboard  
**Testing phase:** 12 December 2026  
**Testing branch:** `milestone2-testing-final`  
**Published evidence commits:** `0d46e6c`, `7e511a2`

## 1. Scope and methodology
Independent functional, contract, robustness, retrieval and API integration testing was performed using Python, pytest, FastAPI TestClient, SQLAlchemy, isolated SQLite, pandas, scikit-learn, Groq, Pinecone and NVIDIA embeddings. Evaluation scripts and evidence were maintained separately from application code. The baseline and newer agent implementations were evaluated separately. The newer simulator and RAG implementation were examined at main commit `cd2429e`; the standalone sentiment implementation was tested at feature commit `8e09b7d`. The latter implementation is not merged into the testing branch.

## 2. Customer simulation agent
| Evaluation | Result |
|---|---|
| Earlier live baseline | 96/96 customer turns executed; mean latency 1.52 s |
| New simulator existing unit tests | 19/19 passed |
| Independent contract tests | 7/10 passed |
| Demo tone tests | 2/7 passed |
| New simulator demo evaluation | 36 conversations, 288/288 turns executed |
| Duplicate demo responses | 84/288 (29.17%) |

Observed risks: acceptance of invalid hidden clues and arbitrary emotion labels, unhandled non-object JSON, negation-insensitive tone scoring and incomplete dismissive-language detection. Demo execution does not establish live OpenAI behaviour or conversational quality. The baseline live results must not be attributed to the new simulator.

## 3. Sentiment and intention analysis agent
| Evaluation | Result |
|---|---|
| Synthetic benchmark | 30 messages |
| Intent accuracy (coarse taxonomy mapping) | 11/30 (36.67%) |
| Sentiment accuracy | 17/30 (56.67%) |
| Emotion accuracy | 15/30 (50%) |
| Frustration MAE | 2.50 points |
| Frustration within one point | 14/30 (46.67%) |
| Edge and control cases | 5/12 passed |
| Corrected API integration suite | 8/10 passed |

Observed risks: negation, sarcasm, refund-status distinction, historical intent dominance, fixed frustration intensity, historical escalation triggers and recent trend detection. API tests verified session isolation, schema, persistence and POST/GET consistency. The corrected suite supersedes the initial 6/10 result, which contained two incorrect test assumptions about initial session messages. Remaining failures concern recent emotional recovery and partial message persistence after injected analysis failure. Atomic rollback and recent-trend behaviour are proposed acceptance criteria requiring team agreement. Benchmark labels have not been independently reviewed.

## 4. Knowledge recommendation agent
| Evaluation | Result |
|---|---|
| Retrieval benchmark | 50 queries: 45 answerable, 5 unanswerable |
| Hit@3 (answerable queries) | 43/45 (95.56%) |
| Hit@5 (answerable queries) | 44/45 (97.78%) |
| Mean reciprocal rank | 0.823 |
| Mean retrieval latency | 1.02 s |
| Contextual Hit@3 | 3/5 without history; 5/5 with history in follow-up experiment |
| Independent RAG contract tests | 4/10 passed |
| Live summary generation | 50/50 executed |
| Valid citation identifiers | 129/130 (99.23%) |
| Required citation format compliance | 0/130 (0%) |
| Unanswerable abstention signals | 5/5 |
| Mean generation latency | 6.67 s |

Observed risks: fabricated or missing citations, unsupported claims, empty summaries, mock-mode failure to abstain, and propagated provider exceptions in controlled tests. Raw retrieval returned chunks for all five unanswerable questions. Citation identifier validity is not evidence of factual correctness or citation support. Abstention signals are heuristic, not independently verified. Generation was tested with frozen retrieved chunks; latency is not a combined end-to-end measurement. Top-k metrics were compared using ranked results; chunk sizes were not varied.

## 5. Evidence and reproducibility
Detailed scripts, datasets, metrics, JSON/JSONL outputs, XML test reports and component reports are retained under `evaluation/`. See `M2_CONSOLIDATED_REPORT.md`, `new_simulator_defect_report.md`, `rag_defect_report.md`, `standalone_sentiment_report.md` and `sentiment_api_integration_report.md` in `evaluation/reports/`. The sentiment tests require the corresponding feature implementation. The earlier regression runner recorded 49 passes, 14 failures and 5 skips across 68 tests; this is a separate run, not an aggregate of all experiments.

## 6. Outstanding validation and handover
- Live validation of the new OpenAI simulator: blocked by unavailable authorized API access.
- Independent human ratings of simulator quality and RAG factual correctness, completeness and faithfulness: pending. Existing review datasets are available; an optional consolidated review preparation script was abandoned after identifier-matching errors.
- Combined three-agent end-to-end validation and parallel latency measurement: pending integrated implementation.
- Regression testing after developer fixes: pending.

**Conclusion:** The current testing contribution is ready for submission and developer handover. It identifies reproducible risks and provides quantitative evidence across all three agent areas. It is not a certification that Milestone 2 is fully validated or production-ready. No application fixes or feature merges are included in this testing contribution.
