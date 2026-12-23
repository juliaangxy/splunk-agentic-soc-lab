"""The lab's /search response, shared by every vector-store option (the shared lab API, the CloudFormation stack and the
Docker container), so the SOAR playbook works unchanged whichever one it calls:

  {"documents": [{"id", "title", "text"}, ...], "document_ids": [...], "prompt_text": "..."}

prompt_text is the documents as one line each ("[ID] title: text"), with characters replaced that would break the
playbook's agent search: double quotes, backslashes and curly braces (the SPL prompt="..." string, which aiagent runs
through str.format) and & + % ; (the form-encoded search request; Splunk's REST form parser also splits on ;)."""
import re

_SUBST = {'"': "'", "\\": "/", "{": "(", "}": ")", "&": "and", "+": " plus ", "%": " percent", ";": ","}


def _clean(s):
    return re.sub(r"\s+", " ", re.sub(r'["\\{}&+%;]', lambda m: _SUBST[m.group(0)], s or "")).strip()


def search_response(docs):
    """docs: [{"id", "title", "text"}] in relevance order."""
    text = (" || ".join("[%s] %s: %s" % (_clean(d["id"]), _clean(d["title"]), _clean(d["text"])) for d in docs)
            or "No governance documents were found for this department.")
    return {"documents": docs, "document_ids": [d["id"] for d in docs], "prompt_text": text}
