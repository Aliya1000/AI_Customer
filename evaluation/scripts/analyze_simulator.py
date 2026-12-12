import argparse
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

parser = argparse.ArgumentParser()
parser.add_argument("input_file")
args = parser.parse_args()

df = pd.read_json(args.input_file, lines=True)

successful = df[df["status"] == "PASS"].copy()

successful["word_count"] = (
    successful["customer_reply"].str.split().str.len()
)

summary = []

for conversation_id, group in df.groupby("conversation_id"):

    valid = group[group["status"] == "PASS"].copy()
    valid = valid.sort_values("customer_turn")

    replies = valid["customer_reply"].tolist()
    latency = valid["latency_seconds"]

    similarities = []

    if len(replies) >= 2:
        vectors = TfidfVectorizer().fit_transform(replies)
        matrix = cosine_similarity(vectors)

        similarities = [
            matrix[i, i - 1]
            for i in range(1, len(replies))
        ]

    words = " ".join(replies).lower().split()

    summary.append({
        "conversation_id": conversation_id,
        "persona": group["persona"].iloc[0],
        "strategy": group["strategy"].iloc[0],
        "attempted_turns": len(group),
        "successful_turns": len(valid),
        "success_rate_percent": round(
            len(valid) / len(group) * 100, 2
        ),
        "mean_latency": latency.mean(),
        "median_latency": latency.median(),
        "p95_latency": latency.quantile(0.95),
        "max_latency": latency.max(),
        "mean_word_count": (
            valid["customer_reply"]
            .str.split().str.len().mean()
        ),
        "lexical_diversity": (
            len(set(words)) / len(words)
            if words else None
        ),
        "mean_consecutive_similarity": (
            sum(similarities) / len(similarities)
            if similarities else None
        )
    })

metrics = pd.DataFrame(summary)

output = Path("evaluation/metrics") / (
    Path(args.input_file).stem + "_metrics.csv"
)

metrics.to_csv(output, index=False)

print("\nCONVERSATION-LEVEL METRICS")
print(metrics.round(3).to_string(index=False))

print("\nOVERALL METRICS")
print("Total attempted turns:", len(df))
print("Successful turns:", len(successful))
print("Mean latency:", successful["latency_seconds"].mean())
print("P95 latency:", successful["latency_seconds"].quantile(0.95))
print("Mean word count:", successful["word_count"].mean())

print("\nMetrics saved to:", output)
