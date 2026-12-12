import json
import re
from collections import defaultdict
from pathlib import Path

import pandas as pd

with open("evaluation/results/knowledge_base_chunks.json") as f:
    chunks = json.load(f)

reference_map = defaultdict(list)
records = []

pattern = r"\[([A-Z]{3})-(\d{2})\]"

for chunk in chunks:

    matches = re.findall(pattern, chunk["content"])

    reference_ids = sorted({
        prefix + number
        for prefix, number in matches
    })

    for reference_id in reference_ids:

        reference_map[reference_id].append(
            chunk["chunk_id"]
        )

        records.append({
            "reference_id": reference_id,
            "chunk_id": chunk["chunk_id"],
            "page": chunk["metadata"].get("page"),
            "chunk_length": len(chunk["content"])
        })

output_dir = Path("evaluation/datasets")
output_dir.mkdir(parents=True, exist_ok=True)

mapping_file = output_dir / "reference_chunk_mapping.json"

mapping_file.write_text(
    json.dumps(dict(sorted(reference_map.items())), indent=2)
)

df = pd.DataFrame(records)

df.to_csv(
    output_dir / "reference_chunk_mapping.csv",
    index=False
)

print("--- Mapping Results ---")
print("Total chunks:", len(chunks))
print("Unique references:", len(reference_map))
print("Reference-chunk associations:", len(records))

print("\n--- Example Mappings ---")

for reference_id in ["ACC02", "PAY03", "RET03", "TEC02", "SUP03"]:
    print(reference_id, ":", reference_map.get(reference_id, []))

print("\nReference coverage:",
      "PASS" if len(reference_map) == 50 else "REVIEW")

print("\nMapping saved:", mapping_file)
