# Sentiment and Intent Analysis Agent Evaluation

## Objective

Evaluate classification accuracy, label consistency,
context awareness, persona independence, latency,
and operational reliability.

## Experimental Setup

- Provider: Groq
- Model: qwen/qwen3.8-27b
- Live inference without mock fallback
- Pilot benchmark: 5 samples
- Held-out benchmark: 25 samples
- Robustness benchmark: 19 inference calls
- Total inference calls: 49
- Successful inference calls: 48

## Classification Results

| Metric | Intent | Sentiment |
|---|---:|---:|
| Held-out accuracy | 68.00% | 88.00% |
| Macro precision | 97.22% | 100.00% |
| Macro recall | 70.37% | 92.31% |
| Macro F1 | 0.7767 | 0.9565 |
| Weighted F1 | 0.7589 | 0.9322 |
| Normalization coverage | 72.00% | 88.00% |

## Robustness Results

- Persona-independent sentiment accuracy: 100% (15/15)
- Context-dependent intent accuracy: 50% (2/4)
- Robustness execution success: 100% (19/19)
- Mean robustness inference latency: approximately 1.17 s

## Operational Performance

Held-out benchmark:

- Successful executions: 24/25
- Mean latency: 7.929 seconds
- Median latency: 7.180 seconds
- P95 latency: 22.314 seconds
- Maximum latency: 23.725 seconds
- One Groq RateLimitError

## Identified Issues

SENT-001: Free-text intent labels cause normalization failures.

SENT-002: Numerical frustration score is absent.

SENT-003: Separate emotion classification field is absent.

SENT-004: No polarity-level persona bias observed in the
limited robustness experiment. Emotion-level bias remains
unverified.

SENT-005: Emotional trend detection is absent.

SENT-006: Combined inference latency exceeded the suggested
target during the held-out benchmark.

SENT-007: One API rate-limit failure under live-only testing.

SENT-008: Sentiment polarity and emotional states are mixed
within the same output field.

SENT-009: Context-dependent intent classification lacks
specificity and standardized terminology.

## Recommendations

1. Enforce fixed intent labels using Pydantic enums.
2. Separate sentiment polarity from emotional state.
3. Implement numerical frustration scoring from 0 to 10.
4. Implement emotional trend detection.
5. Improve context-dependent intent classification.
6. Implement rate-limit-aware retries and backoff.
7. Evaluate independent sentiment inference to reduce latency.
8. Retest improvements using a new independent benchmark.

## Limitations

- Small synthetic evaluation dataset.
- Independent human validation of labels is unconfirmed.
- Held-out benchmark excludes the billing intent class.
- Persona conditions were tested only once per message.
- Context-awareness benchmark contains only four cases.
- Classification metrics depend on external normalization.
- Live-only testing bypasses application provider fallback.
- Latency represents combined agent generation, not isolated
  sentiment inference or full application response time.
- Changes in latency cannot be attributed solely to API delay.

## Conclusion

The current agent demonstrates promising sentiment polarity
classification and preliminary persona independence.

Intent classification requires improvements in standardized
labels, context specificity, and structured output design.

Several required emotional analysis fields remain absent.
The current evaluation is preliminary and does not establish
complete Milestone 2 compliance.
