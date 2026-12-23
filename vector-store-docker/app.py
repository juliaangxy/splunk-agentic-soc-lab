"""Agentic SOC lab, Part III-B option 3: an open-source vector store (Chroma) in a container, behind the same
POST /search contract as the shared lab API and the CloudFormation stack (header x-api-key, response from
search_format.py), so the SOAR playbook works unchanged: only the HTTP asset's Base URL and Auth token differ.

At startup it loads the governance documents (each <name>.txt with its <name>.txt.metadata.json) from DOCS_DIR (baked
into the image from kb/docs) or, if DOCS_BASE_URL is set, downloads DOC_FILES from there (e.g. the lab repo's raw GitHub
folder), and indexes them in Chroma with its built-in embedding model (all-MiniLM-L6-v2, runs on CPU).

Env: API_KEY (required), DOCS_DIR (/app/docs), DOCS_BASE_URL, DOC_FILES (comma list), TOP_K (8)."""
import json
import os
import urllib.request

import chromadb
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from search_format import search_response

API_KEY = os.environ.get("API_KEY", "")
DOCS_DIR = os.environ.get("DOCS_DIR", "/app/docs")
DOCS_BASE_URL = os.environ.get("DOCS_BASE_URL", "")
DOC_FILES = [f.strip() for f in os.environ.get(
    "DOC_FILES", "AI-POL-001.txt,AI-REG-002.txt,AI-DATA-003.txt,AI-EXC-004.txt,AI-EXC-005.txt,AI-ESC-006.txt").split(",") if f.strip()]
TOP_K = int(os.environ.get("TOP_K", "8"))
if not API_KEY:
    raise SystemExit("API_KEY must be set")


def read(name):
    if DOCS_BASE_URL:
        base = DOCS_BASE_URL if DOCS_BASE_URL.endswith("/") else DOCS_BASE_URL + "/"
        with urllib.request.urlopen(base + name, timeout=30) as r:
            return r.read().decode()
    with open(os.path.join(DOCS_DIR, name)) as f:
        return f.read()


collection = chromadb.Client().create_collection("governance", metadata={"hnsw:space": "cosine"})
for name in DOC_FILES:
    meta = json.loads(read(name + ".metadata.json"))["metadataAttributes"]
    collection.add(ids=[meta["id"]], documents=[read(name)],
                   metadatas=[{"id": meta["id"], "title": meta.get("title", ""), "subject": meta.get("subject", "all")}])
print("indexed %d governance documents" % collection.count(), flush=True)

app = FastAPI(title="Agentic SOC lab vector store")


@app.get("/health")
def health():
    return {"status": "ok", "documents": collection.count()}


@app.post("/search")
async def search(request: Request, x_api_key: str = Header(default="")):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Forbidden")
    try:
        body = json.loads(await request.body() or b"{}")
    except ValueError:
        return JSONResponse({"error": "body is not JSON"}, status_code=400)
    query, department = body.get("query"), (body.get("department") or "").strip().lower()
    if not query or not department:
        return JSONResponse({"error": "query and department are required"}, status_code=400)
    r = collection.query(query_texts=[query], n_results=min(TOP_K, collection.count()),
                         where={"subject": {"$in": [department, "all"]}})
    docs = [{"id": m["id"], "title": m["title"], "text": d} for m, d in zip(r["metadatas"][0], r["documents"][0])]
    print(json.dumps({"route": "search", "department": department, "documents": [d["id"] for d in docs]}), flush=True)
    return search_response(docs)
