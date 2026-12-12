import json
import re
from pathlib import Path
from collections import Counter
import pandas as pd

chunks = json.loads(Path('evaluation/results/knowledge_base_chunks.json').read_text())
mapping = json.loads(Path('evaluation/datasets/reference_chunk_mapping.json').read_text())
ground_truth = pd.read_csv('evaluation/datasets/knowledge_base_ground_truth.csv')
lookup = {c['chunk_id']: c['content'] for c in chunks}

def tokenize(text):
    return re.findall(r'\b\w+\b', str(text).lower())

records = []
for _, row in ground_truth.iterrows():
    ref = str(row['reference_id']).replace('-', '')
    tokens = tokenize(row['reference_answer'])
    assert tokens, f'Empty reference answer: {ref}'
    counts = Counter(tokens)
    mapped = mapping.get(ref, [])
    best, best_id, complete = 0.0, None, []
    for cid in mapped:
        ct = tokenize(lookup[cid])
        coverage = sum((counts & Counter(ct)).values()) / len(tokens)
        if coverage > best:
            best, best_id = coverage, cid
        if ' '.join(tokens) in ' '.join(ct):
            complete.append(cid)
    status = 'COMPLETE' if complete else ('REVIEW_HIGH_OVERLAP' if best >= .8 else 'REVIEW_PARTIAL')
    records.append(dict(reference_id=ref, reference_question=row['reference_question'], mapped_chunk_count=len(mapped), best_chunk_id=best_id, answer_token_coverage=round(best,4), complete_chunk_ids=json.dumps(complete), status=status))
df = pd.DataFrame(records)
out = Path('evaluation/metrics/chunk_answer_completeness.csv')
out.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(out,index=False)
print('--- Answer Completeness Results ---')
print('Total references:',len(df))
for status in ['COMPLETE','REVIEW_HIGH_OVERLAP','REVIEW_PARTIAL']:
    print(status+':',int((df.status==status).sum()))
print('Mean token coverage:',round(df.answer_token_coverage.mean()*100,2),'%')
print(df.loc[df.status!='COMPLETE',['reference_id','answer_token_coverage','status']].to_string(index=False))
print('Results saved:',out)
