# Milestone 2 — Agent testing framework

Run from repository root in the `customer_ai` Python environment with backend and RAG dependencies installed. Keep credentials in ignored local environment files. Never commit credentials. Baseline and new implementation results are separate.

## Regression
`python -m evaluation.scripts.run_agent_tests`

Outputs timestamped JSON, XML and logs in evaluation/results. Nonzero exit is expected for failures or pending suites. Latest verified run: 68 cases, 49 passed, 14 failed, 5 skipped. The 13 sentiment passes validate the contract only. Do not configure SENTIMENT_ADAPTER for offline runs unless the adapter is itself offline.

## Benchmarks
- New simulator demo: `python -m evaluation.scripts.evaluate_new_simulator_demo` (check script help/source for options). Live OpenAI validation remains pending.
- Earlier sentiment baseline: `python -m evaluation.scripts.evaluate_sentiment --limit 30 --delay 30` (not the new standalone agent).
- Standalone sentiment: implement an adapter accepting message, history, prior_frustration_scores and returning a dictionary with intent, emotion, frustration_score, trend and optional confidence. Set SENTIMENT_ADAPTER=module:function and run `python -m pytest evaluation/scripts/test_sentiment_contract.py -q`. The five agent-facing cases check schema, not accuracy. Extend the benchmark adapter when the implementation arrives.
- RAG generation: `python -m evaluation.scripts.evaluate_new_rag --limit 1 --delay 0`, then `--limit 50 --delay 3` if successful. Uses frozen retrieval results and live Groq; no new indexing. Updated parser accepts chunk-only references and separately measures strict format compliance.
- Offline citation rescoring: `python -m evaluation.scripts.correct_rag_citations PATH_TO_RAW_JSONL`.

## Evidence and release gates
Keep raw outputs unchanged. Review human annotation CSVs independently; do not interpret empty ratings as zero or pass. Compare against the same benchmark and commit after fixes. Live simulator, standalone sentiment quality, independent human ratings and multi-agent integration remain release gates. Verify provider configuration and avoid production databases. The regression runner forces mock Supabase, but does not itself block all network access.
