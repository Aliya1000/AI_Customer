import re

SENTIMENTS = [
    "Happy", "Satisfied", "Neutral", "Confused",
    "Innocuous", "Disappointed", "Frustrated", "Angry"
]

INTENT_RULES = [
    ("Refund_Request", r"\b(refund|money back|reimburse)\b"),
    ("Cancellation", r"\b(cancel|cancellation|stop my order)\b"),
    ("Order_Status", r"\b(order status|where is my order|tracking|delivery|shipment)\b"),
    ("Warranty_Claim", r"\b(warranty|guarantee|replacement)\b"),
    ("Product_Issue", r"\b(broken|damaged|defective|faulty|cracked)\b"),
    ("Billing_Issue", r"\b(billing|invoice|overcharged|payment|charged twice)\b"),
    ("Technical_Support", r"\b(connect|connection|not working|technical|setup|error|issue)\b"),
]

KEYWORDS = {
    "Angry": ["furious", "unacceptable", "worst", "ridiculous", "hate", "angry"],
    "Frustrated": ["frustrated", "annoyed", "fed up", "still waiting", "again", "not resolved"],
    "Disappointed": ["disappointed", "let down", "expected better"],
    "Confused": ["confused", "don't understand", "unclear", "not sure", "what do you mean"],
    "Satisfied": ["thank you", "thanks", "resolved", "appreciate your help", "perfect"],
    "Happy": ["happy", "wonderful", "awesome", "excellent", "great"],
}

LEVELS = {
    "Angry": 10,
    "Frustrated": 8,
    "Disappointed": 6,
    "Confused": 5,
    "Satisfied": 1,
    "Happy": 1,
    "Neutral": 2,
}


def _message_text(message):
    return str(
        message.get("message_text", message.get("content", ""))
    ).strip()


def _detect_sentiment(text):
    lowered = text.lower()

    for sentiment in (
        "Angry", "Frustrated", "Disappointed",
        "Confused", "Satisfied", "Happy"
    ):
        if any(word in lowered for word in KEYWORDS[sentiment]):
            return sentiment, LEVELS[sentiment]

    return "Neutral", LEVELS["Neutral"]


def analyze_conversation(messages):
    customer_messages = [
        _message_text(message)
        for message in messages
        if str(message.get("sender", "")).lower() == "customer"
        and _message_text(message)
    ]

    if not customer_messages:
        return {
            "intent": "General_Inquiry",
            "sentiment": "Neutral",
            "emotional_state": "Neutral",
            "frustration_level": 0,
            "satisfaction_trend": "Stable",
            "reason": "No customer messages available.",
            "requires_escalation": False,
        }

    conversation = " ".join(customer_messages).lower()
    latest_message = customer_messages[-1]

    intent = "General_Inquiry"
    for name, pattern in INTENT_RULES:
        if re.search(pattern, conversation):
            intent = name
            break

    sentiment, frustration = _detect_sentiment(latest_message)

    scores = [
        _detect_sentiment(message)[1]
        for message in customer_messages
    ]

    if len(scores) < 2:
        trend = "Stable"
    elif scores[-1] <= scores[0] - 2:
        trend = "Improving"
    elif scores[-1] >= scores[0] + 2:
        trend = "Declining"
    else:
        trend = "Stable"

    escalation_words = [
        "manager", "supervisor", "complaint",
        "legal action", "escalate"
    ]

    requires_escalation = (
        frustration >= 8
        or sentiment == "Angry"
        or any(word in conversation for word in escalation_words)
    )

    return {
        "intent": intent,
        "sentiment": sentiment,
        "emotional_state": sentiment,
        "frustration_level": frustration,
        "satisfaction_trend": trend,
        "reason": (
            f"Customer intent is {intent}. "
            f"The latest customer message indicates {sentiment} emotion. "
            f"Analysis considered {len(customer_messages)} customer message(s)."
        ),
        "requires_escalation": requires_escalation,
    }
