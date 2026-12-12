import json, time, csv
from pathlib import Path
from datetime import datetime, timezone
from backend.app.llm.fallback_service import FallbackLLMService

class LiveOnlyService(FallbackLLMService):
    def _invoke_with_fallback(self, run_provider_fn, mock_fn):
        return run_provider_fn('groq')

base=Path('evaluation')
files=sorted((base/'results').glob('retrieval_baseline_*.jsonl'))
rows=[json.loads(x) for x in files[-1].read_text().splitlines() if x.strip()]
assert len(rows)==50, 'Select the full 50-query baseline file'
by_id={r['test_id']:r for r in rows}
refs={r['reference_id'].replace('-',''):r['reference_answer'] for r in csv.DictReader((base/'datasets/knowledge_base_ground_truth.csv').open())}
service=LiveOnlyService()
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
out=base/'results'/f'knowledge_recommendations_{stamp}.jsonl'
review=base/'datasets'/f'knowledge_recommendation_review_{stamp}.csv'
results=[]
# Paired evidence/no-evidence cases; no application code changes.
for tid,mode in [('KB001','retrieved'),('KB016','retrieved'),('KB026','retrieved'),('KB036','retrieved'),('KB041','retrieved'),('KB041','empty'),('KB001','empty')]:
    r=by_id[tid]
    context=[dict(source=x['id'],content=x['content'],score=x['score']) for x in r['results']] if mode=='retrieved' else []
    session=dict(session_id=f'eval-{tid}-{mode}',interaction_mode='manual',product_name='ShopEase',product_context='Customer support service',customer_scenario='Customer inquiry',persona='Standard',emotional_progression='stable')
    row=dict(test_id=tid,mode=mode,query=r['query'],answerable=r['answerable'],evidence=context,expected_answers=[refs[x.replace('-','')] for x in r['reference_ids']])
    start=time.perf_counter()
    try:
        output=service.generate_agent_outputs(session,[dict(sender='customer',message_text=r['query'])],rag_context=context,product=None)
        knowledge=output.model_dump()['knowledge_retrieval']
        row.update(status='PASS',knowledge=knowledge,article_count=len(knowledge.get('articles',[])),faq_count=len(knowledge.get('faqs',[])),step_count=len(knowledge.get('troubleshooting_steps',[])))
    except Exception as e:
        row.update(status='ERROR',error_type=type(e).__name__)
    row['latency_seconds']=round(time.perf_counter()-start,3)
    with out.open('a') as f: f.write(json.dumps(row,default=str)+'\n')
    results.append(row)
    print(tid,mode,row['status'],'articles=',row.get('article_count'),'steps=',row.get('step_count'),'latency=',row['latency_seconds'],flush=True)
    time.sleep(5)
fields=['test_id','mode','query','answerable','status','expected_answers','evidence','knowledge','groundedness_1_to_5','relevance_1_to_5','actionability_1_to_5','citation_correctness_1_to_5','appropriate_abstention_yes_no_na','comments']
with review.open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore'); w.writeheader()
    for r in results: w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
print('Execution success:',sum(r['status']=='PASS' for r in results),'/',len(results))
print('Saved:',out,'and',review)
print('Quality ratings require manual review; PASS means execution only.')
