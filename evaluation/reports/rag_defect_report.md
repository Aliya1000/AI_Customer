# Milestone 2 RAG independent testing

10 tests: 4 passed, 6 failed (mocked responses). No live hallucination rate inferred.

| ID | Observation | Proposed resolution |
|---|---|---|
| RAG-01 | Fabricated fake.pdf#c99 accepted | Validate source/chunk pair |
| RAG-02 | Factual response without citation accepted | Enforce factual citation contract |
| RAG-03 | 90-day claim accepted despite 30-day context | Verify claim support; abstain when unsupported |
| RAG-04 | Whitespace-only output accepted | Validate nonempty summary |
| RAG-05 | Mock extracts irrelevant context | Define mock limitations or relevance gate |
| RAG-06 | Simulated provider RuntimeError propagates | Controlled error or explicit fallback |

Evidence: evaluation/results/new_rag_independent_tests.xml.
Integration observation: backend retrieval client returns chunks only, not the new summary. Confirm intended consumer contract with team.
Acceptance criteria are proposed; no application changes made. Live generation and full integration remain pending.
