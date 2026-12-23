#!/usr/bin/env python3
"""ES-side provisioning for the lab's reference setup, over the Splunk management port. Standalone: Python 3 standard
library only.

  SPLUNK_PASSWORD=... python3 provision_es.py --splunk https://<search head>:8089 rule [--playbooks shadow_ai_policy_analysis_part2]
  SPLUNK_PASSWORD=... python3 provision_es.py --splunk https://<search head>:8089 suppression
  SPLUNK_PASSWORD=... python3 provision_es.py --splunk https://<search head>:8089 status

rule         The Mission Control automation rule "shadow_ai_policy_analysis": finding created by the Shadow AI detection -> the given
             SOAR playbooks (a detection can belong to only one rule, so several playbooks go in one rule). Replaces the
             rule if it exists.
suppression  The Part III-A reference suppression shadow_ai_low_risk_corporate: Public or Internal data through a corporate
             app instance with no DLP match. (Needs the ES capability edit_suppressions, e.g. role ess_admin.)
remove-rule  Delete the automation rule --rule-name (a detection can be in only one rule: remove an old rule before
             creating one under a new name).
status       Show both."""
import argparse, base64, json, os, ssl, sys, urllib.error, urllib.parse, urllib.request

DETECTION = "Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule"
SUPPRESSION = "notable_suppression-shadow_ai_low_risk_corporate"
SUPPRESSION_SEARCH = ('source="%s" (dlp_label="Public" OR dlp_label="Internal") instance_type="corporate" dlp_matches="none"' % DETECTION)
p = argparse.ArgumentParser()
p.add_argument("--splunk", required=True, help="https://<host>:8089")
p.add_argument("--user", default="admin")
p.add_argument("action", choices=["rule", "remove-rule", "suppression", "status"])
p.add_argument("--playbooks", default="shadow_ai_policy_analysis_part2", help="comma list of SOAR playbooks (repo local)")
p.add_argument("--rule-name", default="shadow_ai_policy_analysis")
a = p.parse_args()
PW = os.environ.get("SPLUNK_PASSWORD") or sys.exit("set SPLUNK_PASSWORD")
CTX = ssl._create_unverified_context()
AUTH = "Basic " + base64.b64encode(("%s:%s" % (a.user, PW)).encode()).decode()
BASE = a.splunk.rstrip("/")
RULES = BASE + "/servicesNS/nobody/missioncontrol/v1/automation_rule"


def req(method, url, body=None, form=None):
    data, ctype = None, "application/json"
    if body is not None:
        data = json.dumps(body).encode()
    if form is not None:
        data, ctype = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    r = urllib.request.Request(url, data=data, method=method, headers={"Authorization": AUTH, "Content-Type": ctype})
    try:
        with urllib.request.urlopen(r, context=CTX, timeout=90) as resp:
            raw = resp.read()
            return resp.status, (json.loads(raw) if raw.strip().startswith(b"{") else raw.decode()[:300])
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]


def status():
    code, d = req("GET", RULES + "?output_mode=json")
    r = (d.get("data") or {}).get(a.rule_name) if isinstance(d, dict) else None
    print("rule %s:" % a.rule_name, "absent" if not r else "%s, detections %s, playbooks %s" % (
        r.get("status"), [x.get("detection_name") for x in r.get("detections", [])], [x.get("playbook_name") for x in r.get("playbooks", [])]))
    code, d = req("GET", BASE + "/servicesNS/nobody/SA-ThreatIntelligence/admin/suppressions/%s?output_mode=json" % SUPPRESSION)
    e = (d.get("entry") or [{}])[0] if isinstance(d, dict) else {}
    print("suppression %s:" % SUPPRESSION, "absent" if code != 200 else "disabled=%s, search: %s" % (
        e.get("content", {}).get("disabled"), e.get("content", {}).get("search")))


if a.action == "rule":
    req("DELETE", RULES + "/" + urllib.parse.quote(a.rule_name, safe=""))
    code, out = req("POST", RULES, {
        "automation_rule_name": a.rule_name, "action": "add", "status": "on", "trigger": "finding_created",
        "detections": [{"detection_name": DETECTION, "app_name": "soc_lab_genai"}],
        "playbooks": [{"scm": "local", "playbook": pb.strip()} for pb in a.playbooks.split(",") if pb.strip()],
        "ingestions": {"soar_assets": []}})
    print("rule:", code, str(out)[:200])
elif a.action == "remove-rule":
    code, out = req("DELETE", RULES + "/" + urllib.parse.quote(a.rule_name, safe=""))
    print("remove rule %s:" % a.rule_name, code, str(out)[:200])
elif a.action == "suppression":
    url = BASE + "/servicesNS/nobody/SA-ThreatIntelligence/admin/suppressions"
    code, _ = req("GET", url + "/" + SUPPRESSION + "?output_mode=json")
    form = {"search": SUPPRESSION_SEARCH, "disabled": "0",
            "description": "Shadow AI: Public or Internal data through a corporate app instance with no DLP match. Generic low-risk rule."}
    if code == 200:
        code, out = req("POST", url + "/" + SUPPRESSION + "?output_mode=json", form=form)
    else:
        code, out = req("POST", url + "?output_mode=json", form=dict(form, name=SUPPRESSION))
    print("suppression:", code, str(out)[:200])
status()
