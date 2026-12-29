#!/usr/bin/env python3
"""Generating search command `| soclabcheck`: check that this stack is ready for the Agentic SOC lab, one row per
prerequisite, with what to do when one isn't. Read-only: it changes nothing (the certificate has its own button,
`| soclabtokencert`). The "Check your stack" panel on the lab app's page runs it.

status: OK, FIX (do the fix before you go on), NEXT (you create it later in the lab; fine for now), CHECK (can't be
read from ES; your facilitator checks it)."""
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import splunk.Intersplunk as si  # noqa: E402
from ensure_token_cert import Splunkd  # noqa: E402

DETECTION = "Shadow AI - Generative AI Use With Sensitive Data, Unsanctioned App or Personal Account - Rule"
LLM_CONNECTION = "gptoss120b"
AGENT = "shadowaipolicyanalyst"
KV = "/servicesNS/nobody/Splunk_ML_Toolkit/storage/collections/data/"
CC = "/servicesNS/nobody/splunk_cloud_connect/"


def version_at_least(v, want):
    def parts(x):
        out = []
        for p in str(x or "0").split("."):
            digits = "".join(ch for ch in p if ch.isdigit())
            out.append(int(digits or 0))
        return out
    return parts(v)[:len(want)] >= list(want)


class Checks:
    def __init__(self, splunkd):
        self.s = splunkd
        self.rows = []

    def add(self, check, status, detail, fix=""):
        self.rows.append({"step": len(self.rows) + 1, "check": check, "status": status, "detail": detail, "fix": fix})

    def get(self, path, getargs=None):
        status, content = self.s.call(path, getargs=getargs)
        try:
            return status, (json.loads(content) if content else None)
        except ValueError:
            return status, None

    def entry(self, path):
        status, d = self.get(path)
        if status != 200 or not isinstance(d, dict) or not d.get("entry"):
            return None
        return d["entry"][0].get("content", {})

    def app_version(self, app):
        c = self.entry("/services/apps/local/" + urllib.parse.quote(app, safe=""))
        return None if c is None else c.get("version") or "?"

    # --- the checks, in the order a participant meets them -------------------------------------------------------
    def data_app(self):
        v = self.app_version("soc_lab_genai")
        self.add("Lab data app", "OK", "soc_lab_genai %s installed" % v)

    def events(self):
        st, content = self.s.call("/services/search/jobs", method="POST", postargs={
            "search": "| tstats count where index=soc_lab sourcetype=soclab:sse:genai earliest=-10m",
            "exec_mode": "oneshot", "output_mode": "json"})
        count = 0
        try:
            count = int((json.loads(content).get("results") or [{}])[0].get("count", 0))
        except (ValueError, TypeError, AttributeError):
            pass
        if count:
            self.add("Lab events arriving", "OK", "%d events in index soc_lab in the last 10 minutes" % count)
        else:
            self.add("Lab events arriving", "FIX", "no events in index soc_lab in the last 10 minutes",
                     "Restart Splunk if it asked you to after installing the app, or check Settings > Data inputs > "
                     "Scripts for genai_sse_gen.py")

    def detection(self):
        c = self.entry("/servicesNS/nobody/soc_lab_genai/saved/searches/" + urllib.parse.quote(DETECTION, safe=""))
        if c is None:
            self.add("Shadow AI detection", "FIX", "the detection was not found",
                     "Reinstall the lab data app")
        elif str(c.get("disabled")) in ("1", "true", "True"):
            self.add("Shadow AI detection", "FIX", "the detection is disabled",
                     "Security content > Content management: search for Shadow AI and enable it")
        else:
            self.add("Shadow AI detection", "OK", "enabled, runs every 2 minutes")

    def roles(self):
        c = self.entry("/services/authorization/roles/admin")
        have = set((c or {}).get("imported_roles") or [])
        missing = [r for r in ("ess_admin", "mc_admin") if r not in have]
        if not missing:
            self.add("admin role inherits ess_admin and mc_admin", "OK", "both inherited")
        else:
            self.add("admin role inherits ess_admin and mc_admin", "FIX", "missing: %s" % ", ".join(missing),
                     "Settings > Roles > admin > Inheritance: add %s, then Save. Without mc_admin, opening a finding "
                     "shows 'Failed to fetch threat intelligence summary'" % " and ".join(missing))

    def aitk(self):
        v = self.app_version("Splunk_ML_Toolkit")
        if v is None:
            self.add("AI Toolkit 6.3+", "FIX", "not installed",
                     "Apps > Find more apps: install Python for Scientific Computing first, then AI Toolkit")
        elif not version_at_least(v, (6, 3)):
            self.add("AI Toolkit 6.3+", "FIX", "version %s; agents need 6.3" % v,
                     "Update PSC to 4.3+, then AI Toolkit to 6.3+")
        else:
            self.add("AI Toolkit 6.3+", "OK", "version %s" % v)

    def psc(self):
        status, d = self.get("/services/apps/local", {"search": "Splunk_SA_Scientific_Python", "count": "0"})
        entries = (d or {}).get("entry") or [] if status == 200 else []
        if not entries:
            self.add("Python for Scientific Computing 4.3+", "FIX", "not installed",
                     "Apps > Find more apps: install Python for Scientific Computing for your platform")
            return
        v = entries[0].get("content", {}).get("version") or "?"
        if version_at_least(v, (4, 3)):
            self.add("Python for Scientific Computing 4.3+", "OK", "%s %s" % (entries[0].get("name"), v))
        else:
            self.add("Python for Scientific Computing 4.3+", "FIX", "version %s" % v, "Update it to 4.3 or later")

    def cloud_connect(self):
        c = self.entry(CC + "configs/conf-cloud-connection/general")
        if c is None:
            self.add("Cloud Connect paired", "FIX", "the Splunk Cloud Connect app is not installed",
                     "Apps > Find more apps: install Splunk Cloud Connect")
            self.add("Cloud Connect token-signing certificate", "FIX", "Cloud Connect is not installed", "")
            return False
        paired = c.get("connectionState") == "enabled"
        if paired:
            self.add("Cloud Connect paired", "OK", "tenant %s" % (c.get("tenantName") or "?"))
        else:
            self.add("Cloud Connect paired", "FIX", "state: %s" % (c.get("connectionState") or "not paired"),
                     "Open the Splunk Cloud Connect app and pair it: a tenant name and your splunk.com email, then "
                     "the one-time code Splunk emails you")
        st, keys = self.get("/services/authorization/tokens-keys")
        n = len((keys or {}).get("entry") or []) if st == 200 else 0
        if n:
            stc = c.get("stcState") or ""
            self.add("Cloud Connect token-signing certificate", "OK",
                     "splunkd has %d active token key(s)%s" % (n, "; Cloud Connect token setup: %s" % stc if stc else ""))
        else:
            self.add("Cloud Connect token-signing certificate", "FIX", "no active token-signing key",
                     "Select 'Set up the certificate now' above (this app also does it by itself within a minute)")
        return paired

    def aitk_activated(self, paired):
        if not paired:
            self.add("AI Toolkit activated in Cloud Connect", "FIX", "Cloud Connect is not paired yet",
                     "Pair Cloud Connect first (the row above)")
            return
        st, d = self.get(CC + "v1alpha1/cloud-connection/splunk_ml_toolkit/status")
        state = (d or {}).get("status") if st == 200 and isinstance(d, dict) else None
        if state == "activated":
            self.add("AI Toolkit activated in Cloud Connect", "OK", "activated")
        else:
            self.add("AI Toolkit activated in Cloud Connect", "FIX", "status: %s" % (state or "not activated"),
                     "In the Splunk Cloud Connect app, find AI Toolkit in the list of products and select Activate")

    def soar_pairing(self):
        c = self.entry("/servicesNS/nobody/missioncontrol/configs/conf-essoar/pairing_state")
        if c is None:
            self.add("ES paired with SOAR", "FIX", "Mission Control (ES 8.x) was not found on this search head",
                     "The lab runs on Enterprise Security 8.x: use your lab stack's ES")
            return
        state = c.get("pairing_status") or ""
        if state == "Pairing Success":
            soar = (self.entry("/servicesNS/nobody/missioncontrol/configs/conf-essoar/pairing") or {}).get("soar_url")
            self.add("ES paired with SOAR", "OK", "paired%s" % (" with %s" % soar if soar else ""))
        else:
            self.add("ES paired with SOAR", "FIX", "pairing status: %s" % (state or "not paired"),
                     "Ask your facilitator: the stack's ES and SOAR must be paired (Configure > All configurations > "
                     "Splunk SOAR > Pairing)")

    def kv_names(self, collection):
        st, rows = self.get(KV + collection, {"count": "0"})
        return rows if st == 200 and isinstance(rows, list) else None

    def llm_connection(self):
        rows = self.kv_names("aitk_llm_connection")
        names = [r.get("name") for r in rows or []]
        if LLM_CONNECTION in names:
            row = next(r for r in rows if r.get("name") == LLM_CONNECTION)
            self.add("LLM connection %s" % LLM_CONNECTION, "OK", "%s / %s" % (row.get("provider"), row.get("model")))
        elif rows is None:
            self.add("LLM connection %s" % LLM_CONNECTION, "NEXT", "the AI Toolkit's connections can't be read yet",
                     "Part I step 2: in AI Toolkit > Connections, add a connection named gptoss120b (exactly, lower case)")
        else:
            near = [n for n in names if n and n.lower() == LLM_CONNECTION]
            self.add("LLM connection %s" % LLM_CONNECTION, "NEXT",
                     "not created yet" + (" (there is %s: names are case-sensitive)" % near[0] if near else ""),
                     "Part I step 2: in AI Toolkit > Connections, add a connection named gptoss120b (exactly, lower case): "
                     "provider Splunk Hosted Models, model OpenAI GPT-OSS 120B")

    def agent(self):
        rows = self.kv_names("aitk_agent_collection")
        row = next((r for r in rows or [] if r.get("name") == AGENT), None)
        if row is None:
            self.add("Agent %s" % AGENT, "NEXT", "not created yet", "Part I step 3: in AI Toolkit > Agents, create an agent named shadowaipolicyanalyst (exactly, lower case)")
            return
        state = (((row.get("details") or {}).get("versions") or [{}])[-1]).get("state") or "?"
        if state == "Available":
            self.add("Agent %s" % AGENT, "OK", "Available")
        elif state in ("Creating", "Updating"):
            self.add("Agent %s" % AGENT, "NEXT", state + ": wait a few minutes",
                     "Still Creating after 10 minutes: delete the agent and create it again")
        else:
            self.add("Agent %s" % AGENT, "FIX", "state: %s" % state, "Delete the agent and create it again")

    def soar_side(self):
        self.add("SOAR asset 'splunk' and its account", "CHECK", "can't be read from ES",
                 "Your facilitator checks it: Test Connectivity passes, its account can run the agent, and its role "
                 "allows 10+ concurrent searches (each finding's playbook runs one agent search)")


def main():
    _, _, settings = si.getOrganizedResults()
    session_key = settings.get("sessionKey")
    if not session_key:
        si.generateErrorResults("soclabcheck: no session key (passauth missing from commands.conf?)")
        return
    c = Checks(Splunkd(session_key))
    for check in (c.data_app, c.events, c.detection, c.roles, c.aitk, c.psc):
        try:
            check()
        except Exception as e:  # one broken check must not hide the others
            c.add(check.__name__, "CHECK", "could not check: %s" % e)
    try:
        paired = c.cloud_connect()
    except Exception as e:
        c.add("Cloud Connect", "CHECK", "could not check: %s" % e)
        paired = False
    for check in (lambda: c.aitk_activated(paired), c.soar_pairing, c.llm_connection, c.agent, c.soar_side):
        try:
            check()
        except Exception as e:
            c.add("check", "CHECK", "could not check: %s" % e)
    si.outputResults(c.rows)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        si.generateErrorResults("soclabcheck: %s" % e)
