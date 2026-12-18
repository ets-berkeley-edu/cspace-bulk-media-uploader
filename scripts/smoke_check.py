#!/usr/bin/env python3
"""Read-only smoke check of a deployed BMU, production included: what anyone on the internet can see, without
signing in. It sends GET requests only, keeps no cookies and sends no credentials, so it writes nothing to the
BMU's tables or bucket and never reaches CollectionSpace. (Signing in is not read-only: it stores a session, and
signed-in pages save check results; see deploy/README.md, "Checking a deployment, read-only".)

  python3 scripts/smoke_check.py                                   # production, https://bmu.cspace.berkeley.edu
  python3 scripts/smoke_check.py https://bmu-qa.cspace.berkeley.edu
  python3 scripts/smoke_check.py --museum pahma --bundle index-DhMFfTSS.js
  python3 scripts/smoke_check.py --dist frontend/dist              # the bundle must match this build

Checks: /api/health; /api/env (label, real CollectionSpace, museums); the app's page, a reload of an inner page,
and its script and style files; signed-in endpoints answer 401; unknown API paths answer 404, not the page; the app
is a production build, without the Demo tools; the security headers; the HTTP address sends you to HTTPS; the
certificate's expiry.
Exit status 0 when every check passes, 1 otherwise. Python's standard library only.
"""
import argparse
import datetime
import json
import re
import socket
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PRODUCTION = "https://bmu.cspace.berkeley.edu"
USER_AGENT = "bmu-smoke-check"
BUNDLE = re.compile(r'<script[^>]+src="(/assets/index-[^"]+\.js)"')
STYLE = re.compile(r'<link[^>]+href="(/assets/[^"]+\.css)"')
CHUNK = re.compile(r"(?<![\w.-])([A-Za-z][\w.]*-[\w-]{8}\.js)")  # Vite's hashed chunk names, e.g. BaseView-D_sOXeN2.js
CERT_WARN_DAYS = 30


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


# No cookie handler and no redirects: nothing is stored between requests, and each answer is the server's own.
OPENER = urllib.request.build_opener(NoRedirect)


