"""Scenario catalog and realistic customer profile generator for Customer Simulation Agent."""

from datetime import datetime, timedelta, timezone
import random
from typing import Any, Dict, List, Optional
import uuid

try:
    from backend.app.schemas.customer_simulation import (
        DifficultyDefinition,
        PersonalityDefinition,
        ScenarioDefinition,
    )
except ImportError:
    from app.schemas.customer_simulation import (
        DifficultyDefinition,
        PersonalityDefinition,
        ScenarioDefinition,
    )

SCENARIOS: List[ScenarioDefinition] = [
    ScenarioDefinition(
        key="damaged_product",
        title="Damaged Product",
        category="Hardware & Fulfillment",
        summary="Customer received an item with visible physical damage or broken components upon unboxing.",
        default_product="AeroSound Pro ANC Headphones",
        recommended_difficulty="medium",
    ),
    ScenarioDefinition(
        key="delayed_refund",
        title="Delayed Refund",
        category="Billing & Refunds",
        summary="Customer returned an item or cancelled an order over 10 days ago and has not received the refund.",
        default_product="PulseWatch S4 Smartwatch",
        recommended_difficulty="medium",
    ),
    ScenarioDefinition(
        key="repeated_login_failure",
        title="Repeated Login Failure",
        category="Account & Authentication",
        summary="Customer is locked out after multiple failed sign-in and MFA attempts ahead of an urgent deadline.",
        default_product="CloudDesk CRM Pro Subscription",
        recommended_difficulty="easy",
    ),
    ScenarioDefinition(
        key="payment_failure",
        title="Payment Failure",
        category="Billing & Checkout",
        summary="Customer's card was declined at checkout yet shows a pending hold on their bank statement.",
        default_product="CloudDesk CRM Pro Subscription",
        recommended_difficulty="medium",
    ),
    ScenarioDefinition(
        key="order_cancellation",
        title="Order Cancellation",
        category="Orders & Fulfillment",
        summary="Customer wants to cancel an order before dispatch or disputes a cancellation fee.",
        default_product="AeroSound Pro ANC Headphones",
        recommended_difficulty="easy",
    ),
    ScenarioDefinition(
        key="delivery_delay",
        title="Delivery Delay",
        category="Logistics & Shipping",
        summary="Express shipment is days past its guaranteed delivery date with stalled carrier tracking.",
        default_product="PulseWatch S4 Smartwatch",
        recommended_difficulty="hard",
    ),
    ScenarioDefinition(
        key="wrong_product_received",
        title="Wrong Product Received",
        category="Fulfillment & Warehouse",
        summary="Package arrived containing a completely different model or lower-tier product than ordered.",
        default_product="AeroSound Pro ANC Headphones",
        recommended_difficulty="medium",
    ),
    ScenarioDefinition(
        key="product_not_working",
        title="Product Not Working",
        category="Technical Troubleshooting",
        summary="Device fails to power on, pair, or function properly shortly after setup or a recent update.",
        default_product="PulseWatch S4 Smartwatch",
        recommended_difficulty="hard",
    ),
]

SCENARIO_MAP: Dict[str, ScenarioDefinition] = {s.key: s for s in SCENARIOS}

PERSONALITIES: List[PersonalityDefinition] = [
    PersonalityDefinition(
        key="angry",
        label="Angry",
        description="Highly upset, demanding immediate resolution, sensitive to scripted apologies.",
        initial_emotion="angry",
        base_emotion_score=20,
    ),
    PersonalityDefinition(
        key="polite",
        label="Polite",
        description="Courteous, respectful, patient, and cooperative when given clear steps.",
        initial_emotion="calm",
        base_emotion_score=80,
    ),
    PersonalityDefinition(
        key="confused",
        label="Confused",
        description="Unsure about technical terms or account details; needs simple step-by-step guidance.",
        initial_emotion="confused",
        base_emotion_score=52,
    ),
    PersonalityDefinition(
        key="impatient",
        label="Impatient",
        description="In a hurry, prefers brief direct answers, dislikes repetitive verification.",
        initial_emotion="impatient",
        base_emotion_score=38,
    ),
    PersonalityDefinition(
        key="frustrated",
        label="Frustrated",
        description="Exhausted after prior failed attempts; cautious and skeptical until concrete action is taken.",
        initial_emotion="frustrated",
        base_emotion_score=30,
    ),
]

