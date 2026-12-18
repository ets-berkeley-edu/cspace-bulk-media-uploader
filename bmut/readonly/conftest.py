"""Read-only browser checks of a deployed BMU, production included (README: Read-only checks after a deploy).

They never sign in: signing in stores a session and opening drafts saves check results, so the only read-only view
of a deployment is what anyone sees signed out. Three things keep them read-only, whatever a test does:

- the page object they use (ReadOnlyPage) refuses to type, click or choose files;
- every page gets a script, before its own, that refuses any request but GET (fetch, XMLHttpRequest, beacons and
  form submissions) and notes what it refused;
- after every test, Chrome's own network log must show only GET requests with no credentials, the page must have
  refused nothing, and the browser must hold no cookie for the BMU.

BMUT_READONLY_URL is the deployment (./bmu test-readonly <url> sets it). Without it they run against the test stack
that ./bmu test started, so CI keeps them working. The main suite's base_url still refuses anything but that stack.
"""
from __future__ import annotations

import json
import os
import urllib.request
from collections.abc import Iterator

import pytest
from selenium import webdriver

from bmut.conftest import new_browser

READONLY_URL = os.environ.get("BMUT_READONLY_URL") or os.environ.get("BMUT_BASE_URL", "http://localhost:5573/")

# Runs in every page before the app's own scripts (Page.addScriptToEvaluateOnNewDocument).
GUARD = r"""
(() => {
  const refused = window.__bmutRefused = [];
  const ok = m => ['GET', 'HEAD'].includes(String(m || 'GET').toUpperCase());
  const refuse = (what, method, url) => { refused.push(`${what} ${method} ${url}`); throw new Error(`bmut read-only: refused ${what} ${method} ${url}`); };
  const fetch0 = window.fetch;
  window.fetch = function (input, init) {
    const method = (init && init.method) || (input && input.method) || 'GET';
    if (!ok(method)) { try { refuse('fetch', method, String(input && input.url || input)); } catch (e) { return Promise.reject(e); } }
    return fetch0.apply(this, arguments);
  };
  const open0 = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url) {
    if (!ok(method)) refuse('XMLHttpRequest', method, url);
    return open0.apply(this, arguments);
  };
  navigator.sendBeacon = (url) => { refused.push(`sendBeacon POST ${url}`); return false; };
  const submit0 = HTMLFormElement.prototype.submit;
  HTMLFormElement.prototype.submit = function () { refuse('form.submit', this.method || 'GET', this.action); };
  HTMLFormElement.prototype.requestSubmit = function () { refuse('form.requestSubmit', this.method || 'GET', this.action); };
  addEventListener('submit', e => { e.preventDefault(); e.stopImmediatePropagation(); refused.push(`submit ${e.target.action}`); }, true);
})();
"""


@pytest.fixture(scope="session")
def base_url() -> str:
    """The deployment to check (this folder's own: these tests send only GETs, so they may run anywhere)."""
    return READONLY_URL if READONLY_URL.endswith("/") else READONLY_URL + "/"


@pytest.fixture(scope="session")
def env(base_url: str) -> dict:
    """What the deployment says about itself (GET /api/env, no sign-in): its label, whether its CollectionSpace is
    real, its museums. The tests check the page against it."""
    req = urllib.request.Request(base_url + "api/env", method="GET", headers={"User-Agent": "bmut-readonly"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


@pytest.fixture
def driver(request: pytest.FixtureRequest, base_url: str) -> Iterator[webdriver.Chrome]:
    browser = new_browser(request.config, logging={"performance": "ALL", "browser": "ALL"})
    browser.execute_cdp_cmd("Network.enable", {})
    browser.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": GUARD})
    yield browser
    try:
        problems = sent_other_than_get(browser) + refused_by_page(browser)
        cookies = browser.get_cookies()
        if cookies:
            problems.append(f"the browser holds cookies: {[c['name'] for c in cookies]}")
    finally:
        browser.quit()
    assert not problems, "Not read-only:\n  " + "\n  ".join(problems)


def sent_other_than_get(browser: webdriver.Chrome) -> list[str]:
    """Every request Chrome sent that wasn't a plain GET, or that carried credentials (its performance log)."""
    out = []
    for entry in browser.get_log("performance"):
        msg = json.loads(entry["message"])["message"]
        if msg.get("method") != "Network.requestWillBeSent":
            continue
        req = msg["params"]["request"]
        if req["url"].startswith(("data:", "blob:", "chrome")):
            continue
        headers = {k.lower() for k in req.get("headers", {})}
        if req["method"] not in ("GET", "HEAD"):
            out.append(f"{req['method']} {req['url']}")
        if headers & {"authorization", "cookie"}:
            out.append(f"credentials sent with {req['method']} {req['url']}")
    return out


def refused_by_page(browser: webdriver.Chrome) -> list[str]:
    try:
        return [f"the page tried: {r}" for r in browser.execute_script("return window.__bmutRefused || []")]
    except Exception:  # the window is already gone: Chrome's network log above still covers it
        return []


def browser_errors(browser: webdriver.Chrome) -> list[str]:
    """The console's errors, except the one a signed-out page always has (GET /api/me answering 401) and Chrome's own
    request for /favicon.ico: the app has no favicon, which the web app answers with the page (its fallback) and the
    test stack's Vite dev server with a 404."""
    return [e["message"] for e in browser.get_log("browser")
            if e["level"] == "SEVERE" and "/api/me" not in e["message"] and "/favicon.ico" not in e["message"]]
