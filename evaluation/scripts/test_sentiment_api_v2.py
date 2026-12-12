import sys
import shutil
import importlib
from pathlib import Path
from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient

@pytest.fixture(scope='module')
def backend(tmp_path_factory):
    source = Path.cwd() / 'backend-integration' / 'app'
    root = tmp_path_factory.mktemp('sentiment_api')
    shutil.copytree(source, root / 'app', ignore=shutil.ignore_patterns('__pycache__', '*.db', '.env'))
    old = {k:v for k,v in sys.modules.items() if k == 'app' or k.startswith('app.')}
    for k in old: sys.modules.pop(k)
    sys.path.insert(0, str(root))
    try:
        m = importlib.import_module('app.main')
        assert Path(m.engine.url.database).resolve() == root / 'sessions.db'
        with TestClient(m.app, raise_server_exceptions=False) as client:
            yield client, m
        m.engine.dispose()
    finally:
        sys.path.remove(str(root))
        for k in list(sys.modules):
            if k == 'app' or k.startswith('app.'): sys.modules.pop(k)
        sys.modules.update(old)

def create(c, scenario="Refund inquiry"):
    r = c.post('/api/sessions', json=dict(interaction_mode='manual', product_name='Test headphones', product_context='Synthetic test product', customer_scenario=scenario, persona='Patient'))
    assert r.status_code == 201, r.text
    return r.json()['session_id']

def send(c,s,text,sender='customer'):
    return c.post(f'/api/sessions/{s}/messages',json={'sender':sender,'message_text':text})

def get(c,s):
    r=c.get(f'/api/sessions/{s}/intent-sentiment'); assert r.status_code==200,r.text
    return r.json()

def test_01_create(backend):
    c,m=backend; assert create(c)

def test_02_initial_message(backend):
    c,m=backend; sid=create(c)
    messages=c.get(f'/api/sessions/{sid}/messages').json()
    assert len(messages)==1 and messages[0]['message_text']=='Refund inquiry'
    a=get(c,sid); assert a['frustration_level']==2 and a['sentiment']=='Neutral'

def test_03_submit(backend):
    c,m=backend; r=send(c,create(c),'I want a refund.'); assert r.status_code==200,r.text
    assert r.json()['agent_outputs']['intent']=='Refund_Request'

def test_04_schema(backend):
    c,m=backend; a=send(c,create(c),'I am furious.').json()['agent_outputs']
    assert set(a)=={'intent','sentiment','emotional_state','frustration_level','satisfaction_trend','reason','requires_escalation'}
    assert a['sentiment'] in {'Positive','Negative','Neutral'} and type(a['frustration_level']) is int and 0<=a['frustration_level']<=10
    assert a['satisfaction_trend'] in {'Stable','Improving','Declining'} and type(a['requires_escalation']) is bool
    assert all(isinstance(a[k],str) and a[k] for k in ('intent','emotional_state','reason'))

def test_05_persistence(backend):
    c,m=backend; s=create(c); r=send(c,s,'I want a refund.'); assert r.status_code==200,r.text
    data=r.json()
    with m.Session(bind=m.engine) as db:
        row=db.query(m.IntentSentimentAnalysis).filter_by(session_id=s,message_id=data['saved_message']['message_id']).one()
        assert row.analysis_json==data['agent_outputs']

def test_06_multiturn(backend):
    # Proposed recent-trend criterion, not the current first-to-last algorithm.
    c,m=backend; s=create(c)
    assert send(c,s,'I am furious.').status_code==200
    assert send(c,s,'Thank you, resolved.').status_code==200
    a=get(c,s); assert a['satisfaction_trend']=='Improving' and a['sentiment']=='Positive'

def test_07_isolation(backend):
    c,m=backend; a,b=create(c),create(c, "Hello, I need some information.")
    assert send(c,a,'I am furious and want a refund.').status_code==200
    assert send(c,b,'Thank you.').status_code==200
    assert get(c,a)['sentiment']=='Negative' and get(c,b)['sentiment']=='Positive'
    assert get(c,b)['intent']=='General_Inquiry'
    assert get(c,a)['intent']=='Refund_Request'
    for sid in (a,b):
        messages=c.get(f'/api/sessions/{sid}/messages').json()
        assert len(messages)==2 and all(x['session_id']==sid for x in messages)

def test_08_missing_session(backend):
    c,m=backend; assert c.get('/api/sessions/nonexistent/intent-sentiment').status_code==404
    assert send(c,'nonexistent','Hello').status_code==404

def test_09_consistency(backend):
    c,m=backend; s=create(c); r=send(c,s,'I am worried about delivery.'); assert r.status_code==200
    assert r.json()['agent_outputs']==get(c,s)

def test_10_atomic_failure(backend):
    # Proposed atomicity requirement: a failed analysis must not silently persist a message.
    c,m=backend; s=create(c)
    before=c.get(f'/api/sessions/{s}/messages').json()
    with patch.object(m,'analyze_conversation',side_effect=RuntimeError('Injected test failure')):
        r=send(c,s,'Synthetic failure test')
    assert r.status_code==500
    after=c.get(f'/api/sessions/{s}/messages').json()
    assert after==before, 'Message persisted despite failed analysis; separate commits permit partial writes.'
