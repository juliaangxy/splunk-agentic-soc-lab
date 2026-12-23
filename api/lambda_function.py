"""POST /search {"query", "department"}: AI governance documents for that department from a Bedrock knowledge base.
Only documents whose metadata subject is the department or "all" can come back. Response: search_format.py."""
import base64
import json
import os

import boto3

from search_format import search_response

KB_ID = os.environ["BEDROCK_KB_ID"]
_rt = boto3.client("bedrock-agent-runtime", region_name=os.environ.get("KB_REGION") or os.environ.get("AWS_REGION"))


def lookup(query, department, top_k=8):
    values = [v for v in ((department or "").strip().lower(), "all") if v]
    r = _rt.retrieve(knowledgeBaseId=KB_ID, retrievalQuery={"text": query}, retrievalConfiguration={"vectorSearchConfiguration": {
        "numberOfResults": max(1, min(int(top_k or 8), 10)), "filter": {"in": {"key": "subject", "value": values}}}})
    docs = {}
    for h in r.get("retrievalResults", []):
        md = h.get("metadata") or {}
        d = docs.setdefault(md.get("id") or "doc", {"title": md.get("title", ""), "parts": []})
        d["parts"].append((h.get("content") or {}).get("text", "").strip())
    return [{"id": k, "title": v["title"], "text": "\n".join(v["parts"])} for k, v in docs.items()]


def respond(code, body):
    return {"statusCode": code, "headers": {"Content-Type": "application/json"}, "body": json.dumps(body)}


def lambda_handler(event, context):
    if not (event.get("resource") or event.get("path") or "").rstrip("/").endswith("/search"):
        return respond(404, {"error": "unknown route"})
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        return respond(400, {"error": "body is not JSON"})
    if not body.get("query") or not body.get("department"):
        return respond(400, {"error": "query and department are required"})
    docs = lookup(body["query"], body["department"], body.get("top_k") or 8)
    print(json.dumps({"route": "search", "department": body["department"], "documents": [d["id"] for d in docs]}))
    return respond(200, search_response(docs))
