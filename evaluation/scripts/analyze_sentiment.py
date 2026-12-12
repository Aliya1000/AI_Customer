import argparse
from pathlib import Path

import pandas as pd
import matplotlib.pyplot as plt

from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    classification_report,
    confusion_matrix,
    ConfusionMatrixDisplay
)

parser = argparse.ArgumentParser()
parser.add_argument("input_file")
args = parser.parse_args()

df = pd.read_json(args.input_file, lines=True)

run_name = Path(args.input_file).stem

metrics_dir = Path("evaluation/metrics")
figures_dir = Path("evaluation/figures")

metrics_dir.mkdir(exist_ok=True)
figures_dir.mkdir(exist_ok=True)

summary = []

for task in ["intent", "sentiment"]:

    expected = df[f"expected_{task}"]
    predicted = df[f"predicted_{task}"]

    labels = sorted(expected.unique())

    accuracy = accuracy_score(expected, predicted)

    precision, recall, f1, _ = (
        precision_recall_fscore_support(
            expected,
            predicted,
            labels=labels,
            average="macro",
            zero_division=0
        )
    )

    _, _, weighted_f1, _ = (
        precision_recall_fscore_support(
            expected,
            predicted,
            labels=labels,
            average="weighted",
            zero_division=0
        )
    )

    successful = df["status"] == "PASS"

    covered = (
        successful &
        ~predicted.isin(["unmapped", "ambiguous", "error"])
    )

    coverage = covered.mean()

    summary.append({
        "task": task,
        "samples": len(df),
        "accuracy": accuracy,
        "macro_precision": precision,
        "macro_recall": recall,
        "macro_f1": f1,
        "weighted_f1": weighted_f1,
        "normalization_coverage": coverage
    })

    print("\n" + "=" * 60)
    print(task.upper(), "CLASSIFICATION")

    print("Accuracy:", round(accuracy, 4))
    print("Macro precision:", round(precision, 4))
    print("Macro recall:", round(recall, 4))
    print("Macro F1:", round(f1, 4))
    print("Weighted F1:", round(weighted_f1, 4))
    print("Normalization coverage:", round(coverage, 4))

    print("\nCLASSIFICATION REPORT")

    print(classification_report(
        expected,
        predicted,
        labels=labels,
        zero_division=0
    ))

    matrix_labels = sorted(
        set(expected) | set(predicted)
    )

    cm = confusion_matrix(
        expected,
        predicted,
        labels=matrix_labels
    )

    fig, ax = plt.subplots(figsize=(12, 9))

    display = ConfusionMatrixDisplay(
        confusion_matrix=cm,
        display_labels=matrix_labels
    )

    display.plot(
        ax=ax,
        cmap="Blues",
        xticks_rotation=45,
        colorbar=False
    )

    ax.set_title(f"{task.title()} Confusion Matrix")

    plt.tight_layout()

    plt.savefig(
        figures_dir / f"{run_name}_{task}_confusion.png",
        dpi=300,
        bbox_inches="tight"
    )

    plt.close(fig)

    errors = df[expected != predicted]

    errors.to_csv(
        metrics_dir / f"{run_name}_{task}_errors.csv",
        index=False
    )

    print("\nINCORRECT PREDICTIONS")

    print(errors[[
        "test_id",
        "customer_message",
        f"expected_{task}",
        f"raw_{task}",
        f"predicted_{task}"
    ]].to_string(index=False))


summary_df = pd.DataFrame(summary)

summary_df.to_csv(
    metrics_dir / f"{run_name}_classification_metrics.csv",
    index=False
)

print("\n" + "=" * 60)
print("FINAL CLASSIFICATION METRICS")
print(summary_df.round(4).to_string(index=False))

valid = df[df["status"] == "PASS"]

print("\nOPERATIONAL METRICS")
print("Attempted samples:", len(df))
print("Successful samples:", len(valid))
print("Execution success rate:", len(valid) / len(df))

if not valid.empty:
    print("Mean latency:", valid["latency_seconds"].mean())
    print("Median latency:", valid["latency_seconds"].median())
    print("P95 latency:", valid["latency_seconds"].quantile(0.95))
    print("Maximum latency:", valid["latency_seconds"].max())

print("\nMetrics and figures saved successfully")
