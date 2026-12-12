import json
from pathlib import Path
from collections import Counter

tests = json.loads(Path('evaluation/datasets/knowledge_retrieval_benchmark.json').read_text())
mapping = json.loads(Path('evaluation/datasets/reference_chunk_mapping.json').read_text())
ids = [t['test_id'] for t in tests]
unknown = sorted({r.replace('-','') for t in tests for r in t['relevant_reference_ids'] if r.replace('-','') not in mapping})
answerable = sum(t['answerable'] for t in tests)
print('Total test cases:',len(tests))
print('Unique test IDs:',len(set(ids)))
print('Answerable queries:',answerable)
print('Unanswerable queries:',len(tests)-answerable)
print('Category distribution:',dict(Counter(t['category'] for t in tests)))
print('Unknown references:',unknown)
valid = len(tests)==len(set(ids))==50 and answerable==45 and not unknown and all(t['query'].strip() and bool(t['relevant_reference_ids'])==t['answerable'] for t in tests)
print('Benchmark validation:', 'PASS' if valid else 'FAIL')
raise SystemExit(0 if valid else 1)
