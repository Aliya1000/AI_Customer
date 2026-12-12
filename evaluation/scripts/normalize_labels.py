import re


def clean(text):
    text = str(text).lower().strip()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


INTENT_RULES = {
    "refund_status": [
        r"\brefund\b.*\b(status|delay|pending|tracking|timeline|not received)\b",
        r"\b(status|delayed|pending|missing|overdue)\b.*\brefund\b"
    ],

    "refund_request": [
        r"\brefund\b",
        r"\bmoney back\b",
        r"\breimbursement\b"
    ],

    "billing_issue": [
        r"\bbilling\b",
        r"\bduplicate (charge|payment)\b",
        r"\bdouble (charge|payment|billing)\b",
        r"\bunauthorized (charge|payment|transaction)\b",
        r"\binvoice\b",
        r"\bovercharg",
        r"\bpayment dispute\b"
    ],

    "delivery_delay": [
        r"\b(delivery|shipping|shipment|package)\b",
        r"\border tracking\b",
        r"\blate order\b"
    ],

    "account_access": [
        r"\b(login|log in|password|authentication)\b",
        r"\baccount access\b",
        r"\baccount lock",
        r"\baccount recovery\b"
    ],

    "cancellation": [
        r"\bcancel",
        r"\bsubscription termination\b"
    ],

    "technical_problem": [
        r"\btechnical\b",
        r"\b(troubleshooting|malfunction|defect|connectivity)\b",
        r"\b(hardware|software|bluetooth|crash)\b",
        r"\bproduct failure\b"
    ],

    "complaint": [
        r"\bcomplaint\b",
        r"\bpoor service\b",
        r"\bservice quality\b",
        r"\bdissatisfaction\b",
        r"\brude\b"
    ],

    "general_inquiry": [
        r"\bgeneral (inquiry|question|information)\b",
        r"\bwarranty\b",
        r"\b(operating|business|support) hours\b",
        r"\bproduct information\b"
    ],

    "other": [
        r"\bother\b",
        r"\b(greeting|gratitude|appreciation)\b",
        r"\b(acknowledgment|acknowledgement)\b",
        r"\bpositive feedback\b",
        r"\bthank"
    ]
}


def normalize_intent(raw):
    text = clean(raw)

    if text.replace(" ", "_") in INTENT_RULES:
        return text.replace(" ", "_")

    matches = [
        label
        for label, patterns in INTENT_RULES.items()
        if any(re.search(p, text) for p in patterns)
    ]

    # Refund status is more specific than refund request.
    if "refund_status" in matches:
        if "refund_request" in matches:
            matches.remove("refund_request")

    if len(matches) == 1:
        return matches[0]

    if len(matches) > 1:
        return "ambiguous"

    return "unmapped"


def normalize_sentiment(raw):
    text = clean(raw)

    rules = {
        "negative": (
            r"\b(negative|angry|frustrated|annoyed|"
            r"upset|worried|concerned|disappointed|irritated|"
            r"dissatisfied)\b"
        ),
        "positive": (
            r"\b(positive|satisfied|happy|grateful|"
            r"appreciative|pleased)\b"
        ),
        "neutral": (
            r"\b(neutral|calm|inquiring|factual)\b"
        )
    }

    matches = [
        label
        for label, pattern in rules.items()
        if re.search(pattern, text)
    ]

    if len(matches) == 1:
        return matches[0]

    if len(matches) > 1:
        return "ambiguous"

    return "unmapped"
