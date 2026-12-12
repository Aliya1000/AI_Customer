"""
Tests for BM25 Sparse Encoder, Hybrid Vector Scaling, and Retrieval.
"""

import pytest
from rag_service.retrieval.hybrid_retriever import (
    scale_hybrid_vectors,
)


def test_scale_hybrid_vectors():
    dense = [1.0, 2.0, 3.0]
    sparse = {"indices": [10, 20], "values": [0.5, 0.8]}

    # Pure dense: alpha = 1.0
    s_dense, s_sparse = scale_hybrid_vectors(dense, sparse, alpha=1.0)
    assert s_dense == [1.0, 2.0, 3.0]
    assert s_sparse["values"] == [0.0, 0.0]

    # Pure sparse: alpha = 0.0
    s_dense, s_sparse = scale_hybrid_vectors(dense, sparse, alpha=0.0)
    assert s_dense == [0.0, 0.0, 0.0]
    assert s_sparse["values"] == [0.5, 0.8]

    # Balanced hybrid: alpha = 0.5
    s_dense, s_sparse = scale_hybrid_vectors(dense, sparse, alpha=0.5)
    assert s_dense == [0.5, 1.0, 1.5]
    assert s_sparse["values"] == [0.25, 0.4]

    # Invalid alpha raises ValueError
    with pytest.raises(ValueError):
        scale_hybrid_vectors(dense, sparse, alpha=1.5)


