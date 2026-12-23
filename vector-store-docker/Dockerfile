# Agentic SOC lab, Part III-B option 3: open-source vector store (Chroma) behind POST /search.
# Build from the agentic-soc-lab folder (it needs api/search_format.py and kb/docs):
#   docker build -f vector-store-docker/Dockerfile -t soclab-vector-store .
#   docker run -d --name soclab-vector-store -p 5003:8080 -e API_KEY=<choose a key> soclab-vector-store
FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "chromadb>=0.5,<2" "fastapi>=0.110" "uvicorn>=0.29"
# Download Chroma's built-in embedding model at build time, so the container starts without internet access
RUN python -c "from chromadb.utils import embedding_functions as e; e.DefaultEmbeddingFunction()(['warm up'])"
COPY api/search_format.py vector-store-docker/app.py ./
COPY kb/docs/ ./docs/
ENV DOCS_DIR=/app/docs ANONYMIZED_TELEMETRY=False
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
