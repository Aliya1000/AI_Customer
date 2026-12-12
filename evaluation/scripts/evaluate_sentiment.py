import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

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
parser.add_argument("--limit", type=int, default=30)
parser.add_argument("--offset", type=int, default=0)
parser.add_argument("--delay", type=float, default=15)
args = parser.parse_args()

service = LiveOnlyService(providers=["groq"])

df = pd.read_csv(
    "evaluation/datasets/sentiment_intent_benchmark.csv"
).iloc[args.offset:args.offset + args.limit]

run_id = datetime.now(timezone.utc).strftime(
    "%Y%m%dT%H%M%S%fZ"
)

output = Path(
    f"evaluation/results/sentiment_predictions_{run_id}.jsonl"
)

results = []

for _, row in df.iterrows():

    session = {
        "session_id": row["test_id"],
        "interaction_mode": "manual",
        "product_name": "Generic Consumer Product",
        "product_context": "General customer support",
        "customer_scenario": "Customer support inquiry",
        "persona": "Standard",
        "emotional_progression": "stable",
        "status": "active"
    }

    messages = [
        {
            "sender": "customer",
            "message_text": row["customer_message"]
        }
    ]

    record = row.to_dict()

    record.update({
        "run_id": run_id,
        "provider": "groq",
        "model": service.model_names["groq"],
        "raw_intent": "",
        "raw_sentiment": "",
        "predicted_intent": "error",
        "predicted_sentiment": "error",
        "summary": "",
        "status": "ERROR",
        "error": ""
    })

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
            "summary": query.summary,
            "status": "PASS"
        })

    except Exception as exc:

        record["error"] = type(exc).__name__

    record["latency_seconds"] = round(
        time.perf_counter() - start, 3
    )

    record["intent_correct"] = (
        record["expected_intent"]
        == record["predicted_intent"]
    )

    record["sentiment_correct"] = (
        record["expected_sentiment"]
        == record["predicted_sentiment"]
    )

    results.append(record)

    with output.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                record,
                ensure_ascii=False,
                default=str
            ) + "\n"
        )

    print("\n" + "=" * 60)
    print("Test:", record["test_id"])
    print("Message:", record["customer_message"])

    print("Expected intent:", record["expected_intent"])
    print("Raw intent:", record["raw_intent"])
    print("Predicted intent:", record["predicted_intent"])
    print("Intent correct:", record["intent_correct"])

    print("Expected sentiment:", record["expected_sentiment"])
    print("Raw sentiment:", record["raw_sentiment"])
    print("Predicted sentiment:", record["predicted_sentiment"])
    print("Sentiment correct:", record["sentiment_correct"])

    print("Latency:", record["latency_seconds"])
    print("Status:", record["status"])

    if record["error"]:
        print("Error:", record["error"])

    time.sleep(args.delay)


results_df = pd.DataFrame(results)

successful = results_df[
    results_df["status"] == "PASS"
]

print("\n" + "=" * 60)
print("BENCHMARK SUMMARY")

print("Total attempted:", len(results_df))
print("Successful:", len(successful))
print("Errors:", len(results_df) - len(successful))

print(
    "End-to-end intent accuracy:",
    round(results_df["intent_correct"].mean() * 100, 2),
    "%"
)

print(
    "End-to-end sentiment accuracy:",
    round(results_df["sentiment_correct"].mean() * 100, 2),
    "%"
)

if not successful.empty:

    print(
        "Mean successful inference latency:",
        round(successful["latency_seconds"].mean(), 3)
    )

    print(
        "P95 successful inference latency:",
        round(
            successful["latency_seconds"].quantile(0.95),
            3
        )
    )

print("Results saved to:", output)
