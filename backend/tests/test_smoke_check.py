"""scripts/smoke_check.py, the read-only smoke check of a deployment, run against the real web app in-process (its
requests go through a TestClient instead of the network): it passes on a healthy deployment, fails on what it should,
and sends only GETs, with no cookies or credentials, leaving the BMU's tables and bucket exactly as they were."""
import importlib.util
import re
import urllib.parse
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bmu.app import create_app

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "smoke_check.py"
BUNDLE = "index-abc123.js"


@pytest.fixture
def smoke():
    spec = importlib.util.spec_from_file_location("smoke_check", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build(tmp_path, demo=False):
    """A built app shaped like Vite's: the page, its bundle naming a lazily loaded chunk, and in a Demo build
    (npm run build:demo) that chunk naming the Demo pane's own chunk, as the real builds do."""
    out = tmp_path / ("demo" if demo else "static")
    (out / "assets").mkdir(parents=True)
    (out / "index.html").write_text(f'<!doctype html><title>BMU</title><script type="module" crossorigin '
                                    f'src="/assets/{BUNDLE}"></script><link rel="stylesheet" crossorigin '
                                    f'href="/assets/index-def456.css">')
    (out / "assets" / BUNDLE).write_text('const r=[{path:"/",component:()=>import("./BaseView-D_sOXeN2.js")}]')
    (out / "assets" / "BaseView-D_sOXeN2.js").write_text(
        'const p=()=>import("./DemoPane-RpZKWr4o.js")' if demo else "export default {}")
    (out / "assets" / "index-def456.css").write_text("body{}")
    return out


@pytest.fixture
def deployment(services, tmp_path, smoke, monkeypatch):
    """The web app as AWS runs it (the built app, Secure cookie, HTTPS), reached by the script's get()."""
    services.settings.cookie_secure = True
    sent = []

    def start(demo=False):
        services.settings.static_dir = str(build(tmp_path, demo))
        client = TestClient(create_app(services), base_url="https://bmu.example")

        def get(url, timeout=20):
            parts = urllib.parse.urlsplit(url)
            r = client.get(parts.path + (f"?{parts.query}" if parts.query else ""), follow_redirects=False)
            sent.append((r.request.method, r.request.headers.get("cookie"), r.request.headers.get("authorization")))
            return r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.text

        monkeypatch.setattr(smoke, "get", get)
        return sent
    return start


def run(smoke, **kw):
    return smoke.run("https://bmu.example", check_http=False, check_cert=False, **kw)


def everything(services):
    """Every item in the BMU's tables and every object in its bucket."""
    s = services.storage
    items = {t.name: sorted(map(str, t.scan()["Items"])) for t in (s.jobs, s.sessions, s.credentials, s.audit_table)}
    objs = s.s3.list_objects_v2(Bucket=services.settings.s3_bucket).get("Contents", [])
    return items, sorted(o["Key"] for o in objs)


def test_a_healthy_deployment_passes_with_gets_only_and_nothing_written(smoke, deployment, services, capsys):
    before = everything(services)
    sent = deployment()
    assert run(smoke, museum="pahma", bundle=BUNDLE) == 0, capsys.readouterr().out
    out = capsys.readouterr().out
    assert "FAIL" not in out and "All checks passed." in out
    assert sent and all(m == "GET" and not cookie and not auth for m, cookie, auth in sent)
    assert everything(services) == before


def test_the_wrong_bundle_or_museum_fails(smoke, deployment, capsys):
    deployment()
    assert run(smoke, museum="ucjeps", bundle="index-other.js") == 1
    out = capsys.readouterr().out
    assert "FAIL  /api/env lists ucjeps" in out
    assert "FAIL  the bundle is the expected build  (served index-abc123.js, expected index-other.js)" in out


def test_a_demo_build_fails_unless_allowed(smoke, deployment, capsys):
    deployment(demo=True)
    assert run(smoke) == 1
    assert ("FAIL  the app is a production build, without the Demo tools  (1 chunks read; DemoPane named in "
            "BaseView-D_sOXeN2.js)") in capsys.readouterr().out
    assert run(smoke, allow_demo=True) == 0
    assert "info  Demo build: yes (allowed here)" in capsys.readouterr().out


def test_a_missing_security_header_fails(smoke, deployment, capsys, monkeypatch):
    deployment()
    real = smoke.get

    def without_csp(url, timeout=20):
        status, headers, body = real(url, timeout)
        headers.pop("content-security-policy", None)
        return status, headers, body
    monkeypatch.setattr(smoke, "get", without_csp)
    assert run(smoke) == 1
    assert "FAIL  /: Content-Security-Policy  (missing)" in capsys.readouterr().out


def test_dist_gives_the_expected_bundle(smoke, tmp_path):
    assert smoke.dist_bundle(build(tmp_path)) == BUNDLE


def test_the_script_can_only_send_gets(smoke):
    src = SCRIPT.read_text()
    assert not re.search(r"\b(POST|PUT|PATCH|DELETE)\b", src.split('"""', 2)[2])  # nothing but GET after the docstring
    assert src.count("urllib.request.Request(") == 1 and 'method="GET"' in src
    assert "HTTPCookieProcessor" not in src and "Authorization" not in src
