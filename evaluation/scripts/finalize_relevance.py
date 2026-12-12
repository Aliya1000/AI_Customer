import json
from pathlib import Path
import pandas as pd
base=Path('evaluation')
chunks=json.loads((base/'results/knowledge_base_chunks.json').read_text())
lookup={c['chunk_id']:c['content'] for c in chunks}
mapping=json.loads((base/'datasets/reference_chunk_mapping.json').read_text())
df=pd.read_csv(base/'metrics/chunk_answer_completeness.csv')
assert len(mapping)==50 and len(df)==50
out={}
for _,r in df.iterrows():
    ref=str(r.reference_id).replace('-','')
    complete=json.loads(r.complete_chunk_ids)
    out[ref]={'relevant_chunk_ids':list(mapping[ref]),'complete_answer_sets':[[c] for c in complete]}
prefix='Customer_Support_Knowledge_Base_50_QA.pdf_chunk_'
for ref, a,b,groups in [('ACC03',1,2,[[2]]),('PAY02',7,8,[[7,8]]),('TEC01',15,16,[[16]])]:
    ids=[prefix+str(a),prefix+str(b)]
    assert all(c in lookup for c in ids)
    out[ref]['relevant_chunk_ids']=sorted(set(out[ref]['relevant_chunk_ids']+ids))
    out[ref]['complete_answer_sets']=[[prefix+str(i) for i in g] for g in groups]
assert all(v['complete_answer_sets'] for v in out.values())
p=base/'datasets/reference_relevance_final.json'
p.write_text(json.dumps(out,indent=2))
print('References:',len(out))
print('Single-chunk complete:',sum(any(len(g)==1 for g in v['complete_answer_sets']) for v in out.values()))
print('Multi-chunk required:',sum(not any(len(g)==1 for g in v['complete_answer_sets']) for v in out.values()))
print('Saved:',p)