def get(url, timeout=20):
    """The one way this script talks to the server: a GET, with no cookies or credentials."""
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": USER_AGENT})
    assert req.get_method() == "GET"
    try:
        with OPENER.open(req, timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode("utf-8", "replace")


class Report:
    def __init__(self):
        self.failed = 0

    def check(self, ok, what, detail=""):
        print(f"  {'PASS' if ok else 'FAIL'}  {what}{f'  ({detail})' if detail else ''}")
        self.failed += not ok
        return ok

    def note(self, what):
        print(f"  info  {what}")


def check_headers(rep, where, headers, https):
    csp = headers.get("content-security-policy", "")
    rep.check("script-src 'self'" in csp and "frame-ancestors 'none'" in csp, f"{where}: Content-Security-Policy",
              csp[:80] or "missing")
    rep.check(headers.get("x-content-type-options") == "nosniff", f"{where}: X-Content-Type-Options nosniff")
    rep.check(headers.get("x-frame-options") == "DENY", f"{where}: X-Frame-Options DENY")
    rep.check(headers.get("referrer-policy") == "same-origin", f"{where}: Referrer-Policy same-origin")
    if https:
        rep.check(headers.get("strict-transport-security", "").startswith("max-age="),
                  f"{where}: Strict-Transport-Security", headers.get("strict-transport-security", "missing"))


def dist_bundle(dist):
    m = BUNDLE.search((Path(dist) / "index.html").read_text())
    return m.group(1).rsplit("/", 1)[-1] if m else None


def run(base, museum=None, bundle=None, allow_demo=False, check_http=True, check_cert=True):
    base = base.rstrip("/")
    https = base.startswith("https://")
    rep = Report()
    print(f"Read-only smoke check of {base} (GET only, no sign-in)\n")

    print("API")
    s, h, body = get(f"{base}/api/health")
    rep.check(s == 200 and body.strip().replace(" ", "") == '{"ok":true}', "/api/health answers ok", f"HTTP {s}")
    check_headers(rep, "/api/health", h, https)
    rep.check(h.get("cache-control") == "no-store", "/api/health: Cache-Control no-store", h.get("cache-control", "missing"))

    s, h, body = get(f"{base}/api/env")
    env = {}
    if rep.check(s == 200, "/api/env answers", f"HTTP {s}"):
        try:
            env = json.loads(body)
        except ValueError:
            rep.check(False, "/api/env is JSON")
    if env:
        keys = [t.get("key") for t in env.get("tenants", [])]
        rep.note(f"label: {env.get('label')!r}; real CollectionSpace: {env.get('realCollectionSpace')}; museums: {keys}")
        rep.check(bool(keys), "/api/env lists at least one museum")
        if museum:
            rep.check(museum in keys, f"/api/env lists {museum}")

    for path in ("/api/me", "/api/jobs"):
        s, _, _ = get(f"{base}{path}")
        rep.check(s == 401, f"{path} without signing in answers 401", f"HTTP {s}")
    s, h, _ = get(f"{base}/api/no-such-endpoint")
    rep.check(s == 404 and "json" in h.get("content-type", ""), "an unknown /api/ path answers 404, not the page",
              f"HTTP {s}, {h.get('content-type', '')}")

    print("\nThe app's page")
    s, h, page = get(f"{base}/")
    rep.check(s == 200 and "text/html" in h.get("content-type", ""), "/ answers with the page", f"HTTP {s}")
    check_headers(rep, "/", h, https)
    rep.check(h.get("cache-control") == "no-store", "/: Cache-Control no-store", h.get("cache-control", "missing"))
    m = BUNDLE.search(page)
    served = m.group(1) if m else None
    rep.check(bool(served), "the page loads its script bundle", served or "no /assets/index-*.js")
    if served and bundle:
        name = served.rsplit("/", 1)[-1]
        rep.check(name == bundle, "the bundle is the expected build", f"served {name}, expected {bundle}")
    for path in ("/login", "/queue", "/job/no-such-job"):
        s, h, inner = get(f"{base}{path}")
        same = (BUNDLE.search(inner) or [None, None])[1] == served
        rep.check(s == 200 and same, f"reloading {path} serves the same page", f"HTTP {s}")
    assets = [served] if served else []
    assets += STYLE.findall(page)
    for asset in assets:
        s, h, _ = get(f"{base}{asset}")
        rep.check(s == 200 and "immutable" in h.get("cache-control", ""), f"{asset} loads, cached as immutable",
                  f"HTTP {s}, {h.get('cache-control', 'no Cache-Control')}")
    if served:
        # The Demo tools' API needs a session, so it can't be checked without signing in. Their pane is only in a
        # Demo build (npm run build:demo), as a chunk the app's lazily loaded chunks name: look for it there.
        _, _, main_js = get(f"{base}{served}")
        chunks = sorted(set(CHUNK.findall(main_js)) - {served.rsplit("/", 1)[-1]})
        demo = [c for c in chunks if "DemoPane" in c or "DemoPane" in get(f"{base}/assets/{c}")[2]]
        if allow_demo:
            rep.note(f"Demo build: {'yes' if demo else 'no'} (allowed here)")
        else:
            rep.check(not demo, "the app is a production build, without the Demo tools",
                      f"{len(chunks)} chunks read" + (f"; DemoPane named in {demo[0]}" if demo else ""))

    host = urllib.parse.urlsplit(base).hostname
    if https and check_http:
        print("\nHTTPS")
        try:
            s, h, _ = get(f"http://{host}/", timeout=10)
            loc = h.get("location", "")
            rep.check(s in (301, 302, 307, 308) and loc.startswith(f"https://{host}"), "http:// sends you to https://",
                      f"HTTP {s} {loc}")
        except (urllib.error.URLError, OSError) as e:
            rep.note(f"http://{host}/ doesn't answer ({e}); browsers that try HTTP first get no page there")
    if https and check_cert:
        try:
            ctx = ssl.create_default_context()
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2  # never offer TLS 1.0 or 1.1
            with socket.create_connection((host, urllib.parse.urlsplit(base).port or 443), timeout=10) as sock:
                with ctx.wrap_socket(sock, server_hostname=host) as tls:
                    not_after = tls.getpeercert()["notAfter"]
            ends = datetime.datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), datetime.timezone.utc)
            days = (ends - datetime.datetime.now(datetime.timezone.utc)).days
            rep.check(days >= CERT_WARN_DAYS, f"the certificate is valid for {CERT_WARN_DAYS}+ more days",
                      f"until {ends:%Y-%m-%d}, {days} days")
        except (OSError, ssl.SSLError, KeyError) as e:
            rep.check(False, "the certificate can be read", str(e))

    print(f"\n{'All checks passed.' if not rep.failed else f'{rep.failed} check(s) failed.'}")
    return 0 if not rep.failed else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("url", nargs="?", default=PRODUCTION, help=f"the deployment's address (default {PRODUCTION})")
    p.add_argument("--museum", help="a museum key /api/env must list, e.g. pahma")
    p.add_argument("--bundle", help="the script bundle's expected name, e.g. index-DhMFfTSS.js")
    p.add_argument("--dist", help="a frontend build (frontend/dist) whose bundle must be the one served")
    p.add_argument("--allow-demo", action="store_true", help="don't require a production build (a Demo build, as in sim environments)")
    p.add_argument("--no-http", action="store_true", help="skip the http:// to https:// check")
    p.add_argument("--no-cert", action="store_true", help="skip the certificate's expiry check")
    a = p.parse_args(argv)
    bundle = a.bundle or (dist_bundle(a.dist) if a.dist else None)
    if a.dist and not bundle:
        p.error(f"no /assets/index-*.js in {a.dist}/index.html")
    return run(a.url, a.museum, bundle, a.allow_demo, not a.no_http, not a.no_cert)


if __name__ == "__main__":
    sys.exit(main())
