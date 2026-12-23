#!/usr/bin/env python3
"""Scripted input for the Agentic SOC lab: one simulated Secure Service Edge / CASB web log event per run for generative AI
app activity (app catalog status, app instance, activity, DLP), picked in rotation from scenarios.json (14 scenarios, so
a full cycle every 14 minutes at interval 60), tagged test_run="stream". It also releases queued test-batch events
(written by the soclabbatch command, soclabbatch.py), PER_RUN a minute: a batch of 14 arrives over about 5 minutes, so
the findings, and the playbook runs they start, come in a few at a time instead of all at once (a burst of agent
searches would hit the SOAR account's concurrent search quota). The scenario id and expected verdict are never written
to the event."""
import hashlib, json, os, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(os.environ.get("SPLUNK_HOME", "/opt/splunk"), "var", "run", "soc_lab_genai", "queue")
PER_RUN = 3
FIELDS = ("user", "department", "src", "app", "site", "app_sanctioned", "ccl", "login", "instance_id", "instance_type",
          "activity", "object", "object_type", "dlp_profile", "dlp_label", "dlp_matches", "bytes_out", "policy_action")


def load_scenarios():
    with open(os.path.join(HERE, "scenarios.json")) as f:
        return json.load(f)["scenarios"]


def event_for(sc, tag, test_run):
    """The event for one scenario. tag makes sse_event_id unique (the minute for the stream, the run ID for a batch)."""
    event = {"vendor_product": "Lab Secure Service Edge", "appcategory": "Generative AI", "type": "nspolicy",
             "sse_event_id": "sse-%s-%s" % (hashlib.sha1(sc["id"].encode()).hexdigest()[:6], tag),
             "transaction_id": str(uuid.uuid4()), "test_run": test_run}
    event.update({k: sc[k] for k in FIELDS})
    return event


def release_queued():
    """The oldest PER_RUN queued test-batch events (one JSON file each), removed from the queue."""
    try:
        names = sorted(n for n in os.listdir(QUEUE) if n.endswith(".json"))[:PER_RUN]
    except FileNotFoundError:
        return []
    out = []
    for n in names:
        path = os.path.join(QUEUE, n)
        try:
            with open(path) as f:
                out.append(f.read().strip())
            os.remove(path)
        except OSError:
            continue
    return out


def main():
    scenarios = load_scenarios()
    minute = int(time.time() // 60)
    lines = [json.dumps(event_for(scenarios[minute % len(scenarios)], minute, "stream"))] + release_queued()
    sys.stdout.write("\n".join(lines) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
