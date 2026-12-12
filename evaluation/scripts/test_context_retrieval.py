import json, time
from pathlib import Path
from pinecone import Pinecone
from rag_service.config import settings
from rag_service.retrieval.bm25_sparse import BM25SparseEncoder
from rag_service.retrieval.hybrid_retriever import PineconeHybridRetriever
from rag_service.retrieval.embeddings import get_dense_embedder
from rag_service.retrieval.query_rewriter import QueryRewriter

assert settings.pinecone_index_name == 'rag-hybrid-evaluation'
encoder = BM25SparseEncoder(params_path='evaluation/results/bm25_evaluation_params.json')
assert encoder.is_fitted
retriever = PineconeHybridRetriever(pinecone_index=Pinecone(api_key=settings.pinecone_api_key).Index(settings.pinecone_index_name), bm25_encoder=encoder, dense_embedder=get_dense_embedder(mock_mode=False), mock_mode=False)
assert retriever._pinecone_index is not None and retriever._mock_store is None
rewriter = QueryRewriter()
tests = json.loads(Path('evaluation/datasets/knowledge_retrieval_benchmark.json').read_text())
mapping = json.loads(Path('evaluation/datasets/reference_chunk_mapping.json').read_text())
for ref, n in [('ACC03',2),('PAY02',8),('TEC01',16)]:
    mapping[ref] = list(set(mapping[ref] + [f'Customer_Support_Knowledge_Base_50_QA.pdf_chunk_{n}']))
rows=[]
for t in tests:
    if t['category'] != 'context_dependent': continue
    history=t.get('history',[])
    query=t['query']
    relevant={c for ref in t['relevant_reference_ids'] for c in mapping[ref.replace('-','')]}
    for mode in ['history_concat','history_rewrite']:
        start=time.perf_counter()
        row={'test_id':t['test_id'],'mode':mode,'query':query,'history':history}
        try:
            combined=f'Conversation: {json.dumps(history, ensure_ascii=False)}\nCustomer question: {query}'
            effective=combined
            if mode=='history_rewrite':
                r=rewriter.rewrite(combined)
                effective=r.get('rewritten_query') if isinstance(r,dict) else getattr(r,'rewritten_query',None)
                if not isinstance(effective,str) or not effective.strip(): raise ValueError('No rewritten_query returned')
            results=retriever.hybrid_search(effective,alpha=.5,top_k=5)
            ids=[r.id for r in results]
            row.update(status='PASS',effective_query=effective,chunk_ids=ids,hit_at_1=int(bool(set(ids[:1])&relevant)),hit_at_3=int(bool(set(ids[:3])&relevant)),hit_at_5=int(bool(set(ids)&relevant)))
        except Exception as e:
            row.update(status='ERROR',error_type=type(e).__name__)
        row['latency_seconds']=round(time.perf_counter()-start,3)
        rows.append(row)
        print(row['test_id'],mode,row['status'],'hit@3=',row.get('hit_at_3'),'latency=',row['latency_seconds'],flush=True)
        time.sleep(2)
for mode in ['history_concat','history_rewrite']:
    group=[r for r in rows if r['mode']==mode]
    print(mode, 'Hit@3 (errors count as misses):',sum(r.get('hit_at_3',0) for r in group)/len(group) if group else None)
p=Path('evaluation/results/context_retrieval_experiment.json'); p.write_text(json.dumps(rows,indent=2)); print('Saved:',p)
