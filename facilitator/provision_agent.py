#!/usr/bin/env python3
"""Create (or update) the lab's model agent `shadowaipolicyanalyst` in the AI Toolkit (6.3+) from its definition file,
over Splunk's REST API. Standalone: Python 3 standard library only.

  SPLUNK_PASSWORD=... python3 provision_agent.py --splunk https://<search head>[:8089] [--user admin] \\
      [--agent-file ../agents/shadow-ai-policy-analyst.md] [--llm-connection gptoss120b] [--read-roles admin] [--update]

The definition file holds the system prompt (the ```text block after "## System prompt") and the settings in its
<!--agent ... --> block, including the structured output fields. The LLM connection must already exist in the AI Toolkit
(the lab uses Splunk Hosted Models, OpenAI GPT-OSS 120B). The agent provisions in Agent Launchpad in a few minutes; this
script waits until it is Available. --update replaces an existing agent's definition.
--splunk is the search head's management port (https://<host>:8089) where it is reachable, or its Splunk Web address
(https://<host>, e.g. a Splunk Show stack, where only 443 is open): the script then signs in to Splunk Web and sends the
same calls through it (facilitator/splunk_rest.py)."""
import argparse, json, os, pathlib, re, sys, time, urllib.parse

from splunk_rest import Splunk
import labenv

labenv.load()   # facilitator/lab.env or $SOCLAB_ENV, if present

HERE = pathlib.Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument("--splunk", required=True, help="https://<host>:8089, or the Splunk Web address https://<host>")
p.add_argument("--user", default="admin")
p.add_argument("--agent-file", default=str(HERE.parent / "agents" / "shadow-ai-policy-analyst.md"))
p.add_argument("--llm-connection", help="override the definition's llm_connection")
p.add_argument("--read-roles", help="comma-separated roles given Read on the agent, overriding the definition's read_roles "
               "(Splunk Show: admin, the role of the SOAR asset's account soar_admin)")
p.add_argument("--update", action="store_true")
p.add_argument("--wait", type=int, default=900, help="seconds to wait for Available")
a = p.parse_args()
PW = os.environ.get("SPLUNK_PASSWORD") or sys.exit("set SPLUNK_PASSWORD (in the shell, or in facilitator/lab.env: see lab.env.example)")
SP = Splunk(a.splunk, a.user, PW)
print("connected through the", SP.via)
req = SP.req
NS = "/servicesNS/%s/Splunk_ML_Toolkit/mltk/agents" % urllib.parse.quote(a.user)


KV = "/servicesNS/nobody/Splunk_ML_Toolkit/storage/collections/data/"
text = pathlib.Path(a.agent_file).read_text()
cfg = dict(re.findall(r"^(\w+):[ \t]*(.*)$", re.search(r"<!--agent\n(.*?)\n-->", text, re.S).group(1), re.M))
prompt = re.search(r"## System prompt\s+```text\n(.*?)\n```", text, re.S).group(1)
csv = lambda v: [x.strip() for x in (v or "").split(",") if x.strip()]
roles = csv(a.read_roles if a.read_roles is not None else cfg.get("read_roles"))
# The agent's llm block needs the connection's provider and model (the AI Toolkit keeps connections in its KV store)
conn_name = a.llm_connection or cfg["llm_connection"]
code, conns = req("GET", KV + "aitk_llm_connection?output_mode=json&query=" + urllib.parse.quote(json.dumps({"name": conn_name})))
conn = conns[0] if isinstance(conns, list) and conns else None
if not conn:
    code, allc = req("GET", KV + "aitk_llm_connection?output_mode=json")
    names = ", ".join("%s (%s %s)" % (c.get("name"), c.get("provider"), c.get("model")) for c in allc) if isinstance(allc, list) else "?"
    sys.exit("LLM connection %r not found in the AI Toolkit (create it first under Connections, or pass "
             "--llm-connection). Connections on this stack: %s" % (conn_name, names or "none"))
body = {
    "name": cfg["name"], "description": cfg.get("description", ""), "system_prompt": prompt,
    "llm": {"provider": conn.get("provider"), "model": conn.get("model"), "connection_name": conn_name,
            "response_variability": float(cfg.get("response_variability", 0)), "max_tokens": int(cfg.get("max_tokens", 2000)),
            "maximum_result_rows": int(cfg.get("maximum_result_rows", 10)), "reasoning_effort": cfg.get("reasoning_effort", "NONE")},
    "mcps": [], "knowledge_bases": [], "skills": csv(cfg.get("skills")),
    "agent_timeout": int(cfg.get("agent_timeout", 180)),
    "acl": {"sharing": "app" if roles else "owner", "perms": {"read": roles, "write": []}},
}
if cfg.get("structured_output"):
    body["structured_output"] = json.loads(cfg["structured_output"])

code, existing = req("GET", NS + "/" + urllib.parse.quote(body["name"]) + "?output_mode=json")
if code == 200 and not a.update:
    print("agent %s already exists (use --update to replace its definition)" % body["name"])
elif code == 200:
    code, out = req("PUT", NS + "/" + urllib.parse.quote(body["name"]) + "?output_mode=json", body)
    print("update:", code, str(out)[:200])
else:
    code, out = req("POST", NS + "?output_mode=json", body)
    print("create:", code, str(out)[:200])
if code not in (200, 201):
    sys.exit(1)
# The provisioning state is in the AI Toolkit's KV store: the agent record's latest version, field "state"
t0 = time.time()
while time.time() - t0 < a.wait:
    time.sleep(15)
    code, recs = req("GET", KV + "aitk_agent_collection?output_mode=json&query=" + urllib.parse.quote(json.dumps({"name": body["name"]})))
    rec = recs[0] if isinstance(recs, list) and recs else {}
    state = ((rec.get("details") or {}).get("versions") or [{}])[-1].get("state") if rec else "missing"
    print("  %3ds %s" % (time.time() - t0, state), flush=True)
    if state not in ("Creating", "Updating", None):
        sys.exit(0 if state == "Available" else 1)
sys.exit("agent not Available after %ds" % a.wait)
