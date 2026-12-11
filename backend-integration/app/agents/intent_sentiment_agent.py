import re

INTENT_RULES = [
    ("Refund_Request", r"\b(refund|money back|reimburse)\b"),
    ("Cancellation", r"\b(cancel|cancellation|stop my order)\b"),
    ("Order_Status", r"\b(order status|where is my order|tracking|delivery|shipment)\b"),
    ("Warranty_Claim", r"\b(warranty|guarantee|replacement)\b"),
    ("Product_Issue", r"\b(broken|damaged|defective|faulty|cracked)\b"),
    ("Billing_Issue", r"\b(billing|invoice|overcharged|payment|charged twice)\b"),
    ("Technical_Support", r"\b(connect|connection|not working|technical|setup|error|issue)\b"),
]

EMOTION_KEYWORDS = {
    "angry": ["furious", "unacceptable", "worst", "ridiculous", "hate", "angry"],
    "frustrated": ["frustrated", "annoyed", "fed up", "still waiting", "again", "not resolved"],
    "worried": ["worried", "concerned", "afraid", "anxious", "scared"],
    "confused": ["confused", "don't understand", "unclear", "not sure", "what do you mean"],
    "satisfied": ["thank you", "thanks", "resolved", "appreciate your help", "perfect", "great", "excellent"],
}

LEVELS = {
    "angry": 10, "frustrated": 8, "worried": 6,
    "confused": 5, "calm": 2, "satisfied": 1,
}


def _message_text(message):
    return str(message.get("message_text", message.get("content", ""))).strip()


def _detect_emotion(message_text):
    lowered = message_text.lower()
    for emotion in ("angry", "frustrated", "worried", "confused", "satisfied"):
        if any(word in lowered for word in EMOTION_KEYWORDS[emotion]):
            return emotion, LEVELS[emotion]
    return "calm", LEVELS["calm"]


def analyze_conversation(messages):
    customer_messages = [
        _message_text(m) for m in messages
        if str(m.get("sender", "")).lower() == "customer" and _message_text(m)
    ]

    if not customer_messages:
        return {
            "intent": "General_Inquiry",
            "sentiment": "Neutral",
            "emotional_state": "calm",
            "frustration_level": 0,
            "satisfaction_trend": "Stable",
            "reason": "No customer messages available for analysis.",
            "requires_escalation": False,
        }

    conversation = " ".join(customer_messages).lower()
    intent = "General_Inquiry"
    for label, pattern in INTENT_RULES:
        if re.search(pattern, conversation):
            intent = label
            break

    emotional_state, frustration = _detect_emotion(customer_messages[-1])
    sentiment = (
        "Positive" if emotional_state == "satisfied"
        else "Negative" if emotional_state in {"worried", "frustrated", "angry"}
        else "Neutral"
    )

    scores = [_detect_emotion(m)[1] for m in customer_messages]
    if len(scores) < 2:
        trend = "Stable"
    elif scores[-1] <= scores[0] - 2:
        trend = "Improving"
    elif scores[-1] >= scores[0] + 2:
        trend = "Declining"
    else:
        trend = "Stable"

    escalation_terms = ("manager", "supervisor", "complaint", "legal action", "escalate")
    requires_escalation = (
        emotional_state in {"angry", "frustrated"}
        or frustration >= 8
        or any(term in conversation for term in escalation_terms)
    )

    return {
        "intent": intent,
        "sentiment": sentiment,
        "emotional_state": emotional_state,
        "frustration_level": frustration,
        "satisfaction_trend": trend,
        "reason": (
            f"Detected {intent}. Latest customer emotion: {emotional_state}. "
            f"Analyzed {len(customer_messages)} customer message(s)."
        ),
        "requires_escalation": requires_escalation,
    }
