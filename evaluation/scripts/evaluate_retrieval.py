import argparse, json, time
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from pinecone import Pinecone
from rag_service.config import settings
from rag_service.retrieval.bm25_sparse import BM25SparseEncoder
from rag_service.retrieval.hybrid_retriever import PineconeHybridRetriever
from rag_service.retrieval.embeddings import get_dense_embedder

p=argparse.ArgumentParser()
p.add_argument('--limit',type=int,default=50)
p.add_argument('--offset',type=int,default=0)
p.add_argument('--delay',type=float,default=3)
a=p.parse_args()
base=Path('evaluation')
tests=json.loads((base/'datasets/knowledge_retrieval_benchmark.json').read_text())
truth=json.loads((base/'datasets/reference_relevance_final.json').read_text())
assert len(tests)==50 and len(truth)==50
assert settings.pinecone_index_name=='rag-hybrid-evaluation'
index=Pinecone(api_key=settings.pinecone_api_key).Index(settings.pinecone_index_name)
encoder=BM25SparseEncoder(params_path=str(base/'results/bm25_evaluation_params.json'))
assert encoder.is_fitted
embedder=get_dense_embedder(mock_mode=False)
assert type(embedder).__name__=='NVIDIAInferenceEmbeddings'
r=PineconeHybridRetriever(pinecone_index=index,bm25_encoder=encoder,dense_embedder=embedder,mock_mode=False,alpha=.5,top_k=5)
assert r._pinecone_index is not None and r._mock_store is None
selected=tests[a.offset:a.offset+a.limit]
assert selected
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
path=base/'results'/f'retrieval_baseline_{stamp}.jsonl'
rows=[]
with path.open('w') as f:
    for i,t in enumerate(selected):
        refs=[x.replace('-','') for x in t['relevant_reference_ids']]
        relevant=set().union(*(set(truth[x]['relevant_chunk_ids']) for x in refs))
        row=dict(test_id=t['test_id'],category=t['category'],query=t['query'],answerable=t['answerable'],reference_ids=refs,alpha=.5,top_k=5,query_rewriting=False,history_used=False)
        start=time.perf_counter()
        try:
            results=r.hybrid_search(query=t['query'],alpha=.5,top_k=5)
            row.update(status='PASS',results=[dict(id=x.id,score=float(x.score),content=x.content,metadata=x.metadata) for x in results])
        except Exception as e:
            row.update(status='ERROR',error_type=type(e).__name__,results=[])
        row['latency_seconds']=time.perf_counter()-start
        ids=[x['id'] for x in row['results']]
        row['returned_count']=len(ids)
        row['top_score']=row['results'][0]['score'] if ids else None
        if refs:
            row['reciprocal_rank']=next((1/j for j,x in enumerate(ids,1) if x in relevant),0)
            for k in (1,3,5):
                found=set(ids[:k]); hits=found & relevant
                row[f'hit_at_{k}']=int(bool(hits))
                row[f'precision_at_{k}']=len(hits)/k
                row[f'recall_at_{k}']=len(hits)/len(relevant)
                row[f'complete_at_{k}']=int(all(any(set(g)<=found for g in truth[x]['complete_answer_sets']) for x in refs))
        f.write(json.dumps(row,default=str)+'\n'); f.flush(); rows.append(row)
        print(f"{row['test_id']} {row['status']} chunks={len(ids)} hit@3={row.get('hit_at_3','N/A')} complete@5={row.get('complete_at_5','N/A')} latency={row['latency_seconds']:.3f}s",flush=True)
        if i+1<len(selected): time.sleep(a.delay)
df=pd.DataFrame(rows); ans=df[df.answerable]; ok=df[df.status=='PASS']; un=df[~df.answerable]
print('\n--- Baseline summary ---')
print('Attempted:',len(df),'Successful:',len(ok),'Answerable:',len(ans))
if len(ans):
    for c in ans.columns:
        if c.startswith(('hit_at_','precision_at_','recall_at_','complete_at_')) or c=='reciprocal_rank': print(c,round(ans[c].mean(),4))
if len(ok): print('Mean latency:',round(ok.latency_seconds.mean(),3),'P95:',round(ok.latency_seconds.quantile(.95),3))
if len(un): print('Unanswerable successful queries returning chunks:',int(((un.status=='PASS') & (un.returned_count>0)).sum()),'of',int((un.status=='PASS').sum()))
print('Saved:',path)
