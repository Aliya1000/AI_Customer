# Sentiment Agent — API Integration Testing Report

Date: 12 December 2026
Tested feature commit: 8e09b7d (feature/session-configuration)
Tools: Python 3.11.18, pytest 9.2.0, FastAPI TestClient, SQLAlchemy, isolated temporary SQLite database.

## Results

Revised suite: 10 tests, 8 passed, 2 failed, 2 warnings; elapsed 0.70 seconds. Pass rate: 80%.

| Test | Result |
|---|---|
| API-01 Session creation | PASS |
| API-02 Initial customer message | PASS |
| API-03 Message submission | PASS |
| API-04 Analysis schema | PASS |
| API-05 Analysis persistence | PASS |
| API-06 Recent emotional recovery | FAIL |
| API-07 Session isolation | PASS |
| API-08 Missing session | PASS |
| API-09 POST/GET consistency | PASS |
| API-10 Atomic failure handling | FAIL |

## Findings

API-06: A neutral opening, furious message and satisfied closing produce Stable rather than Improving. The first-to-last comparison misses recent recovery. Consider recent-window trends if required. This overlaps the standalone trend finding SENT-08.

API-10: Injecting a RuntimeError into analysis produces HTTP 500 but the message remains persisted. Separate commits allow partial writes. Consider atomic transactions or explicit partial-success and idempotent retry semantics. Atomicity is a proposed requirement, not an established specification violation.

## Test correction and limitations

The initial suite yielded 6 passes and 4 failures. Two failures were test-design errors: session creation automatically stores the scenario as the first customer message, and both isolation fixtures originally contained a refund inquiry. Correcting those assumptions yielded the revised results above. Preserve both runs for auditability; use the revised suite for regression. No application source modifications were required. The two warnings concern deprecated FastAPI startup events; a pytest-asyncio configuration warning was also emitted before collection.

This is isolated integration testing of the sentiment backend, not full three-agent end-to-end testing. No production database or external LLM was needed. Independent human benchmark review, live validation of the new simulator, RAG factual assessment and integrated three-agent validation remain pending. Results are based on the supplied terminal output and inspected source excerpts, not a separate execution by the report author.
