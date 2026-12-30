"""The alarms (design: Deploys, Alarms; deploy/terraform/app/alerts.tf). Two of them count log lines by a phrase, so
these tests take the lines the app really writes, formatted as it formats them, and match them against Terraform's own
patterns: a reworded log line would otherwise switch an alarm off without anyone noticing."""
import json
import logging
import subprocess

import pytest
from test_deploy import APP, DEPLOY, _aws_sh_functions, _blocks, _local
from test_finished import new_job, run_once

from bmu.cspace import CSpaceError
from bmu.failures import catalog
from bmu.reader import Reader
from bmu.worker import LOG_FORMAT, STOPPED_JOB, log_ending


def _patterns(alarm: str) -> dict:
    """{service: the phrase its log is searched for}. Each pattern is one phrase in quotes."""
    found = {}
    for service, pattern in _local("alerts.tf", "log_alarms")[alarm]["patterns"].items():
        phrase = pattern.replace('\\"', '"').strip('"')
        assert phrase and '"' not in phrase, (alarm, service)
        found[service] = phrase
    return found


def _counted(caplog, service: str) -> list[str]:
    """The alarms that would count a line in caplog, as the service writes it."""
    lines = [logging.Formatter(LOG_FORMAT).format(r) for r in caplog.records]
    return [alarm for alarm in ("run-failed", "cspace-refused") for phrase in [_patterns(alarm).get(service)]
            for line in lines if phrase and phrase in line]


@pytest.mark.parametrize("code", sorted(STOPPED_JOB))
def test_every_code_that_fails_a_job_raises_one_alarm(caplog, code):
    log_ending("pahma", "j1", 2, "Failed", code)
    assert _counted(caplog, "worker") == ["cspace-refused" if code in ("auth", "account_inactive") else "run-failed"]
    assert code in caplog.text and code in catalog()


@pytest.mark.parametrize(("status", "code"), [("Completed", ""), ("NeedsAttention", ""), ("NeedsAttention", "group_failed"),
                                              ("NeedsAttention", "cancelled")])
def test_a_run_staff_can_fix_or_cancelled_raises_none(caplog, status, code):
    log_ending("pahma", "j1", 2, status, code)
    assert not caplog.records


@pytest.mark.parametrize(("http_status", "alarm"), [(401, "cspace-refused"), (None, "run-failed")])
def test_a_failed_run_is_counted_once_and_names_nobody(api, login, add_uploaded, worker, fail_on, monkeypatch, caplog, http_status, alarm):
    login()
    job = new_job(api, "Secret name")
    add_uploaded(job, ["1-2345_1.jpg"])
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    if http_status:
        fail_on("media", status=http_status)
    else:
        monkeypatch.setattr(worker, "_run_rows", lambda *a: 1 / 0)  # anything the BMU has no code for
    with caplog.at_level(logging.INFO, logger="bmu.worker"):
        worker.tick()
    assert api.get(f"/api/jobs/{job}").json()["job"]["status"] == "Failed"
    assert _counted(caplog, "worker") == [alarm]
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith(("run failed:", "run refused:")))
    assert line.startswith(f"run {'refused' if http_status else 'failed'}: tenant=pahma job={job} run=1 code=")
    assert "admin" not in line and "Secret" not in line and ".jpg" not in line


def test_a_run_with_failed_documents_raises_no_alarm(api, login, add_uploaded, worker, fail_on, caplog):
    login()
    job = new_job(api)
    add_uploaded(job, ["1-2345_1.jpg"])
    fail_on("upload", status=413)
    j = run_once(api, job, worker)
    assert j["job"]["status"] == "NeedsAttention" and _counted(caplog, "worker") == []


@pytest.mark.parametrize(("code", "alarms"), [("auth", ["cspace-refused"]), ("forbidden", ["cspace-refused"]), ("unavailable", [])])
def test_only_a_refused_reader_account_raises_the_alarm(settings, caplog, code, alarms):
    Reader(settings, lambda u, p: None).refused(CSpaceError(code, "no", 401))
    assert _counted(caplog, "web") == alarms


