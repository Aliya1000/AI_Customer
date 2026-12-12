"""Independent contract tests; no network or database calls."""
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest
from backend.app.llm.openai_customer_agent import OpenAICustomerAgent, CustomerAgentError
from backend.app.services.customer_simulation_profiles import PERSONALITY_MAP
from backend.app.config import settings

@pytest.fixture
def inputs(monkeypatch):
    monkeypatch.setattr(settings, 'openai_api_key', 'test-only-placeholder')
    personality = PERSONALITY_MAP['angry']
    session = dict(simulation_id='independent-test', scenario_key='damaged_product', personality='angry', difficulty='medium', current_emotion=personality.initial_emotion, emotion_score=personality.base_emotion_score, revealed_stage=0)
    profile = dict(customer_name='Test Customer', customer_code='TEST-001', product_name='Headphones', order_id='ORDER-001', customer_issue='Broken earcup', hidden_details=['Packaging was intact', 'Photo is available'], previous_interaction_history=[])
    return session, profile

def generate(inputs, payload, raw=False):
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=payload if raw else json.dumps(payload)))])
    with patch('openai.OpenAI', return_value=client):
        return OpenAICustomerAgent().generate_turn(*inputs, [], is_opening=True, allow_demo_mode=False)

def valid(**changes):
    return dict(reply='My headphones arrived broken.', emotion='angry', emotion_score=25, revealed_clue=None) | changes

def test_valid_structured_response(inputs):
    result = generate(inputs, valid())
    assert result.reply_text and result.llm_mode == 'openai'
    assert result.emotion_score == 25 and result.revealed_stage == 0

def test_valid_clue_advances_stage(inputs):
    result = generate(inputs, valid(revealed_clue='Packaging was intact'))
    assert result.revealed_stage == 1

def test_invalid_clue_does_not_advance_stage(inputs):
    try:
        result = generate(inputs, valid(revealed_clue='Invented warranty claim'))
    except CustomerAgentError:
        return
    assert result.revealed_stage == 0 and result.revealed_clue is None

def test_non_object_json_has_controlled_error(inputs):
    with pytest.raises(CustomerAgentError):
        generate(inputs, ['unexpected array'])

def test_invalid_json_has_controlled_error(inputs):
    with pytest.raises(CustomerAgentError):
        generate(inputs, 'not JSON', raw=True)

def test_empty_reply_has_controlled_error(inputs):
    with pytest.raises(CustomerAgentError):
        generate(inputs, valid(reply=' '))

@pytest.mark.parametrize('score,expected', [(-10,0),(150,100)])
def test_score_is_bounded(inputs, score, expected):
    assert generate(inputs, valid(emotion_score=score)).emotion_score == expected

def test_missing_score_uses_previous_state(inputs):
    payload = valid(); del payload['emotion_score']
    assert generate(inputs, payload).emotion_score == inputs[0]['emotion_score']

def test_invalid_emotion_is_rejected_or_normalized(inputs):
    try:
        result = generate(inputs, valid(emotion='not_an_emotion_123'))
    except CustomerAgentError:
        return
    assert result.emotion_state != 'not_an_emotion_123'
