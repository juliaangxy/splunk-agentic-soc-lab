#!/usr/bin/env python3
"""Generating search command `| soclabbatch`: queues one event for each of the 14 lab scenarios, all tagged with a new
test_run ID (run-xxxxxx), and lists them. The data app's scripted input (genai_sse_gen.py) releases the queue 3 events a
minute, so the batch arrives over about 5 minutes and the detection turns 12 of its events into findings as they come
in. The macro `soclab_send_batch` runs it."""
import json, os, random, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import splunk.Intersplunk as si  # noqa: E402
from genai_sse_gen import PER_RUN, QUEUE, event_for, load_scenarios  # noqa: E402

ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"


def main():
    run = "run-" + "".join(random.SystemRandom().choice(ALPHABET) for _ in range(6))
    os.makedirs(QUEUE, exist_ok=True)
    stamp = "%d" % (time.time() * 1000)
    rows = []
    for i, sc in enumerate(load_scenarios()):
        ev = event_for(sc, run, run)
        tmp = os.path.join(QUEUE, "%s-%s-%02d.tmp" % (stamp, run, i))
        with open(tmp, "w") as f:
            f.write(json.dumps(ev))
        os.rename(tmp, tmp[:-4] + ".json")   # the input only reads complete .json files
        row = {k: ev[k] for k in ("test_run", "user", "department", "app", "activity", "object", "dlp_label")}
        row["arrives_in"] = "about %d min" % (i // PER_RUN + 1)
        rows.append(row)
    si.outputResults(rows)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # report in the search UI instead of a bare failure
        si.generateErrorResults("soclabbatch: %s" % e)
