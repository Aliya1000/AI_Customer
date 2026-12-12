"""
BM25 Sparse Encoder module for Pinecone Hybrid Search.

Wraps pinecone_text.sparse.BM25Encoder for document/query sparse vector generation.
"""

from typing import Dict, List, Any

from pinecone_text.sparse import BM25Encoder

class BM25SparseEncoder:
    """Uses Pinecone Text's fixed BM25 parameters for consistent live sparse vectors."""

    def __init__(self):
        self.encoder: BM25Encoder = BM25Encoder.default()

    def encode_documents(self, text: str) -> Dict[str, Any]:
        """Encodes document text into Pinecone sparse vector format:

        {'indices': [int, ...], 'values': [float, ...]}
        """
        sparse_dict = self.encoder.encode_documents(text)
        return {
            "indices": [int(idx) for idx in sparse_dict["indices"]],
            "values": [float(val) for val in sparse_dict["values"]],
        }

    def encode_queries(self, query: str) -> Dict[str, Any]:
        """Encodes query string into Pinecone sparse vector format:

        {'indices': [int, ...], 'values': [float, ...]}
        """
        sparse_dict = self.encoder.encode_queries(query)
        return {
            "indices": [int(idx) for idx in sparse_dict["indices"]],
            "values": [float(val) for val in sparse_dict["values"]],
        }