PERSONALITY_MAP: Dict[str, PersonalityDefinition] = {p.key: p for p in PERSONALITIES}

DIFFICULTIES: List[DifficultyDefinition] = [
    DifficultyDefinition(
        key="easy",
        label="Easy",
        description="Cooperative customer who shares requested order details promptly and responds well to standard empathy.",
        response_complexity="Simple, direct messages with clear issue statements.",
        detail_reveal_pace="Shares relevant details readily when asked.",
    ),
    DifficultyDefinition(
        key="medium",
        label="Medium",
        description="Realistic mixed responses; expects accurate verification and concrete next steps before calming down.",
        response_complexity="Moderate detail, occasional skepticism, expects policy clarity.",
        detail_reveal_pace="Reveals hidden details gradually across 2-3 focused questions.",
    ),
    DifficultyDefinition(
        key="hard",
        label="Hard",
        description="High-pressure edge case; challenges vague answers, withholds details initially, and requires strong de-escalation.",
        response_complexity="Nuanced, skeptical replies with follow-up edge questions.",
        detail_reveal_pace="Only reveals critical clues after empathy and targeted probing.",
    ),
]

DIFFICULTY_MAP: Dict[str, DifficultyDefinition] = {d.key: d for d in DIFFICULTIES}

_CUSTOMER_NAMES = [
    "Maya Lin",
    "Jordan Alvarez",
    "Priya Nair",
    "Daniel Okafor",
    "Elena Rostova",
    "Marcus Vance",
    "Hannah Lindqvist",
    "Tariq Mahmood",
    "Claire Beaumont",
    "Rohan Kulkarni",
]

