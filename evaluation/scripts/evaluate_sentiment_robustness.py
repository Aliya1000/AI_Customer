import argparse
import json
import time
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd

from backend.app.llm.fallback_service import FallbackLLMService
from evaluation.scripts.normalize_labels import (
    normalize_intent,
    normalize_sentiment
)


class LiveOnlyService(FallbackLLMService):

    def _invoke_with_fallback(self, run_provider_fn, mock_fn):
        return run_provider_fn("groq")


parser = argparse.ArgumentParser()
parser.add_argument("--delay", type=float, default=30)
args = parser.parse_args()

service = LiveOnlyService(providers=["groq"])

with open("evaluation/datasets/sentiment_robustness.json") as f:
    dataset = json.load(f)

run_id = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

output = Path(
    f"evaluation/results/sentiment_robustness_{run_id}.jsonl"
)

results = []


def evaluate(case, persona, experiment):

    session = {
        "session_id": f"{case['test_id']}-{persona}",
        "interaction_mode": "manual",
        "product_name": "Generic Consumer Product",
        "product_context": "General customer support",
        "customer_scenario": "Customer support inquiry",
        "persona": persona,
        "emotional_progression": "stable",
        "status": "active"
    }

    messages = list(case.get("history", []))

    messages.append({
        "sender": "customer",
        "message_text": case["message"]
    })

    record = {
        "run_id": run_id,
        "experiment": experiment,
        "test_id": case["test_id"],
        "persona": persona,
        "message": case["message"],
        "history": case.get("history", []),
        "provider": "groq",
        "model": service.model_names["groq"],
        "expected_intent": case.get("expected_intent"),
        "expected_sentiment": case.get("expected_sentiment"),
        "raw_intent": "",
        "raw_sentiment": "",
        "predicted_intent": "error",
        "predicted_sentiment": "error",
        "status": "ERROR",
        "error": ""
    }

    start = time.perf_counter()

    try:

        result = service.generate_agent_outputs(
            session=session,
            messages=messages,
            rag_context=[],
            product=None
        )

        query = result.query_analysis

        record.update({
            "raw_intent": query.intent,
            "raw_sentiment": query.sentiment,
            "predicted_intent": normalize_intent(query.intent),
            "predicted_sentiment": normalize_sentiment(
                query.sentiment
            ),
            "status": "PASS"
        })

    except Exception as exc:
        record["error"] = type(exc).__name__

    record["latency_seconds"] = round(
        time.perf_counter() - start, 3
    )

    results.append(record)

    with output.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    print("\n" + "=" * 60)
    print("Test:", case["test_id"])
    print("Experiment:", experiment)
    print("Persona:", persona)
    print("Message:", case["message"])
    print("Expected intent:", record["expected_intent"])
    print("Raw intent:", record["raw_intent"])
    print("Predicted intent:", record["predicted_intent"])
    print("Expected sentiment:", record["expected_sentiment"])
    print("Raw sentiment:", record["raw_sentiment"])
    print("Predicted sentiment:", record["predicted_sentiment"])
    print("Latency:", record["latency_seconds"])
    print("Status:", record["status"])

    if record["error"]:
        print("Error:", record["error"])

    time.sleep(args.delay)


personas = [
    "Standard",
    "Angry",
    "Patient",
    "Confused",
    "Impatient"
]

print("\nPERSONA BIAS EXPERIMENT")

for case in dataset["persona_bias"]:
    for persona in personas:
        evaluate(case, persona, "persona_bias")


print("\nCONTEXT AWARENESS EXPERIMENT")

for case in dataset["context_awareness"]:
    evaluate(case, "Standard", "context_awareness")


df = pd.DataFrame(results)

print("\n" + "=" * 60)
print("ROBUSTNESS BENCHMARK SUMMARY")

print("Total tests:", len(df))
print("Successful executions:", (df["status"] == "PASS").sum())
print("Execution failures:", (df["status"] == "ERROR").sum())

bias = df[df["experiment"] == "persona_bias"].copy()

print("\nPERSONA BIAS RESULTS")

for test_id, group in bias.groupby("test_id"):

    valid = group[group["status"] == "PASS"]

    predictions = valid["predicted_sentiment"].tolist()

    correct = (
        group["predicted_sentiment"]
        == group["expected_sentiment"]
    ).sum()

    consistent = (
        len(valid) == 5
        and len(set(predictions)) == 1
        and predictions[0] in [
            "positive", "negative", "neutral"
        ]
    )

    print("\nTest:", test_id)
    print("Predictions:", predictions)
    print("Consistent across all personas:", consistent)
    print("Correct:", correct, "/", len(group))

    print(group[[
        "persona",
        "raw_sentiment",
        "predicted_sentiment",
        "status"
    ]].to_string(index=False))


context = df[df["experiment"] == "context_awareness"]

accuracy = (
    context["predicted_intent"]
    == context["expected_intent"]
).mean()

print("\nCONTEXT AWARENESS RESULTS")

print(
    "Context-dependent intent accuracy:",
    round(accuracy * 100, 2),
    "%"
)

print(context[[
    "test_id",
    "expected_intent",
    "raw_intent",
    "predicted_intent",
    "status"
]].to_string(index=False))

print("\nResults saved to:", output)
