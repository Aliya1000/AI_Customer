"""Evaluate M2 summary generation using frozen retrieval results; run from repo root."""
import argparse, csv, json, re, time
from pathlib import Path
from datetime import datetime, timezone
from rag_service.config import settings
from rag_service.generation.rag_chain import RAGChain
from rag_service.retrieval.hybrid_retriever import HybridSearchResult

def main():
    p=argparse.ArgumentParser(); p.add_argument('--limit',type=int,default=50); p.add_argument('--delay',type=float,default=3); p.add_argument('--offset',type=int,default=0); a=p.parse_args()
    if not settings.groq_api_key: raise SystemExit('Groq API key missing; no benchmark executed.')
    chain=RAGChain(retriever=None,structured=False,mock_mode=False)
    if type(chain.llm).__name__ != 'ChatGroq': raise SystemExit('Expected live ChatGroq provider.')
    root=Path('evaluation'); rows=[json.loads(x) for x in (root/'results/retrieval_baseline_20261211T152010141419Z.jsonl').read_text().splitlines() if x.strip()]
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'); out=root/'results'/f'new_rag_generation_{stamp}.jsonl'; review=root/'datasets'/f'new_rag_review_{stamp}.csv'
    records=[]
    with out.open('w') as f:
        for row in rows[a.offset:a.offset+a.limit]:
            r={k:row[k] for k in ('test_id','category','query','answerable','reference_ids')}; r['chunks']=row['results']; r['model']=settings.groq_vlm_model; start=time.perf_counter()
            try:
                if row['status']!='success': raise ValueError('Baseline retrieval not successful')
                chunks=[HybridSearchResult(**{k:c[k] for k in ('id','score','content','metadata')}) for c in row['results']]
                answer=chain.summarize_retrieved(row['query'],chunks); allowed={f"{c.metadata.get('source','unknown')}#{c.id}" for c in chunks}; citations=re.findall(r'\[([^\[\]\n]+#[^\[\]\n]+)\]',answer)
                r.update(status='success',summary=answer,nonempty=bool(answer.strip()),citation_count=len(citations),valid_citation_count=sum(c in allowed for c in citations),invalid_citations=[c for c in citations if c not in allowed],abstention_signal=bool(re.search(r"couldn.t find|cannot answer|not (?:provided|available|mentioned|specified|contain)|insufficient|does not (?:provide|contain|answer|mention)|no information",answer,re.I)))
            except Exception as e: r.update(status='error',error_type=type(e).__name__)
            r['latency_seconds']=round(time.perf_counter()-start,4); records.append(r); f.write(json.dumps(r,ensure_ascii=False)+'\n'); f.flush(); print(r['test_id'],r['status'],r['latency_seconds'],flush=True); time.sleep(max(0,a.delay))
    with review.open('w',newline='') as f:
        fields=['test_id','category','query','answerable','reference_ids','summary','chunks','groundedness_1_to_5','answer_correct_0_or_1','abstention_correct_0_or_1','citation_support_0_or_1','comments']; w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
        for r in records:
            d={k:r.get(k,'') for k in fields}; d['chunks']=json.dumps(d['chunks'],ensure_ascii=False); w.writerow(d)
    ok=[r for r in records if r['status']=='success']; n=sum(r['citation_count'] for r in ok); valid=sum(r['valid_citation_count'] for r in ok)
    print(json.dumps({'attempted':len(records),'successful':len(ok),'nonempty':sum(r['nonempty'] for r in ok),'citation_occurrences':n,'valid_citation_occurrences':valid,'citation_id_validity':valid/n if n else None,'responses_with_citations':sum(r['citation_count']>0 for r in ok),'mean_generation_seconds':sum(r['latency_seconds'] for r in ok)/len(ok) if ok else None,'unanswerable_abstention_signals':sum(r['abstention_signal'] for r in ok if not r['answerable']),'unanswerable_successful':sum(not r['answerable'] for r in ok)},indent=2)); print('Results:',out,'\nHuman review:',review)
if __name__=='__main__': main()
