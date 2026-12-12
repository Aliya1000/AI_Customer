import pytest
from backend.app.llm.openai_customer_agent import _evaluate_trainee_tone

@pytest.mark.parametrize('message', ['I am not sorry. I will not check your order.', 'I cannot help with your refund.', 'I do not understand your frustration and will not check your account.'])
def test_negative_statements_do_not_receive_positive_score(message):
    delta, _, _ = _evaluate_trainee_tone(message)
    assert delta <= 0, f'Negative statement received positive delta: {delta}'

@pytest.mark.parametrize('message', ['That is not our department.', 'Contact us again later.', 'There is nothing else we can suggest.'])
def test_dismissive_statements_receive_penalty(message):
    delta, _, _ = _evaluate_trainee_tone(message)
    assert delta < 0, f'Dismissive statement received delta: {delta}'

def test_helpful_statement_receives_positive_score():
    delta, empathy, action = _evaluate_trainee_tone('I am sorry. I will check your order.')
    assert delta > 0 and empathy and action
