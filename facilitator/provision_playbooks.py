#!/usr/bin/env python3
"""Import the lab's model playbooks into SOAR and create the HTTP asset the Part III-B playbook calls. Standalone:
Python 3 standard library only, SOAR REST API.

  SOAR_PASSWORD=... SOCLAB_API_KEY=... python3 provision_playbooks.py --soar https://<soar> [--user soar_local_admin] \\
      [--variant splunk_app|http] [--api-base-url https://<api-id>.execute-api.<region>.amazonaws.com/lab]

Model playbooks (built by ../soar/build_shadow_ai_playbook.py into ../soar/playbook/<variant>/):
  shadow_ai_policy_analysis_part2   Part II baseline: the agent comments on every finding (4 blocks)
  shadow_ai_policy_analysis_part3b  Part III-B: retrieval from the vector store, the agent decides, close or escalate

--variant splunk_app (default, Splunk Show): the agent search runs through the Splunk app's "run query" on the asset
`splunk`. --variant http: through an HTTP asset `splunk_rest` to the search head's REST API (for a SOAR without the
Splunk app). With --api-base-url (and SOCLAB_API_KEY), the HTTP asset `soclab_api` is created or updated: Base URL, auth
token name x-api-key, auth token = the key. Point it at whichever vector-store option you use."""
import argparse, base64, io, json, os, pathlib, ssl, sys, tarfile, urllib.error, urllib.request

import labenv

labenv.load()   # facilitator/lab.env or $SOCLAB_ENV, if present

HERE = pathlib.Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument("--soar", required=True, help="https://<soar host>")
p.add_argument("--user", default="soar_local_admin")
p.add_argument("--variant", default="splunk_app", choices=["splunk_app", "http"])
p.add_argument("--playbooks", default="shadow_ai_policy_analysis_part2,shadow_ai_policy_analysis_part3b")
p.add_argument("--api-base-url", help="vector-store API base URL for the soclab_api asset")
a = p.parse_args()
PW = os.environ.get("SOAR_PASSWORD") or sys.exit("set SOAR_PASSWORD (in the shell, or in facilitator/lab.env: see lab.env.example)")
CTX = ssl._create_unverified_context()
AUTH = "Basic " + base64.b64encode(("%s:%s" % (a.user, PW)).encode()).decode()
PB_DIR = HERE.parent / "soar" / "playbook" / a.variant


def rest(path, body=None):
    r = urllib.request.Request(a.soar.rstrip("/") + path, data=json.dumps(body).encode() if body is not None else None,
                               headers={"Authorization": AUTH, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, context=CTX, timeout=120) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"HTTP": e.code, "body": e.read().decode()[:400]}


for name in [n.strip() for n in a.playbooks.split(",") if n.strip()]:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for ext in (".py", ".json"):
            tar.add(str(PB_DIR / (name + ext)), arcname=name + ext)
    out = rest("/rest/import_playbook", {"playbook": base64.b64encode(buf.getvalue()).decode(), "scm": "local", "force": True})
    pb = (rest('/rest/playbook?_filter_name="%s"' % name).get("data") or [{}])[0]
    print("%s: %s | id %s, passed validation %s" % (name, out.get("message", out), pb.get("id"), pb.get("passed_validation")))

if a.api_base_url:
    key = os.environ.get("SOCLAB_API_KEY") or sys.exit("set SOCLAB_API_KEY for the soclab_api asset (in the shell, or in facilitator/lab.env)")
    http_app = next(x for x in rest("/rest/app?page_size=0")["data"] if x["name"] == "HTTP")
    cfg = {"base_url": a.api_base_url.rstrip("/"), "auth_token_name": "x-api-key", "auth_token": key,
           "verify_server_cert": a.api_base_url.startswith("https"), "timeout": 60}
    body = {"name": "soclab_api", "description": "Agentic SOC lab: AI governance vector store (POST /search, x-api-key)",
            "app": http_app["id"], "product_vendor": http_app["product_vendor"], "product_name": http_app["product_name"],
            "configuration": cfg, "tags": ["agentic-soc-lab"]}
    existing = rest('/rest/asset?_filter_name="soclab_api"').get("data") or []
    out = rest("/rest/asset/%d" % existing[0]["id"], body) if existing else rest("/rest/asset", body)
    print("asset soclab_api (%s):" % ("updated" if existing else "created"), out)
