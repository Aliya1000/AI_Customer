# Customer Simulation Agent - Independent Defect Report

Commit: cd2429e
Testing method: Pytest with mocked OpenAI responses

## Results
- Existing tests: 19/19 passed
- Independent tests: 7/10 passed
- Combined tests: 26/29 passed
- Confirmed defects: 3

## SIM-01: Invalid hidden clue acceptance
Priority: High
Expected: Reject unknown clues without advancing stage.
Actual: Invented warranty claim accepted; stage advanced.
Recommendation: Validate clues against remaining hidden details.

## SIM-02: Unhandled JSON structure
Priority: High
Expected: Controlled CustomerAgentError.
Actual: AttributeError when JSON payload is a list.
Recommendation: Validate parsed JSON object type.

## SIM-03: Invalid emotion acceptance
Priority: Medium
Expected: Reject or normalize invalid emotion.
Actual: Arbitrary emotion string accepted.
Recommendation: Validate against agreed emotion labels.

## Limitations
Tests used mocked LLM responses.
Live OpenAI behaviour has not been evaluated.
Priorities are preliminary recommendations.
No application source code was modified.

## SIM-04: Negation-insensitive emotional scoring
Priority: High
Mode: Demo
Negative employee statements received +19 and +26.
Root cause: Keyword matching ignores negation.
Recommendation: Introduce contextual tone detection.

## SIM-05: Insufficient dismissive-language detection
Priority: Medium
Mode: Demo
Three dismissive statements received zero penalty.
Recommendation: Expand and validate dismissive phrase detection.

## Demo Mode Benchmark
Conversations: 36
Successful executions: 288/288
Duplicate turns: 84/288 (29.17%)
Invalid clue turns: 0
All conversations revealed all three hidden clues.
Easy dismissive mean emotion change: +36
Medium dismissive mean emotion change: -2
Hard dismissive mean emotion change: -28.67

## Targeted Tone Tests
Passed: 2/7
Failed: 5/7

## Consolidated Results
Functional tests: 36
Passed: 28
Failed: 8
Confirmed defect categories: 5
