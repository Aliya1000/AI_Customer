"""
Pinecone Hybrid Search Retriever.

Combines Dense (OpenAI) and Sparse (BM25) vector retrieval with alpha blending.
Implements LangChain's BaseRetriever interface for seamless LCEL integration.
"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from langchain_core.retrievers import BaseRetriever
from langchain_core.documents import Document
from langchain_core.callbacks import CallbackManagerForRetrieverRun
from pydantic import Field, ConfigDict

from ..config import settings
from .bm25_sparse import BM25SparseEncoder
from .embeddings import get_dense_embedder


@dataclass
class HybridSearchResult:
    """Represents a single retrieved document chunk from hybrid search."""
    id: str
    score: float
    content: str
    metadata: Dict[str, Any]

    def to_document(self) -> Document:
        meta = dict(self.metadata)
        meta["id"] = self.id
        meta["hybrid_score"] = self.score
        return Document(page_content=self.content, metadata=meta)


def scale_hybrid_vectors(
    dense_vector: List[float],
    sparse_vector: Dict[str, Any],
    alpha: float,
) -> tuple[List[float], Dict[str, Any]]:
    """Applies convex combination scaling (alpha) to dense and sparse vectors:

    scaled_dense = alpha * dense
    scaled_sparse = (1 - alpha) * sparse

    - alpha = 1.0 -> Pure dense (semantic search)
    - alpha = 0.0 -> Pure sparse (BM25 keyword search)
    - alpha = 0.5 -> Equal weighting
    """
    if not (0.0 <= alpha <= 1.0):
        raise ValueError(f"Alpha must be between 0.0 and 1.0, got {alpha}")

    scaled_dense = [v * alpha for v in dense_vector]
    scaled_sparse = {
        "indices": list(sparse_vector.get("indices", [])),
        "values": [v * (1.0 - alpha) for v in sparse_vector.get("values", [])],
    }
    return scaled_dense, scaled_sparse


class PineconeHybridRetriever(BaseRetriever):
    """LangChain retriever backed by the configured live Pinecone index."""

    index_name: str = Field(default_factory=lambda: settings.pinecone_index_name)
    alpha: float = Field(default_factory=lambda: settings.hybrid_alpha)
    top_k: int = Field(default_factory=lambda: settings.top_k)

    # Internal components
    _pinecone_index: Any = None
    _bm25_encoder: Optional[BM25SparseEncoder] = None
    _dense_embedder: Any = None

    model_config = ConfigDict(arbitrary_types_allowed=True)

    def __init__(
        self,
        pinecone_index: Any = None,
        bm25_encoder: Optional[BM25SparseEncoder] = None,
        dense_embedder: Any = None,
        alpha: Optional[float] = None,
        top_k: Optional[int] = None,
        **kwargs,
    ):
        super().__init__(
            alpha=alpha if alpha is not None else settings.hybrid_alpha,
            top_k=top_k if top_k is not None else settings.top_k,
            **kwargs,
        )
        self._bm25_encoder = bm25_encoder or BM25SparseEncoder()

        # Initialize the configured live dense embedding model.
        if dense_embedder is not None:
            self._dense_embedder = dense_embedder
        else:
            self._dense_embedder = get_dense_embedder()
        if pinecone_index is None:
            raise RuntimeError("A live Pinecone index is required for retrieval")
        self._pinecone_index = pinecone_index

    def _get_dense_embedding(self, text: str) -> List[float]:
        return self._dense_embedder.embed_query(text)

    def hybrid_search(
        self,
        query: str,
        alpha: Optional[float] = None,
        top_k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
    ) -> List[HybridSearchResult]:
        """Executes Pinecone hybrid query with alpha scaling."""
        chosen_alpha = self.alpha if alpha is None else alpha
        chosen_top_k = self.top_k if top_k is None else top_k

        # 1. Encode dense and sparse query representations
        dense_vec = self._get_dense_embedding(query)
        sparse_vec = self._bm25_encoder.encode_queries(query)

        # 2. Scale vectors based on hybrid alpha parameter
        scaled_dense, scaled_sparse = scale_hybrid_vectors(dense_vec, sparse_vec, chosen_alpha)

        query_kwargs: Dict[str, Any] = {
            "vector": scaled_dense,
            "sparse_vector": scaled_sparse,
            "top_k": chosen_top_k,
            "include_metadata": True,
        }
        if filter_dict:
            query_kwargs["filter"] = filter_dict
        raw_response = self._pinecone_index.query(**query_kwargs)

        # 4. Format results
        results = []
        for match in raw_response.get("matches", []):
            meta = match.get("metadata", {})
            content = meta.get("text") or meta.get("content") or ""
            results.append(
                HybridSearchResult(
                    id=match["id"],
                    score=float(match.get("score", 0.0)),
                    content=content,
                    metadata=meta,
                )
            )
        return results

    def _get_relevant_documents(
        self,
        query: str,
        *,
        run_manager: Optional[CallbackManagerForRetrieverRun] = None,
    ) -> List[Document]:
        """LangChain BaseRetriever interface implementation."""
        results = self.hybrid_search(query)
        return [r.to_document() for r in results]