_SCENARIO_BLUEPRINTS: Dict[str, Dict[str, Any]] = {
    "damaged_product": {
        "issue_template": "Unboxed my {product} today and found a cracked housing and crushed inner packaging.",
        "hidden_details": [
            "The outer shipping box had a crushed corner and wet tape when the courier dropped it off.",
            "The left side produces a loud static rattle when powered on, though the serial sticker is intact.",
            "I already took three photos of the damaged box and serial label if you need them for a replacement claim.",
        ],
        "prior_events": [
            ("Delivered by carrier", "Package marked 'Left at front porch' yesterday."),
            ("Chatbot triage", "Automated bot asked for order number before transferring to live support."),
        ],
    },
    "delayed_refund": {
        "issue_template": "Returned my {product} 12 days ago and the refund still has not appeared on my card.",
        "hidden_details": [
            "Carrier return tracking confirms the warehouse signed for the parcel 9 business days ago.",
            "I originally paid using a Visa debit card ending in 4821 that is still active.",
            "Earlier I received an automated email saying 'Return inspected' 6 days ago, but no credit note followed.",
        ],
        "prior_events": [
            ("RMA return shipped", "Return label scanned at regional hub 12 days ago."),
            ("Follow-up email", "No reply received to ticket opened 4 days ago."),
        ],
    },
    "repeated_login_failure": {
        "issue_template": "Cannot sign into my {product} admin account—every login attempt locks me out after 2FA.",
        "hidden_details": [
            "My company changed my primary email alias last week, though the old username still autofills in my browser.",
            "The authenticator app generates a 6-digit code, but the page refreshes with 'Session expired' instead of signing in.",
            "I tried resetting the password twice, and now I see a temporary 30-minute security lock banner.",
        ],
        "prior_events": [
            ("Password reset request", "Two reset emails triggered within 20 minutes today."),
            ("Security lockout alert", "Account flagged for unusual login retries."),
        ],
    },
    "payment_failure": {
        "issue_template": "Checkout failed for my {product} renewal, yet my bank app shows two pending charges.",
        "hidden_details": [
            "The billing ZIP code on my new corporate card was updated last month after our office moved.",
            "My bank sent an SMS fraud-check prompt right as the checkout spinner timed out.",
            "The invoice status in my account portal still says 'Past Due — Action Required' despite the pending bank holds.",
        ],
        "prior_events": [
            ("Failed renewal attempt", "Gateway returned AVS / 3DS timeout error during checkout."),
            ("Second retry", "Customer retried 5 minutes later; duplicate authorization hold appeared."),
        ],
    },
    "order_cancellation": {
        "issue_template": "Need to cancel my {product} order immediately because I selected the wrong billing tier/edition.",
        "hidden_details": [
            "I placed the order less than 2 hours ago, and the status still reads 'Preparing for shipment'.",
            "I used a promotional voucher worth $25 on this order and want to know if it can be restored.",
            "If cancellation is blocked, I need to know whether I can refuse delivery or switch the order item.",
        ],
        "prior_events": [
            ("Order confirmation", "Order placed earlier today with standard ground shipping."),
            ("Self-service attempt", "Cancel button was greyed out in the web order portal."),
        ],
    },
    "delivery_delay": {
        "issue_template": "Paid extra for 2-day express shipping on my {product}, and it is now 5 days overdue.",
        "hidden_details": [
            "Tracking has been stuck on 'Departed Sort Facility — Memphis' for 72 hours with zero updates.",
            "I ordered this specifically for a client presentation scheduled for tomorrow morning.",
            "I paid $19.99 extra for guaranteed express delivery and expect that shipping fee refunded at minimum.",
        ],
        "prior_events": [
            ("Express shipment dispatched", "Label created 6 days ago; promised delivery window missed."),
            ("Carrier status check", "Automated tracking still shows 'In Transit — Delayed'."),
        ],
    },
    "wrong_product_received": {
        "issue_template": "Opened my shipment expecting my {product}, but received an entry-level accessory kit instead.",
        "hidden_details": [
            "The packing slip inside the box actually has another customer's name and order number on it.",
            "The outer shipping label has my correct address, meaning the warehouse mixed up the labels.",
            "I need the correct item shipped urgently before I travel next week, and I do not have a printer for a return label.",
        ],
        "prior_events": [
            ("Package delivered", "Courier delivered sealed carton 3 hours ago."),
            ("Order verification", "Customer verified invoice matches original {product} SKU."),
        ],
    },
    "product_not_working": {
        "issue_template": "My {product} completely stopped responding right after yesterday's firmware/software update.",
        "hidden_details": [
            "When I hold the power button for 5 seconds, the status LED flashes amber three times and turns off.",
            "I already charged it overnight using the original USB-C cable and tried two different wall outlets.",
            "The mobile companion app briefly detects the device serial ID before dropping the connection with Error E-402.",
        ],
        "prior_events": [
            ("Firmware update", "v3.4.2 update interrupted at 88% when phone locked."),
            ("Basic restart tried", "Customer attempted soft reboot without success."),
        ],
    },
}


def generate_customer_profile(
    scenario_key: str,
    personality: str,
    difficulty: str,
    product_name: Optional[str] = None,
    user_id: str = "default-trainee",
) -> Dict[str, Any]:
    """Generates a realistic, internally consistent fictional customer profile."""
    scenario = SCENARIO_MAP[scenario_key]
    resolved_product = (product_name or "").strip() or scenario.default_product
    blueprint = _SCENARIO_BLUEPRINTS[scenario_key]

    rng = random.Random()
    customer_name = rng.choice(_CUSTOMER_NAMES)
    customer_code = f"CUST-{rng.randint(10000, 99999)}"
    order_id = f"ORD-{datetime.now(timezone.utc).year}-{rng.randint(10000, 99999)}"
    now = datetime.now(timezone.utc)

    prior_history: List[Dict[str, str]] = []
    for idx, (channel, summary) in enumerate(blueprint["prior_events"], start=1):
        event_time = (now - timedelta(days=max(1, 4 - idx))).strftime("%Y-%m-%d %H:%M UTC")
        prior_history.append(
            {
                "date": event_time,
                "channel": channel,
                "summary": summary.format(product=resolved_product),
            }
        )

    return {
        "profile_id": f"PRF-{uuid.uuid4().hex[:10].upper()}",
        "user_id": user_id,
        "customer_code": customer_code,
        "customer_name": customer_name,
        "product_name": resolved_product,
        "order_id": order_id,
        "customer_issue": blueprint["issue_template"].format(product=resolved_product),
        "previous_interaction_history": prior_history,
        "hidden_details": list(blueprint["hidden_details"]),
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
