# ==============================================================================
# Standalone RAG Microservice Dockerfile (Port 8001)
# ==============================================================================
FROM python:3.12-slim AS builder

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY rag_service/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --user -r requirements.txt

# Prepare runtime data at build time. BM25Encoder.default() expands millions of
# MS MARCO term statistics into a high-overhead Python dict, which exceeds the
# small Render runtime memory limit. Store the exact same stats as compact NumPy
# arrays and ship NLTK corpora so startup does not download or unpack them.
COPY rag_service/scripts/prepare_bm25_assets.py ./prepare_bm25_assets.py
RUN python -m nltk.downloader -d /root/nltk_data punkt_tab stopwords && \
    python prepare_bm25_assets.py /tmp/bm25_params.npz

# Final runtime image
FROM python:3.12-slim AS runner

WORKDIR /app

RUN useradd -m -u 1000 appuser && \
    mkdir -p /app/rag_service/data && \
    chown -R appuser:appuser /app

COPY --from=builder /root/.local /home/appuser/.local
COPY --from=builder --chown=appuser:appuser /root/nltk_data /home/appuser/nltk_data

ENV PATH=/home/appuser/.local/bin:$PATH
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV PORT=8001
ENV HOST=0.0.0.0
ENV NLTK_DATA=/home/appuser/nltk_data

COPY --chown=appuser:appuser rag_service /app/rag_service
COPY --from=builder --chown=appuser:appuser /tmp/bm25_params.npz /app/rag_service/assets/bm25_params.npz
ENV RAG_BM25_PARAMS=/app/rag_service/assets/bm25_params.npz

USER appuser

EXPOSE 8001

CMD ["python", "-m", "uvicorn", "rag_service.api.app:app", "--host", "0.0.0.0", "--port", "8001"]
