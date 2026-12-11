"""Comprehensive tests for Customer Simulation Agent module."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from backend.app.main import app
from backend.app.supabase_client.client import reset_mock_store

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store(monkeypatch):
    reset_mock_store()
    monkeypatch.setenv("FORCE_MOCK_SUPABASE", "true")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    from backend.app.config import settings
    monkeypatch.setattr(settings, "openai_api_key", None)
    yield
    reset_mock_store()


def test_config_exposes_all_scenarios_personalities_and_difficulties():
    res = client.get("/api/customer-simulation/config")
    assert res.status_code == 200
    data = res.json()

    scenario_keys = {s["key"] for s in data["scenarios"]}
    assert scenario_keys == {
        "damaged_product",
        "delayed_refund",
        "repeated_login_failure",
        "payment_failure",
        "order_cancellation",
        "delivery_delay",
        "wrong_product_received",
        "product_not_working",
    }

    personality_keys = {p["key"] for p in data["personalities"]}
    assert personality_keys == {"angry", "polite", "confused", "impatient", "frustrated"}

    difficulty_keys = {d["key"] for d in data["difficulties"]}
    assert difficulty_keys == {"easy", "medium", "hard"}

    assert data["openai_configured"] is False
    assert data["active_mode"] == "demo"
    assert "Demo Mode" in (data["demo_notice"] or "")


@pytest.mark.parametrize(
    "scenario_key",
    [
        "damaged_product",
        "delayed_refund",
        "repeated_login_failure",
        "payment_failure",
        "order_cancellation",
        "delivery_delay",
        "wrong_product_received",
        "product_not_working",
    ],
)
def test_create_and_start_all_eight_scenarios(scenario_key):
    create_res = client.post(
        "/api/customer-simulation/sessions",
        headers={"X-Trainee-ID": "trainee-alpha"},
        json={
            "scenario_key": scenario_key,
            "personality": "frustrated",
            "difficulty": "medium",
        },
    )
    assert create_res.status_code == 201
    session = create_res.json()
    assert session["scenario_key"] == scenario_key
    assert session["status"] == "created"
    profile = session["profile"]
    assert profile["customer_name"]
    assert profile["customer_code"].startswith("CUST-")
    assert profile["order_id"].startswith("ORD-")
    assert profile["product_name"]
    assert profile["customer_issue"]
    assert len(profile["previous_interaction_history"]) >= 1

    start_res = client.post(
        f"/api/customer-simulation/sessions/{session['simulation_id']}/start",
        headers={"X-Trainee-ID": "trainee-alpha"},
    )
    assert start_res.status_code == 200
    started = start_res.json()
    assert started["session"]["status"] == "active"
    assert started["opening_message"]["sender"] == "customer"
    assert started["llm_mode"] == "demo"
    assert profile["order_id"] in started["opening_message"]["message_text"]


@pytest.mark.parametrize(
    "personality,expected_emotion",
    [
        ("angry", "angry"),
        ("polite", "calm"),
        ("confused", "confused"),
        ("impatient", "impatient"),
        ("frustrated", "frustrated"),
    ],
)
def test_all_five_personalities_and_difficulty_levels(personality, expected_emotion):
    for difficulty in ("easy", "medium", "hard"):
        res = client.post(
            "/api/customer-simulation/sessions",
            headers={"X-Trainee-ID": "trainee-p"},
            json={
                "scenario_key": "delayed_refund",
                "personality": personality,
                "difficulty": difficulty,
            },
        )
        assert res.status_code == 201
        data = res.json()
        assert data["personality"] == personality
        assert data["difficulty"] == difficulty
        assert data["current_emotion"] == expected_emotion


def test_full_conversation_lifecycle_history_continue_and_end():
    headers = {"X-Trainee-ID": "trainee-flow"}

    # 1. Create & Start
    created = client.post(
        "/api/customer-simulation/sessions",
        headers=headers,
        json={
            "scenario_key": "delivery_delay",
            "personality": "angry",
            "difficulty": "medium",
            "product_name": "PulseWatch S4 Smartwatch",
        },
    ).json()
    sim_id = created["simulation_id"]
    profile_id = created["profile_id"]

    start_data = client.post(f"/api/customer-simulation/sessions/{sim_id}/start", headers=headers).json()
    assert start_data["session"]["status"] == "active"
    initial_score = start_data["session"]["emotion_score"]

    # 2. Validation check: reject empty/whitespace trainee message
    bad_msg = client.post(
        f"/api/customer-simulation/sessions/{sim_id}/messages",
        headers=headers,
        json={"message_text": "   "},
    )
    assert bad_msg.status_code == 422

    # 3. Empathetic + actionable message improves emotion and reveals clue gradually
    turn1 = client.post(
        f"/api/customer-simulation/sessions/{sim_id}/messages",
        headers=headers,
        json={
            "message_text": "I am very sorry for the shipping delay. Let me verify your order number and refund your express shipping fee today."
        },
    )
    assert turn1.status_code == 201
    t1_data = turn1.json()
    assert t1_data["trainee_message"]["sender"] == "trainee"
    assert t1_data["customer_reply"]["sender"] == "customer"
    assert t1_data["session"]["emotion_score"] > initial_score
    assert t1_data["session"]["revealed_stage"] >= 1
    assert t1_data["session"]["profile"]["profile_id"] == profile_id

    # 4. Second turn confirms conversation memory & non-repetitive reply
    turn2 = client.post(
        f"/api/customer-simulation/sessions/{sim_id}/messages",
        headers=headers,
        json={
            "message_text": "Thank you for confirming. I have expedited a replacement shipment and emailed tracking arriving in 2 business days."
        },
    )
    assert turn2.status_code == 201
    t2_data = turn2.json()
    assert t2_data["customer_reply"]["message_text"] != t1_data["customer_reply"]["message_text"]

    # 5. Retrieve messages
    msgs_res = client.get(f"/api/customer-simulation/sessions/{sim_id}/messages", headers=headers)
    assert msgs_res.status_code == 200
    msgs = msgs_res.json()
    assert len(msgs) == 5  # opening + 2 trainee + 2 customer

    # 6. User-specific isolation: different trainee cannot access this session
    other_res = client.get(
        f"/api/customer-simulation/sessions/{sim_id}",
        headers={"X-Trainee-ID": "other-trainee"},
    )
    assert other_res.status_code == 404

    other_list = client.get(
        "/api/customer-simulation/sessions",
        headers={"X-Trainee-ID": "other-trainee"},
    ).json()
    assert len(other_list) == 0

    # 7. End simulation -> generates evaluation report & rejects new messages while completed
    end_res = client.post(f"/api/customer-simulation/sessions/{sim_id}/end", headers=headers)
    assert end_res.status_code == 200
    end_data = end_res.json()
    assert end_data["status"] == "completed"
    assert end_data["ended_at"] is not None
    ev = end_data["evaluation_report"]
    assert ev is not None
    assert 0 <= ev["score"] <= 100
    assert ev["grade"] in {"A+", "A", "B", "C", "D"}
    assert len(ev["strengths"]) >= 1
    assert len(ev["weaknesses"]) >= 1
    assert len(ev["improvement_suggestions"]) >= 1
    assert ev["evaluation_mode"] == "demo"

    # 7b. Knowledge Base suggestions endpoint
    kb_res = client.get(f"/api/customer-simulation/sessions/{sim_id}/kb-suggestions", headers=headers)
    assert kb_res.status_code == 200
    kb_data = kb_res.json()
    assert len(kb_data["suggested_replies"]) >= 1
    assert len(kb_data["action_checklist"]) >= 1
    assert len(kb_data["articles"]) >= 1

    # 7c. Interactive Dashboard endpoint
    dash_res = client.get("/api/customer-simulation/dashboard", headers=headers)
    assert dash_res.status_code == 200
    dash = dash_res.json()
    assert dash["completed_simulations"] == 1
    assert dash["average_score"] == ev["score"]
    assert dash["best_score"] == ev["score"]
    assert len(dash["score_trend"]) == 1
    assert len(dash["scenario_breakdown"]) == 1

    blocked = client.post(
        f"/api/customer-simulation/sessions/{sim_id}/messages",
        headers=headers,
        json={"message_text": "One more thing"},
    )
    assert blocked.status_code == 409

    # 8. Continue simulation -> reactivates with history intact
    cont_res = client.post(f"/api/customer-simulation/sessions/{sim_id}/continue", headers=headers)
    assert cont_res.status_code == 200
    cont_data = cont_res.json()
    assert cont_data["status"] == "active"
    assert len(cont_data["messages"]) == 5

    turn3 = client.post(
        f"/api/customer-simulation/sessions/{sim_id}/messages",
        headers=headers,
        json={"message_text": "Is there anything else I can assist you with on this order?"},
    )
    assert turn3.status_code == 201


def test_openai_live_mode_with_mocked_sdk(monkeypatch):
    from backend.app.config import settings

    monkeypatch.setattr(settings, "openai_api_key", "sk-real-looking-test-key-123456")
    headers = {"X-Trainee-ID": "trainee-openai"}

    mock_completion_open = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "reply": "Hi, my card was declined twice on order ORD-2026-11111 yet I see pending charges!",
                            "emotion": "frustrated",
                            "emotion_score": 32,
                            "revealed_clue": None,
                        }
                    )
                )
            )
        ]
    )
    mock_completion_turn = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(
                    content=json.dumps(
                        {
                            "reply": "Oh, good catch—I actually updated my corporate billing ZIP last month when we moved.",
                            "emotion": "reassured",
                            "emotion_score": 68,
                            "revealed_clue": "The billing ZIP code on my new corporate card was updated last month after our office moved.",
                        }
                    )
                )
            )
        ]
    )

    mock_client_instance = MagicMock()
    mock_client_instance.chat.completions.create.side_effect = [
        mock_completion_open,
        mock_completion_turn,
    ]

    with patch("openai.OpenAI", return_value=mock_client_instance):
        created = client.post(
            "/api/customer-simulation/sessions",
            headers=headers,
            json={
                "scenario_key": "payment_failure",
                "personality": "frustrated",
                "difficulty": "hard",
            },
        ).json()
        assert created["llm_mode"] == "openai"

        started = client.post(
            f"/api/customer-simulation/sessions/{created['simulation_id']}/start",
            headers=headers,
        )
        assert started.status_code == 200
        assert started.json()["llm_mode"] == "openai"
        assert started.json()["notice"] is None

        turn = client.post(
            f"/api/customer-simulation/sessions/{created['simulation_id']}/messages",
            headers=headers,
            json={"message_text": "I understand how alarming duplicate holds look. Did your billing ZIP change recently?"},
        )
        assert turn.status_code == 201
        tdata = turn.json()
        assert tdata["llm_mode"] == "openai"
        assert tdata["emotion_changed"] is True
        assert tdata["current_emotion"] == "reassured"
        assert tdata["session"]["revealed_stage"] == 1

        # Verify OpenAI received system prompt + conversation history
        second_call_kwargs = mock_client_instance.chat.completions.create.call_args_list[1].kwargs
        sent_messages = second_call_kwargs["messages"]
        assert sent_messages[0]["role"] == "system"
        assert "HARD difficulty" in sent_messages[0]["content"]
        assert any(m["role"] == "user" and "billing ZIP" in m["content"] for m in sent_messages)


def test_openai_failure_returns_explicit_error_never_fakes_success(monkeypatch):
    from openai import APITimeoutError, RateLimitError
    from backend.app.config import settings

    monkeypatch.setattr(settings, "openai_api_key", "sk-real-looking-test-key-123456")
    headers = {"X-Trainee-ID": "trainee-err"}

    created = client.post(
        "/api/customer-simulation/sessions",
        headers=headers,
        json={
            "scenario_key": "product_not_working",
            "personality": "confused",
            "difficulty": "easy",
        },
    ).json()
    sim_id = created["simulation_id"]

    mock_client_instance = MagicMock()
    mock_client_instance.chat.completions.create.side_effect = APITimeoutError(request=MagicMock())

    with patch("openai.OpenAI", return_value=mock_client_instance):
        res_timeout = client.post(f"/api/customer-simulation/sessions/{sim_id}/start", headers=headers)
        assert res_timeout.status_code == 504
        assert res_timeout.json()["detail"]["code"] == "openai_timeout"

    # Verify session stayed in 'created' state and no fake customer message was saved
    sess_after = client.get(f"/api/customer-simulation/sessions/{sim_id}", headers=headers).json()
    assert sess_after["status"] == "created"
    assert len(sess_after["messages"]) == 0

    # Also verify RateLimitError returns 429
    mock_response = MagicMock()
    mock_response.status_code = 429
    mock_client_instance.chat.completions.create.side_effect = RateLimitError(
        message="Rate limit reached",
        response=mock_response,
        body=None,
    )
    with patch("openai.OpenAI", return_value=mock_client_instance):
        res_rl = client.post(f"/api/customer-simulation/sessions/{sim_id}/start", headers=headers)
        assert res_rl.status_code == 429
        assert res_rl.json()["detail"]["code"] == "openai_rate_limit"


def test_disallow_demo_mode_fails_cleanly_when_openai_missing():
    res = client.post(
        "/api/customer-simulation/sessions",
        json={
            "scenario_key": "order_cancellation",
            "personality": "polite",
            "difficulty": "easy",
            "allow_demo_mode": False,
        },
    )
    assert res.status_code == 503


def test_health_and_react_simulator_screen_routes():
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "healthy"

    api_health = client.get("/api/health")
    assert api_health.status_code == 200

    screen = client.get("/customer-simulator")
    assert screen.status_code == 200
    assert "text/html" in screen.headers.get("content-type", "")
    assert "Customer Simulation Agent" in screen.text
    assert "/simulator-ui/" in screen.text

    redir = client.get("/customer-simulator.html", follow_redirects=False)
    assert redir.status_code == 307
    assert redir.headers["location"] == "/customer-simulator"
