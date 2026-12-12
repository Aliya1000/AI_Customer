"""Offline contract tests; set SENTIMENT_ADAPTER=module:function for actual agent tests."""
import os
import importlib
import math
import pytest

INTENTS = set('billing_issue refund_request refund_status delivery_delay technical_problem account_access cancellation complaint general_inquiry other'.split())
EMOTIONS = set('calm confused worried frustrated angry satisfied'.split())
TRENDS = {'improving', 'stable', 'declining'}

def validate_output(result):
    assert isinstance(result, dict), 'Expected normalized dictionary'
    assert result.get('intent') in INTENTS, 'Invalid intent'
    assert result.get('emotion') in EMOTIONS, 'Invalid emotion'
    score = result.get('frustration_score')
    assert type(score) in (int, float) and math.isfinite(score) and 0 <= score <= 10, 'Invalid frustration score'
    assert result.get('trend') in TRENDS, 'Invalid trend'
    confidence = result.get('confidence')
    if confidence is not None:
        assert type(confidence) in (int, float) and math.isfinite(confidence) and 0 <= confidence <= 1, 'Invalid confidence'

VALID = dict(intent='refund_status', emotion='frustrated', frustration_score=6, trend='stable', confidence=.9)

def test_validator_accepts_valid_output():
    validate_output(VALID)

@pytest.mark.parametrize('field,value', [('intent','unknown'),('emotion','negative'),('frustration_score',-1),('frustration_score',11),('frustration_score',True),('frustration_score',float('nan')),('trend','unknown'),('confidence',1.2)])
def test_validator_rejects_invalid_output(field,value):
    with pytest.raises(AssertionError):
        validate_output(dict(VALID, **{field:value}))

@pytest.mark.parametrize('field',['intent','emotion','frustration_score','trend'])
def test_validator_rejects_missing_field(field):
    with pytest.raises(AssertionError):
        validate_output({k:v for k,v in VALID.items() if k!=field})

@pytest.fixture
def adapter():
    spec=os.getenv('SENTIMENT_ADAPTER')
    if not spec:
        pytest.skip('Standalone sentiment adapter not configured; agent not evaluated')
    module, name=spec.split(':',1)
    return getattr(importlib.import_module(module),name)

@pytest.mark.parametrize('message,history,prior', [('Where is my refund?',[],[]),('I cannot log in again!',[],[]),('Thank you, that fixed it.',[],[]),('How much longer?',[{'sender':'customer','message':'My refund has not arrived.'}],[6]),('Great, another delay.',[],[5])])
def test_actual_agent_contract(adapter,message,history,prior):
    validate_output(adapter(message=message,history=history,prior_frustration_scores=prior))
