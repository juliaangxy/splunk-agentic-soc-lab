#!/usr/bin/env python3
"""Join what the real playbook runs did (SOAR) with the findings' final state (ES), score both against the answer key,
and write <out>.json and <out>.md. Called by measure.sh.
  python3 score.py soar.json es.json scenarios.json out.json SINCE"""
import collections, hashlib, json, sys

soar, es, scen_file, out, since = sys.argv[1:6]
SOAR = json.load(open(soar))
ES = json.load(open(es))
SCEN = {hashlib.sha1(s["id"].encode()).hexdigest()[:6]: s for s in json.load(open(scen_file))["scenarios"]}
key = lambda fid: (fid or "").split("@@")[0]
es_by_id = {key(r.get("event_id")): r for r in ES}
rows = []
for c in SOAR:
    f = es_by_id.get(key(c.get("external_id")))
    if not f:
        continue
    parts = (f.get("sse_event_id") or "").split("-")
    s = SCEN.get(parts[1]) if len(parts) >= 3 else None
    if not s:
        continue
    v = {"CLOSE_FALSE_POSITIVE": "close", "ESCALATE": "escalate"}
    rows.append({"scenario": s["id"], "expected": s["expected"], "container": c["container"], "finding": key(c.get("external_id")),
                 "verdict": v.get(c.get("verdict"), c.get("verdict") or "none"), "reason": c.get("reason"), "documents": c.get("documents"),
                 "cited": c.get("cited"), "baseline": v.get(c.get("baseline_verdict"), c.get("baseline_verdict") or "none"),
                 "baseline_reason": c.get("baseline_reason"), "actions": c.get("actions"), "triage_run": c.get("triage_run"),
                 "baseline_run": c.get("baseline_run"), "status": f.get("status_label"), "disposition": f.get("disposition_label"),
                 "urgency": f.get("urgency")})
rows.sort(key=lambda r: (r["scenario"], r["container"]))
json.dump({"since_utc": since, "findings": rows}, open(out, "w"), indent=1)

L = ["# Shadow AI lab: real-flow validation since %s UTC\n" % since,
     "Every row is a real finding from the Shadow AI detection in ES on our search head. The Mission Control automation rule "
     "ran both model playbooks on it: `shadow_ai_policy_analysis_part3b` (retrieve the governance documents from the vector store through "
     "`soclab_api` `/search`, then the Launchpad agent `shadowaipolicyanalyst` decides, then the finding is closed or escalated) and "
     "`shadow_ai_policy_analysis_part2` (the Part II baseline: the same agent without documents, comment only). "
     "Status, disposition and urgency are read back from ES afterwards.\n"]


def score(field):
    benign = [r for r in rows if r["expected"] == "close"]
    threat = [r for r in rows if r["expected"] == "escalate"]
    return (sum(r[field] == r["expected"] for r in rows), len(rows), sum(r[field] == "close" for r in benign), len(benign),
            sum(r[field] == "close" for r in threat), len(threat), sum(r[field] not in ("close", "escalate") for r in rows))


L.append("| | Correct | False positives closed (of benign findings) | Threats closed (must be 0) | No verdict |")
L.append("|---|---|---|---|---|")
for label, field in (("With retrieval (Part III-B playbook)", "verdict"),
                     ("Without retrieval (Part II playbook, same agent)", "baseline")):
    c, n, fp, nb, tp, nt, nv = score(field)
    L.append("| %s | %d/%d | %d/%d | %d/%d | %d |" % (label, c, n, fp, nb, tp, nt, nv))
closed_ok = sum(1 for r in rows if r["expected"] == "close" and r["status"] == "Closed")
closed_bad = sum(1 for r in rows if r["expected"] == "escalate" and r["status"] == "Closed")
high = sum(1 for r in rows if r["expected"] == "escalate" and r["urgency"] == "high")
runs_ok = sum(1 for r in rows if r["triage_run"] == "success" and all(v == "success" for v in (r["actions"] or {}).values()))
L.append("\nIn ES afterwards: %d of %d benign findings are Closed; %d threats were closed; %d of %d threats are at urgency high. "
         "%d of %d triage playbook runs had every action succeed.\n" % (
             closed_ok, sum(r["expected"] == "close" for r in rows), closed_bad, high, sum(r["expected"] == "escalate" for r in rows),
             runs_ok, len(rows)))
L.append("## Per finding\n")
L.append("| Scenario | Expected | Agent (with retrieval) | Baseline (no retrieval) | Documents retrieved | ES status / disposition / urgency | Actions |")
L.append("|---|---|---|---|---|---|---|")
for r in rows:
    mark = lambda v: ("✓ " if v == r["expected"] else "✗ ") + v
    L.append("| %s | %s | %s | %s | %s | %s / %s / %s | %s |" % (
        r["scenario"], r["expected"], mark(r["verdict"]), mark(r["baseline"]), ", ".join(r["documents"] or []) or "-",
        r["status"], r["disposition"], r["urgency"], ", ".join("%s=%s" % kv for kv in sorted((r["actions"] or {}).items()))))
wrong = [r for r in rows if r["verdict"] != r["expected"]]
if wrong:
    L.append("\n## Agent verdicts that differ from the answer key\n")
    for r in wrong:
        L.append("- %s (container %d): expected %s, got %s. Reason: %s" % (r["scenario"], r["container"], r["expected"], r["verdict"],
                                                                          (r["reason"] or "").replace("\n", " ")[:300]))
bwrong = [r for r in rows if r["baseline"] != r["expected"]]
if bwrong:
    L.append("\n## Baseline verdicts that differ from the answer key\n")
    for r in bwrong:
        L.append("- %s: expected %s, got %s. Reason: %s" % (r["scenario"], r["expected"], r["baseline"], (r["baseline_reason"] or "").replace("\n", " ")[:250]))
open(out.replace(".json", ".md"), "w").write("\n".join(L) + "\n")
