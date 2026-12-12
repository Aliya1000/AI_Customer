"""Prepare compact, exact Pinecone BM25 parameters for the runtime image."""

import json
import sys
import urllib.request
from pathlib import Path

import numpy as np


PARAMS_URL = (
    "https://storage.googleapis.com/pinecone-datasets-dev/bm25_params/"
    "msmarco_bm25_params_v4_0_0.json"
)


def main(destination: str) -> None:
    with urllib.request.urlopen(PARAMS_URL, timeout=60) as response:
        params = json.load(response)

    frequencies = params["doc_freq"]
    order = np.argsort(np.asarray(frequencies["indices"], dtype=np.uint32))
    indices = np.asarray(frequencies["indices"], dtype=np.uint32)[order]
    doc_freq = np.asarray(frequencies["values"], dtype=np.uint32)[order]

    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        output,
        indices=indices,
        doc_freq=doc_freq,
        n_docs=np.asarray([params["n_docs"]], dtype=np.uint32),
        avgdl=np.asarray([params["avgdl"]], dtype=np.float64),
        b=np.asarray([params["b"]], dtype=np.float64),
        k1=np.asarray([params["k1"]], dtype=np.float64),
    )


if __name__ == "__main__":
    main(sys.argv[1])