def test_the_deployer_policy_allows_the_alarms_and_their_topic_and_no_more():
    policy = json.loads((DEPLOY / "iam" / "bmu-deployer-policy.json").read_text())
    st = {s["Sid"]: s for s in policy["Statement"]}
    assert st["Alarms"]["Resource"] == ["arn:aws:cloudwatch:us-west-2:*:alarm:bmu-@ENV@-*"]
    assert {r.split(":")[5] for r in st["AlertTopic"]["Resource"]} == {"bmu-@ENV@-alerts"}
    assert _blocks("alerts.tf", "resource", "aws_sns_topic")["alerts"]["name"] == "${local.name}-alerts"
    for alarm in _blocks("alerts.tf", "resource", "aws_cloudwatch_metric_alarm").values():
        assert alarm["alarm_name"].startswith("${local.name}-") and alarm["actions_enabled"] == "${var.running}"
    actions = st["Alarms"]["Action"] + st["AlertTopic"]["Action"]
    assert "sns:Publish" not in actions and not any("*" in a for a in actions)
    # the filters the alarms count with, on the BMU's own log groups
    assert "logs:PutMetricFilter" in st["Logs"]["Action"] and "logs:DeleteMetricFilter" in st["Logs"]["Action"]


def test_only_the_alarms_can_use_the_topics_key():
    doc = _blocks("alerts.tf", "data", "aws_iam_policy_document")["alerts_key"]["statement"]
    assert doc[0]["actions"] == "${local.key_admin_actions}"  # the account manages it, and can't use it (kms.tf)
    assert len(doc) == 2 and doc[1]["principals"][0]["identifiers"] == ["cloudwatch.amazonaws.com"]
    assert doc[1]["condition"][0]["variable"] == "aws:SourceArn"
    assert doc[1]["condition"][0]["values"][0].endswith(":alarm:${local.name}-*")


def test_the_alert_email_is_never_in_a_committed_file():
    """An address is personal data and the repository is public: it goes in SSM or a .local.conf."""
    for conf in (DEPLOY / "environments").glob("*.conf"):
        if not conf.name.endswith(".local.conf"):
            assert "ALERT_EMAIL=" not in conf.read_text(), conf.name
    assert "ALERT_EMAIL=' \"$CONF\" || die" in (DEPLOY / "aws.sh").read_text()
    assert "@" not in (APP / "alerts.tf").read_text()


@pytest.mark.parametrize(("value", "ok"), [
    ("alerts@example.org", True), ("a.b+c@lists.example.org", True), ("", False), ("alerts", False),
    ("one@example.org,two@example.org", False), ("one@example.org two@example.org", False), ("a'b@example.org", False)])
def test_aws_sh_takes_one_address(value, ok):
    run = subprocess.run(["bash", "-c", _aws_sh_functions("is_email") + '\nis_email "$1"', "bash", value], capture_output=True)
    assert (run.returncode == 0) is ok, run.stderr


@pytest.mark.parametrize(("topic", "answer", "expected"), [
    ("", "", "none"), ("arn:t", "arn:aws:sns:us-west-2:1:t:id", "confirmed"), ("arn:t", "PendingConfirmation", "pending"),
    ("arn:t", "None", "missing"), ("arn:t", "Deleted", "missing"), ("arn:t", "FAIL", "unknown")])
def test_status_says_whether_the_address_is_confirmed(topic, answer, expected):
    script = f"""set -euo pipefail
applied() {{ case "$1" in alert_topic_arn) echo "{topic}" ;; alert_email) echo "{'alerts@example.org' if topic else ''}" ;; esac; }}
aws_() {{ [ "{answer}" != FAIL ] || return 1; echo "{answer}"; }}
{_aws_sh_functions("alert_subscription")}
alert_subscription"""
    run = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert run.stdout.strip() == expected and run.returncode == 0, run.stderr
