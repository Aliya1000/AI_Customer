import argparse
import json
import re
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('results', nargs='?', default='evaluation/results/new_rag_generation_20261212T051112338398Z.jsonl')
args = p.parse_args()
path = Path(args.results)
rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
total = valid = compliant = covered = answerable_covered = 0
for r in rows:
    if r['status'] != 'success':
        continue
    ids = {c['id'] for c in r['chunks']}
    strict = {f"{c['metadata'].get('source', 'unknown')}#{c['id']}" for c in r['chunks']}
    citations = [x.strip() for x in re.findall(r'\[([^\[\]]+)\]', r['summary']) if '_chunk_' in x or '#' in x]
    good = [x for x in citations if x in ids or x in strict]
    r.update(citation_count_corrected=len(citations), valid_citation_count_corrected=len(good), format_compliant_count=sum(x in strict for x in citations), invalid_citations_corrected=[x for x in citations if x not in ids and x not in strict])
    total += len(citations)
    valid += len(good)
    compliant += r['format_compliant_count']
    covered += bool(good)
    answerable_covered += bool(good) and r['answerable']
metrics = dict(total_responses=len(rows), successful_responses=sum(r['status']=='success' for r in rows), detected_citations=total, valid_citations=valid, citation_validity_percent=round(100*valid/total,2) if total else None, format_compliance_percent=round(100*compliant/total,2) if total else None, responses_with_valid_citations=covered, answerable_responses_with_valid_citations=answerable_covered, answerable_total=sum(r['answerable'] for r in rows))
out = path.with_name(path.stem+'_corrected.jsonl')
out.write_text('\n'.join(json.dumps(r) for r in rows)+'\n')
report = Path('evaluation/metrics/new_rag_citation_metrics.json')
report.parent.mkdir(parents=True, exist_ok=True)
report.write_text(json.dumps(metrics,indent=2))
print(json.dumps(metrics,indent=2))
print('Corrected results:',out)
print('Metrics:',report)
