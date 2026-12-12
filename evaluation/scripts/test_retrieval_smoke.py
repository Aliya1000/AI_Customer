import time
from pinecone import Pinecone

from rag_service.config import settings
from rag_service.retrieval.bm25_sparse import BM25SparseEncoder
from rag_service.retrieval.hybrid_retriever import PineconeHybridRetriever
from rag_service.retrieval.embeddings import get_dense_embedder

# 1. Verify evaluation index
assert settings.pinecone_index_name == "rag-hybrid-evaluation"

# 2. Initialize live Pinecone connection
pc = Pinecone(api_key=settings.pinecone_api_key)
index = pc.Index(settings.pinecone_index_name)

# 3. Load evaluation BM25 parameters
encoder = BM25SparseEncoder(
    params_path="evaluation/results/bm25_evaluation_params.json"
)

assert encoder.is_fitted, "BM25 parameters not loaded"

# 4. Initialize dense embedder
embedder = get_dense_embedder(mock_mode=False)

assert type(embedder).__name__ == "NVIDIAInferenceEmbeddings"

# 5. Initialize hybrid retriever
retriever = PineconeHybridRetriever(
    pinecone_index=index,
    bm25_encoder=encoder,
    dense_embedder=embedder,
    alpha=0.5,
    top_k=5,
    mock_mode=False
)

# 6. Validate configuration
assert retriever._pinecone_index is not None
assert retriever._mock_store is None

print("--- Retriever Configuration ---")
print("Index:", settings.pinecone_index_name)
print("Live Pinecone:", retriever._pinecone_index is not None)
print("Mock store active:", retriever._mock_store is not None)
print("BM25 fitted:", encoder.is_fitted)
print("Dense embedder:", type(embedder).__name__)

# 7. Execute retrieval
query = "How long does it take to receive my refund?"

start = time.perf_counter()

results = retriever.hybrid_search(
    query=query,
    alpha=0.5,
    top_k=5
)

elapsed = time.perf_counter() - start

# 8. Display results
print("\n--- Retrieval Results ---")
print("Query:", query)
print("Alpha:", 0.5)
print("Top K:", 5)
print("Retrieved chunks:", len(results))
print("Retrieval latency:", round(elapsed, 3), "seconds")

for rank, result in enumerate(results, start=1):
    print("\n" + "=" * 60)
    print("Rank:", rank)
    print("Chunk ID:", result.id)
    print("Similarity score:", round(result.score, 4))
    print("Content:")
    print(result.content)

print("\nRetrieval execution:",
      "PASS" if results else "FAIL")
