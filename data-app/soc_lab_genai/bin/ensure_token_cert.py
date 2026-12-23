#!/usr/bin/env python3
"""Part of the Agentic SOC lab data app (scripted input in default/inputs.conf).

Make sure splunkd has a token-signing key, so Splunk Cloud Connect 2.x can set up service tokens (STC).

Cloud Connect reads authentication.conf [oauth2_settings] certFile and stops with "Token signing certificate not
usable" when it isn't set, which is the Splunk Enterprise default. On each run (scripted input, every minute):

  * certFile set and splunkd has an active token key -> nothing to do (the normal case after the first run)
  * certFile set to our certificate but no active key -> reload the token keys
  * certFile set to someone else's certificate        -> leave it alone, log a warning
  * certFile not set                                  -> create a unique RSA key + self-signed certificate (one PEM,
    key encrypted with a random password) under $SPLUNK_HOME/etc/auth/tokensign/, write [oauth2_settings] certFile and
    sslPassword to etc/system/local through the REST API, then reload the token keys. No restart needed.

Cloud Connect notices the active key within a minute and finishes its setup on its own.
"""
import fcntl
import json
import logging
import logging.handlers
import os
import secrets
import socket
import subprocess
import sys
import tempfile

import splunk
import splunk.rest as rest

SPLUNK_HOME = os.environ.get("SPLUNK_HOME", "/opt/splunk")
KEY_DIR = os.path.join(SPLUNK_HOME, "etc", "auth", "tokensign")
PEM = os.path.join(KEY_DIR, "token_signing.pem")
LOG_FILE = os.path.join(SPLUNK_HOME, "var", "log", "splunk", "cloud_connect_token_cert.log")

log = logging.getLogger("cloud_connect_token_cert")
log.setLevel(logging.INFO)
_handler = logging.handlers.RotatingFileHandler(LOG_FILE, maxBytes=1_000_000, backupCount=2)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(_handler)


class Splunkd:
    def __init__(self, session_key):
        self.session_key = session_key

    def call(self, path, method="GET", postargs=None, getargs=None):
        # simpleRequest raises on 404 (and some other codes) even with raiseAllErrors=False; return them as statuses.
        try:
            resp, content = rest.simpleRequest(path, sessionKey=self.session_key, method=method, postargs=postargs,
                                               getargs=dict(getargs or {}, output_mode="json"), raiseAllErrors=False)
        except splunk.RESTException as e:
            return int(getattr(e, "statusCode", 0) or 500), None
        return int(resp.status), content

    def cert_file(self):
        status, content = self.call("/services/configs/conf-authentication/oauth2_settings")
        if status == 404:
            return None
        if status != 200:
            raise RuntimeError("reading [oauth2_settings]: HTTP %s" % status)
        return (json.loads(content)["entry"][0]["content"].get("certFile") or "").strip() or None

    def active_key_count(self):
        status, content = self.call("/services/authorization/tokens-keys")
        if status != 200:
            return 0
        return len(json.loads(content).get("entry", []))

    def write_settings(self, cert_file, password):
        settings = {"certFile": cert_file, "sslPassword": password}
        status, content = self.call("/servicesNS/nobody/system/configs/conf-authentication", "POST",
                                    dict(settings, name="oauth2_settings"))
        if status == 409:   # the stanza exists without certFile
            status, content = self.call("/servicesNS/nobody/system/configs/conf-authentication/oauth2_settings",
                                        "POST", settings)
        if status not in (200, 201):
            raise RuntimeError("writing [oauth2_settings]: HTTP %s" % status)

    def reload_keys(self):
        status, _ = self.call("/services/admin/tokens-keys/_reload")
        if status != 200:
            raise RuntimeError("reloading token keys: HTTP %s" % status)


def openssl():
    bundled = os.path.join(SPLUNK_HOME, "bin", "openssl")
    return bundled if os.path.exists(bundled) else "openssl"


def create_certificate():
    """Write a new key + self-signed certificate to PEM; return the key's password."""
    os.makedirs(KEY_DIR, mode=0o700, exist_ok=True)
    password = secrets.token_hex(24)
    with tempfile.TemporaryDirectory(dir=KEY_DIR) as work:
        pw_file, key, cert, cnf = (os.path.join(work, n) for n in ("pw", "key.pem", "cert.pem", "req.cnf"))
        with open(os.open(pw_file, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(password)
        with open(cnf, "w") as f:
            f.write("[req]\ndistinguished_name = dn\nprompt = no\n[dn]\nCN = %s token signing\n"
                    % socket.getfqdn()[:40])
        genrsa = [openssl(), "genrsa", "-aes256", "-passout", "file:" + pw_file, "-out", key, "2048"]
        # Prefer the traditional PEM key format (what Splunk's own server.pem uses); older OpenSSL has no flag for it.
        if subprocess.run(genrsa[:2] + ["-traditional"] + genrsa[2:], capture_output=True).returncode != 0:
            subprocess.run(genrsa, check=True, capture_output=True)
        subprocess.run([openssl(), "req", "-new", "-x509", "-days", "3650", "-config", cnf, "-key", key,
                        "-passin", "file:" + pw_file, "-out", cert], check=True, capture_output=True)
        tmp_pem = os.path.join(work, "token_signing.pem")
        with open(os.open(tmp_pem, os.O_WRONLY | os.O_CREAT, 0o600), "w") as out:
            for part in (cert, key):
                with open(part) as f:
                    out.write(f.read())
        os.replace(tmp_pem, PEM)
    return password


def ensure(session_key):
    """Make sure there's an active token-signing key. Returns (status, detail); status is one of
    ok, created, reloaded, not_ours, failed. Used by the scripted input and by `| soclabtokencert`."""
    os.makedirs(KEY_DIR, mode=0o700, exist_ok=True)
    with open(os.path.join(KEY_DIR, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        splunkd = Splunkd(session_key)
        cert_file = splunkd.cert_file()

        if cert_file and splunkd.active_key_count() > 0:
            return "ok", "certFile %s, and splunkd has an active token key" % cert_file
        if cert_file and cert_file != PEM:
            log.warning("certFile is set to %s (not ours) but splunkd has no active token key; leaving it alone",
                        cert_file)
            return "not_ours", ("certFile is set to %s, which this app didn't create, and splunkd has no active "
                                "token key: fix that certificate, or remove [oauth2_settings] so the app can create one"
                                % cert_file)
        if cert_file == PEM and os.path.exists(PEM):
            log.info("certFile is ours but no active token key; reloading token keys")
            status = "reloaded"
        else:
            password = create_certificate()
            splunkd.write_settings(PEM, password)
            log.info("created %s and set [oauth2_settings] certFile", PEM)
            status = "created"

        splunkd.reload_keys()
        count = splunkd.active_key_count()
        if count:
            log.info("token keys reloaded; %d active key(s). Cloud Connect picks it up within a minute", count)
            return status, "%s; splunkd has %d active token key(s). Cloud Connect picks it up within a minute" % (
                "created a certificate" if status == "created" else "reloaded the token keys", count)
        log.error("token keys reloaded but splunkd reports no active key; see splunkd.log "
                  "(AuthenticationRSAKeysManager). A splunkd restart loads it at startup")
        return "failed", ("the certificate is configured but splunkd loaded no key; restart Splunk "
                          "(Settings > Server controls) and it loads at startup")


def main():
    session_key = sys.stdin.readline().strip()
    if not session_key:
        log.error("no session key on stdin (passAuth missing from inputs.conf?)")
        return 1
    ensure(session_key)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log.exception("failed")
        sys.exit(1)
