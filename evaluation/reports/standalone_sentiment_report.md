# Milestone 2 — Standalone Sentiment and Intention Agent Evaluation

## Scope and methodology
Implementation commit: `8e09b7d`, feature/session-configuration. Direct evaluation of `analyze_conversation` using 30 synthetic benchmark messages and 12 targeted/control cases. The implementation uses regular expressions, keyword matching, fixed frustration scores and first-to-last emotional trend comparison. No external API was required.

## Results
| Metric | Result |
|---|---:|
| Coarse-mapped intent accuracy | 11/30 (36.67%) |
| Sentiment accuracy | 17/30 (56.67%) |
| Emotion accuracy | 15/30 (50%) |
| Frustration MAE | 2.5 |
| Frustration within one point | 14/30 (46.67%) |
| Mean local processing latency | 0.02813 ms |
| Targeted/control tests passed | 5/12 |

## Reproducible failures against proposed criteria
| ID | Expected | Actual | Suggested improvement |
|---|---|---|---|
| SENT-01 | calm | angry | Negation-aware emotion detection |
| SENT-02 | Negative | Positive | Contextual sarcasm handling |
| SENT-03 | Refund_Status | Refund_Request | Distinguish refund status from new requests |
| SENT-04 | Technical_Support | Refund_Request | Prioritize latest intent with relevant history |
| SENT-05 | 4 | 8 | Intensity-sensitive frustration scoring |
| SENT-07 | False | True | Reassess historical escalation signals |
| SENT-08 | Improving | Stable | Consider recent emotional trajectory |

SENT-06 and all four control tests passed. These are proposed quality criteria; not every failure is necessarily a violation of the agreed specification.

## Limitations
Synthetic labels await independent review. The coarse mapping does not establish equivalence between intent taxonomies. Local function latency excludes API, persistence and network overhead. Integration and post-fix regression testing remain pending. The results apply to the tested commit, not a merged three-agent application.

## Evidence
`evaluation/results/standalone_sentiment_20261212T082138Z.json`

## Next steps
Agree on the intent taxonomy and trend/escalation semantics with the developer; review labels independently; inspect the API integration; rerun the benchmark after fixes and validate end-to-end behavior after integration.
