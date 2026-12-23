#!/usr/bin/env python3
"""Generating search command `| soclabtokencert`: set up the token-signing certificate Splunk Cloud Connect 2.x needs,
now, instead of waiting for the data app's once-a-minute input, and show the result with Cloud Connect's own state.
The "Set up the certificate now" button on the lab app's page runs it. Same logic as the input (ensure_token_cert.py):
does nothing if a certificate is already configured and loaded."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import splunk.Intersplunk as si  # noqa: E402
from ensure_token_cert import Splunkd, ensure  # noqa: E402

CC_STATE = "/servicesNS/nobody/splunk_cloud_connect/configs/conf-cloud-connection/general"


def cloud_connect_state(splunkd):
    status, content = splunkd.call(CC_STATE)
    if status != 200 or not content:
        return {"cloud_connect": "not installed or not readable (HTTP %s)" % status}
    c = json.loads(content)["entry"][0]["content"]
    return {"cloud_connect": c.get("connectionState") or "not paired",
            "cloud_connect_token_setup": c.get("stcState") or "",
            "cloud_connect_reason": c.get("stcReason") or ""}


def main():
    _, _, settings = si.getOrganizedResults()
    session_key = settings.get("sessionKey")
    if not session_key:
        si.generateErrorResults("soclabtokencert: no session key (passauth missing from commands.conf?)")
        return
    status, detail = ensure(session_key)
    row = {"certificate": status, "detail": detail}
    row.update(cloud_connect_state(Splunkd(session_key)))
    si.outputResults([row])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # report in the search UI instead of a bare failure
        si.generateErrorResults("soclabtokencert: %s" % e)
