import json, time, statistics, csv
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
from unittest.mock import patch
from backend.app.llm.openai_customer_agent import OpenAICustomerAgent
from backend.app.services.customer_simulation_profiles import PERSONALITY_MAP
from backend.app.config import settings

ROOT=Path('evaluation')
MAP={'S01':'damaged_product','S02':'delayed_refund','S03':'product_not_working'}
PERSONAS={'Angry':'angry','Patient':'polite','Impatient':'impatient','Standard':'frustrated','Confused':'confused'}
CLUES={'S01':['The shipping box was crushed.','I have a photo of the broken earcup.','I would prefer a replacement.'],'S02':['I have the return tracking number.','The warehouse received the watch.','I paid by debit card.'],'S03':['All devices lose connectivity.','The internet indicator turns amber.','I have already restarted the router three times.']}

def main():
    scenarios=json.loads((ROOT/'datasets/simulator_scenarios.json').read_text())
    responses=json.loads((ROOT/'datasets/employee_responses.json').read_text())
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out=ROOT/'results'/f'new_simulator_demo_{stamp}.jsonl'
    metrics=ROOT/'metrics'/f'new_simulator_demo_{stamp}.csv'
    out.parent.mkdir(parents=True,exist_ok=True); metrics.parent.mkdir(parents=True,exist_ok=True)
    summaries=[]; all_rows=[]
    with patch.object(settings,'openai_api_key',None), patch.dict('os.environ',{'OPENAI_API_KEY':''}), out.open('w') as f:
        agent=OpenAICustomerAgent()
        for s in scenarios:
            sid=s['scenario_id']
            profile={'customer_name':'Alex Test','customer_code':f'CUST-{sid}','order_id':f'ORD-{sid}','product_name':s['product_name'],'customer_issue':s['customer_scenario'],'hidden_details':CLUES[sid],'previous_interaction_history':[]}
            for original in s['personas']:
                persona=PERSONAS[original]; p=PERSONALITY_MAP[persona]
                for difficulty in ('easy','medium','hard'):
                    for strategy in ('helpful','dismissive'):
                        cid=f'{sid}-{persona}-{difficulty}-{strategy}'
                        session={'scenario_key':MAP[sid],'personality':persona,'difficulty':difficulty,'emotion_score':p.base_emotion_score,'current_emotion':p.initial_emotion,'revealed_stage':0}
                        history=[]; rows=[]; seen=set()
                        for turn in range(1,9):
                            employee=responses[sid][strategy][turn-2] if turn>1 else None
                            if employee is not None: history.append({'sender':'trainee','message_text':employee})
                            before=session.copy(); start=time.perf_counter()
                            row={'conversation_id':cid,'scenario_id':sid,'original_persona':original,'persona':persona,'difficulty':difficulty,'strategy':strategy,'turn':turn,'employee_reply':employee,'score_before':before['emotion_score'],'stage_before':before['revealed_stage']}
                            try:
                                r=agent.generate_turn(session,profile,history,is_opening=turn==1,allow_demo_mode=True)
                                assert r.llm_mode=='demo', 'Unexpected generation mode'
                                clue=r.revealed_clue; stage=before['revealed_stage']; expected=CLUES[sid][stage] if stage<len(CLUES[sid]) else None
                                valid=(clue is None and r.revealed_stage==stage) or (clue is not None and clue==expected and r.revealed_stage==stage+1)
                                row.update(status='success',reply=r.reply_text,emotion=r.emotion_state,score=r.emotion_score,stage=r.revealed_stage,clue=clue,clue_valid=valid,score_valid=0<=r.emotion_score<=100,duplicate=r.reply_text in seen,unprompted_clue=bool(clue and strategy=='dismissive'),mode=r.llm_mode)
                                seen.add(r.reply_text); history.append({'sender':'customer','message_text':r.reply_text})
                                session.update(emotion_score=r.emotion_score,current_emotion=r.emotion_state,revealed_stage=r.revealed_stage)
                            except Exception as e: row.update(status='error',error=f'{type(e).__name__}: {e}')
                            row['latency_ms']=round((time.perf_counter()-start)*1000,4)
                            rows.append(row); all_rows.append(row); f.write(json.dumps(row)+'\n'); f.flush()
                            if row['status']=='error': break
                        good=[r for r in rows if r['status']=='success']
                        summary={'conversation_id':cid,'persona':persona,'difficulty':difficulty,'strategy':strategy,'attempted':len(rows),'successful':len(good),'initial_score':p.base_emotion_score,'final_score':session['emotion_score'],'emotion_delta':session['emotion_score']-p.base_emotion_score,'clues_revealed':session['revealed_stage'],'invalid_clue_turns':sum(not r['clue_valid'] for r in good),'invalid_score_turns':sum(not r['score_valid'] for r in good),'duplicate_turns':sum(r['duplicate'] for r in good),'dismissive_clue_turns':sum(r['unprompted_clue'] for r in good),'mean_latency_ms':round(statistics.mean(r['latency_ms'] for r in good),4) if good else None}
                        summaries.append(summary); print(cid, f"{len(good)}/8", 'delta=',summary['emotion_delta'],'clues=',summary['clues_revealed'],'duplicates=',summary['duplicate_turns'])
    with metrics.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(summaries[0])); w.writeheader(); w.writerows(summaries)
    good=[r for r in all_rows if r['status']=='success']
    print('Conversations:',len(summaries),'Attempted:',len(all_rows),'Successful:',len(good),'Planned: 288')
    for d in ('easy','medium','hard'):
        for st in ('helpful','dismissive'):
            group=[r for r in summaries if r['difficulty']==d and r['strategy']==st and r['successful']==8]
            if group: print(d,st,'mean emotion delta:',round(statistics.mean(r['emotion_delta'] for r in group),2),'mean clues:',round(statistics.mean(r['clues_revealed'] for r in group),2))
    print('Invalid clue turns:',sum(not r['clue_valid'] for r in good),'Duplicate turns:',sum(r['duplicate'] for r in good))
    print('Results:',out,'\nMetrics:',metrics)

if __name__=='__main__': main()
