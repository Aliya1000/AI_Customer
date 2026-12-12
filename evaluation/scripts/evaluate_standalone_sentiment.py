import csv, json, sys, time, importlib.util
from pathlib import Path
from collections import Counter
from statistics import mean
from datetime import datetime, timezone
root=Path.cwd(); p=root/'backend-integration/app/agents/intent_sentiment_agent.py'
spec=importlib.util.spec_from_file_location('intent_agent',p); mod=importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
# Explicit coarse mapping; unsupported labels remain unmatched.
labels={'Refund_Request':'refund_request','Cancellation':'cancellation','Order_Status':'delivery_delay','Billing_Issue':'billing_issue','Technical_Support':'technical_problem','Product_Issue':'technical_problem','General_Inquiry':'general_inquiry','Warranty_Claim':'warranty_claim'}
rows=[]
with open('evaluation/datasets/sentiment_intent_benchmark.csv',newline='') as f:
 for r in csv.DictReader(f):
  t=time.perf_counter(); a=mod.analyze_conversation([{'sender':'customer','message_text':r['customer_message']}]); ms=(time.perf_counter()-t)*1000
  e=float(r['expected_frustration']); pred=labels.get(a['intent'],a['intent'])
  rows.append(dict(r, prediction=a, normalized_intent=pred,intent_correct=pred==r['expected_intent'].lower(),sentiment_correct=a['sentiment'].lower()==r['expected_sentiment'].lower(),emotion_correct=a['emotional_state']==r['expected_emotion'].lower(),frustration_error=abs(a['frustration_level']-e),latency_ms=ms))
cases=[('SENT-01',['I am not angry.'], 'emotional_state','calm'),('SENT-02',['Great, another broken product.'], 'sentiment','Negative'),('SENT-03',['Where is my refund?'], 'intent','Refund_Status'),('SENT-04',['I want a refund.','Actually, I need technical support for a connection error.'],'intent','Technical_Support'),('SENT-05',['I am slightly frustrated.'],'frustration_level',4),('SENT-06',['The password is not resolved yet.'],'emotional_state','frustrated'),('SENT-07',['I want a manager.','Thank you, resolved. No escalation needed.'],'requires_escalation',False),('SENT-08',['Hello.','I am furious.','Hello.'],'satisfaction_trend','Improving'),('CONTROL-01',['I am furious about my refund.'],'emotional_state','angry'),('CONTROL-02',['Thank you, resolved.'],'sentiment','Positive'),('CONTROL-03',[],'frustration_level',0),('CONTROL-04',['I am furious.','Thank you.'],'satisfaction_trend','Improving')]
checks=[]
for ident,msgs,field,expected in cases:
 a=mod.analyze_conversation([{'sender':'customer','message_text':m} for m in msgs]); checks.append(dict(test_id=ident,messages=msgs,field=field,expected=expected,actual=a[field],passed=a[field]==expected,output=a))
n=len(rows); metrics={'benchmark_count':n,'intent_accuracy_coarse_mapping':mean(r['intent_correct'] for r in rows),'sentiment_accuracy':mean(r['sentiment_correct'] for r in rows),'emotion_accuracy':mean(r['emotion_correct'] for r in rows),'frustration_mae':mean(r['frustration_error'] for r in rows),'frustration_within_one':mean(r['frustration_error']<=1 for r in rows),'mean_latency_ms':mean(r['latency_ms'] for r in rows),'edge_cases_passed':sum(r['passed'] for r in checks),'edge_cases_total':len(checks),'intent_mapping':labels,'note':'Synthetic labels not independently reviewed. Intent mapping is coarse and not exact taxonomy equivalence. Edge expectations are proposed behavior, not all explicit requirements.'}
stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'); out=root/'evaluation/results'; out.mkdir(parents=True,exist_ok=True); dest=out/f'standalone_sentiment_{stamp}.json'; dest.write_text(json.dumps({'metrics':metrics,'benchmark':rows,'edge_cases':checks},indent=2)); print(json.dumps(metrics,indent=2)); print('\nEdge cases:'); [print(r['test_id'], 'PASS' if r['passed'] else 'FAIL', 'expected:',r['expected'],'actual:',r['actual']) for r in checks]; print('Saved:',dest)
