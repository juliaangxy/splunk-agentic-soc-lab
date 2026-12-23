"""Splunk REST calls for the facilitator scripts, over either of Splunk's two front doors. Python 3 standard library.

  https://<host>:8089   the management port: basic auth, as on a stack where every port is reachable
  https://<host>        anything else is Splunk Web (443 on Splunk Show, where 8089 is closed): sign in like a browser,
                        then send the same REST calls through Splunk Web's pass-through, <web>/<locale>/splunkd/__raw/...,
                        with the session cookie and the CSRF token Splunk Web issued

  sp = Splunk(url, user, password); code, data = sp.req("GET", "/servicesNS/nobody/...?output_mode=json")
"""

import base64, http.cookiejar, json, ssl, sys, urllib.error, urllib.parse, urllib.request

CTX = ssl._create_unverified_context()   # lab stacks use self-signed certificates


class Splunk:
    def __init__(self, url, user, password, locale="en-US"):
        u = urllib.parse.urlsplit(url.rstrip("/"))
        origin = "%s://%s" % (u.scheme, u.netloc)
        self.headers = {}
        self.opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX))
        if u.port == 8089:
            self.via, self.base = "management port", origin
            self.headers["Authorization"] = "Basic " + base64.b64encode(("%s:%s" % (user, password)).encode()).decode()
            return
        self.via, self.base = "Splunk Web", "%s/%s/splunkd/__raw" % (origin, locale)
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=CTX),
                                                  urllib.request.HTTPCookieProcessor(jar))
        login = "%s/%s/account/login" % (origin, locale)
        self.opener.open(login, timeout=60).read()                       # sets the cval cookie the login form needs
        cval = next((c.value for c in jar if c.name == "cval"), "")
        form = urllib.parse.urlencode({"username": user, "password": password, "cval": cval,
                                       "set_has_logged_in": "false"}).encode()
        try:
            self.opener.open(urllib.request.Request(login, data=form, headers={"X-Requested-With": "XMLHttpRequest"}),
                             timeout=60).read()
        except urllib.error.HTTPError as e:
            sys.exit("Splunk Web sign-in at %s failed: HTTP %s (check the user and password)" % (login, e.code))
        csrf = next((c.value for c in jar if c.name.startswith("splunkweb_csrf_token_")), None)
        if not csrf or not any(c.name.startswith("splunkd_") for c in jar):
            sys.exit("Splunk Web sign-in at %s failed: no session (check the user and password)" % login)
        self.headers.update({"X-Splunk-Form-Key": csrf, "X-Requested-With": "XMLHttpRequest"})

    def req(self, method, path, body=None, form=None, timeout=120):
        """(status, parsed JSON or the start of the text). path starts with /services or /servicesNS."""
        data, ctype = None, "application/json"
        if body is not None:
            data = json.dumps(body).encode()
        if form is not None:
            data, ctype = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
        r = urllib.request.Request(self.base + path, data=data, method=method,
                                   headers=dict(self.headers, **{"Content-Type": ctype}))
        try:
            with self.opener.open(r, timeout=timeout) as resp:
                raw = resp.read()
                try:
                    return resp.status, json.loads(raw) if raw.strip() else {}
                except ValueError:
                    return resp.status, raw.decode(errors="replace")[:300]
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(errors="replace")[:400]
