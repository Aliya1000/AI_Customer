import json
import pandas as pd
from pathlib import Path
base=Path('evaluation')
chunks=json.loads((base/'results/knowledge_base_chunks.json').read_text())
gt=pd.read_csv(base/'datasets/knowledge_base_ground_truth.csv')
mp=json.loads((base/'datasets/reference_chunk_mapping.json').read_text())
lines=[]
for ref in ('ACC03','PAY02','TEC01'):
    row=gt[gt.reference_id.astype(str).str.replace('-','',regex=False)==ref].iloc[0]
    lines.extend(['='*70,ref,str(row.reference_question),'EXPECTED ANSWER:',str(row.reference_answer)])
    ids=set(mp[ref]); positions=[i for i,c in enumerate(chunks) if c['chunk_id'] in ids]
    neighbors=sorted({j for i in positions for j in (i-1,i,i+1) if 0<=j<len(chunks)})
    for j in neighbors:
        c=chunks[j]; lines.extend(['\n'+c['chunk_id']+(' [mapped]' if c['chunk_id'] in ids else ' [neighbor]'),c['content']])
output=base/'reports/partial_answer_review.txt'; output.parent.mkdir(parents=True,exist_ok=True); output.write_text('\n'.join(lines),encoding='utf-8')
print('References reviewed: 3'); print('Review file:',output)
