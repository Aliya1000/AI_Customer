# Milestone 2 — Preliminary Agent Testing Report

## Scope
Infosys Springboard — AI Customer Support Coaching Assistant. Evaluation of existing baseline components and preparation of reusable tests for the three planned agents. Final teammate-developed agents are not yet available; this is not final acceptance testing.

## Methodology
Python, pytest, pandas, NumPy, scikit-learn, Pydantic, Groq LLM API, NVIDIA embeddings, Pinecone, BM25 hybrid retrieval and JSON/CSV benchmarks. Live-only backend tests, synthetic ground truth, structured output checks, latency measurement, error analysis and preliminary manual review. Application agent logic was not modified.

## Results
| Component | Preliminary results |
|---|---|
| Simulator | 6/6 pilot calls and 16/16 multi-turn calls successful; two eight-turn conversations; mean multi-turn latency 0.968 s |
| Intent | Held-out 25-case subset: accuracy 68%, macro F1 0.777, label coverage 72% |
| Sentiment | Held-out subset: accuracy 88%, macro F1 0.957, coverage 88%; one shared execution failure |
| Robustness | 19/19 calls executed; polarity 15/15, context intent 2/4 |
| Retrieval | 50/50 executions; 45 answerable: Hit@3 95.56%, Hit@5 97.78%, MRR 0.823, Precision@5 24.44%, complete evidence@5 97.78%; mean latency 1.018 s |
| Context retrieval | Five questions: raw Hit@3 60%, history concatenation 100%, rewrite with history 100%; first rewrite run used rule fallback after authentication errors; latest run had no such warnings |
| Recommendation generation | 7/7 executions; preliminary manual assessment 4 pass, 2 partial, 1 fail; mean combined generation latency 20.076 s, maximum 45.821 s |

## Findings and recommendations
- Simulator: investigate termination state, repeated escalation, turn numbering and emotional adaptation. Complete independent ratings and full scenario/persona benchmark.
- Sentiment/intent: enforce fixed labels; add explicit emotion, frustration and trend fields; improve contextual intent; investigate rate limits. Normalization is external to agent; synthetic labels need independent review.
- Retrieval: all five unanswerable queries returned chunks; context-dependent Hit@3 was 60% without history. Include history and validate abstention. Exploratory query-level threshold 0.225 rejected 5/5 unanswerable queries but also 7/45 answerable queries; do not deploy without independent calibration. Chunk fragmentation and non-exhaustive relevance labels limit conclusions.
- Recommendations: filter irrelevant articles, avoid unsupported policy claims, verify source passage citations and measure isolated agent latency. Empty-evidence password-reset output introduced a qualified but unsupported 15–30 minute industry estimate. CEO query correctly acknowledged missing evidence but included irrelevant articles when chunks were supplied.

## Remaining acceptance work
Full simulator benchmark (12 planned conversations, eight turns each subject to valid termination), independent human ratings and label review, isolated final-agent adapters, independent threshold validation, additional retrieval configuration comparison, schema/failure tests, multi-agent orchestration and persistence tests, final end-to-end latency and acceptance report. Current metrics are preliminary and not final agent performance.

## Full Customer Simulator Benchmark

- Conversations: 12
- Customer scenarios: 3
- Distinct personas: 5
- Employee response strategies: 2
- Planned turns: 96
- Successful generations: 96
- Execution success rate: 100%
- Mean latency: 1.521 seconds
- Median latency: 0.527 seconds
- P95 latency: 5.889 seconds
- Maximum latency: 18.648 seconds
- Mean response length: 63.08 words

### Findings
- Observable persona differentiation.
- Repetitive responses in some conversations.
- Conversation termination inconsistencies.
- Occasional latency spikes.
- Independent human quality assessment pending.
- Fixed eight-turn harness limits termination evaluation.

Total tracked evaluation executions: 249.
These are preliminary baseline results, not final agent validation.
