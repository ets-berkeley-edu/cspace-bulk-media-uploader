"""Production's pieces (design: Deploys, BP14; PA2 and PA5): its committed settings file, the deploy workflow's check
that it takes only a commit already deployed to ucb-qa (as Serena's DP9), and the GitHub environment rules
./bmu aws pipeline checks before making its pipeline."""
import json
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"
ENVIRONMENTS = DEPLOY / "environments"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy.yml"
CHECK = DEPLOY / "pipeline" / "check-preproduction.sh"


def committed_setting(conf: Path, name: str) -> str | None:
    """The last NAME=value line of a committed settings file, without its comment or quotes; None if absent."""
    values = re.findall(rf"^{name}=(\"[^\"]*\"|[^\s#]*)", conf.read_text(), re.MULTILINE)
    return values[-1].strip('"') if values else None


def shell_function(name: str) -> str:
    """One function of deploy/aws.sh, from its "name() {" line to the closing brace at the start of a line."""
    match = re.search(rf"^{name}\(\) {{.*?^}}$", (DEPLOY / "aws.sh").read_text(), re.MULTILINE | re.DOTALL)
    assert match, f"{name} isn't in deploy/aws.sh"
    return match.group(0)


# ---- ucb-prod.conf -----------------------------------------------------------------------------------------------

def test_production_is_protected_from_its_first_deploy():
    """ucb-prod holds UC Berkeley data from its first deploy: the pipeline deploys it (settings in SSM), its data and
    audit files are protected, self-review is never allowed, and it takes only a commit already on ucb-qa."""
    conf = ENVIRONMENTS / "ucb-prod.conf"
    expected = {"BMU_ENV_NAME": "prod", "SETTINGS": "ssm", "FRONT_DOOR": "alb", "WAF_ENABLED": "true",
                "PROTECT_DATA": "true", "AUDIT_OBJECT_LOCK": "true", "REQUIRE_CLEAN": "true",
                "SIMULATED_CSPACE": "false", "ALLOW_SELF_REVIEW": None, "PREPRODUCTION": "ucb-qa"}
    assert {name: committed_setting(conf, name) for name in expected} == expected
    assert (ENVIRONMENTS / "ucb-qa.conf").is_file()


def test_productions_account_network_name_and_museums_are_never_committed():
    """They go in SSM (settings push and set, as rtl-BmuProdSettings); the comments only describe them."""
    conf = ENVIRONMENTS / "ucb-prod.conf"
    for name in ("ACCOUNT_ID", "VPC_ID", "APP_SUBNET_IDS", "LB_SUBNET_IDS", "DOMAIN_NAME", "CERTIFICATE_ARN",
                 "ALLOWED_CIDRS", "CSPACE_TENANTS", "TENANT", "CSPACE_URL"):
        assert committed_setting(conf, name) is None, name


# ---- the deploy workflow -----------------------------------------------------------------------------------------

def test_the_deploy_workflow_offers_production():
    options = re.search(r"^\s+options: \[([^\]]*)\]", WORKFLOW.read_text(), re.MULTILINE)
    assert options and "ucb-prod" in {name.strip() for name in options.group(1).split(",")}


def test_the_deploy_workflow_checks_pre_production_before_anything_else():
    """The check runs in a job with no GitHub environment and no AWS sign-in, and the plan job waits for it."""
    workflow = WORKFLOW.read_text()
    job = workflow[workflow.index("  preproduction:"):workflow.index("  plan:")]
    assert "deploy/pipeline/check-preproduction.sh" in job
    assert "environment:" not in job and "id-token" not in job and "configure-aws-credentials" not in job
    plan = workflow[workflow.index("  plan:"):workflow.index("  apply:")]
    assert re.search(r"^    needs: preproduction$", plan, re.MULTILINE)
    assert os.access(CHECK, os.X_OK), "chmod +x deploy/pipeline/check-preproduction.sh"


# A fake gh for check-preproduction.sh: the deployments' latest states in STATES (comma-separated, "-" for a
# deployment with no status yet), its calls appended to CALLED.
FAKE_GH = """#!/usr/bin/env bash
echo "$*" >>"$CALLED"
case "$2" in
  repos/*/deployments\\?*) i=0; IFS=, read -ra states <<<"$STATES"
    for s in "${states[@]}"; do [ -n "$s" ] && echo "https://api.example.test/statuses/$i/$s"; i=$((i + 1)); done ;;
  https://api.example.test/statuses/*) s="${2%%\\?*}"; s="${s##*/}"; [ "$s" = - ] && echo "" || echo "$s" ;;
  *) exit 1 ;;
esac
"""
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def check_preproduction(tmp_path, environment, states):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(FAKE_GH)
    (bin_dir / "gh").chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "ENVIRONMENT": environment, "COMMIT": COMMIT,
           "REPOSITORY": "owner/repo", "STATES": states, "CALLED": str(tmp_path / "called"),
           "GITHUB_STEP_SUMMARY": str(tmp_path / "summary")}
    return subprocess.run([str(CHECK)], cwd=ROOT, env=env, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("states, allowed", [
    ("success", True),
    ("failure,success", True),  # a later run at the same commit failed: it was still deployed once
    ("", False),  # never deployed there
    ("failure", False),
    ("waiting,queued,-", False),  # waiting for its reviewer, or not started
    ("in_progress", False),
])
def test_production_takes_only_a_commit_deployed_to_ucb_qa(tmp_path, states, allowed):
    result = check_preproduction(tmp_path, "ucb-prod", states)
    assert (result.returncode == 0) is allowed, result.stderr
    first_call = (tmp_path / "called").read_text().splitlines()[0]
    assert f"sha={COMMIT}&environment=ucb-qa&" in first_call
    assert ("Refused" in (tmp_path / "summary").read_text()) is not allowed


def test_an_environment_without_pre_production_takes_any_commit(tmp_path):
    result = check_preproduction(tmp_path, "ucb-qa", "")
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "called").exists()


@pytest.mark.parametrize("environment", ["../ucb-prod", "UCB-PROD", "no-such-environment"])
def test_the_pre_production_check_refuses_a_name_that_isnt_an_environment(tmp_path, environment):
    assert check_preproduction(tmp_path, environment, "success").returncode != 0


# ---- the GitHub environments ./bmu aws pipeline checks (BP8, PA5) --------------------------------------------------

def environment_json(reviewers=True, prevent_self_review=True, can_admins_bypass=False):
    rules = [{"type": "required_reviewers", "prevent_self_review": prevent_self_review,
              "reviewers": [{"type": "Team", "reviewer": {"slug": "rtl-ops"}}]}] if reviewers else []
    return json.dumps({"deployment_branch_policy": {"custom_branch_policies": True}, "protection_rules": rules,
                       "can_admins_bypass": can_admins_bypass})


def check_github_environments(plan_json, env_json, preproduction="ucb-qa", allow_self_review="false"):
    """deploy/aws.sh's check_github_environments, with gh_get answering from the two environments' JSON."""
    script = f"""set -euo pipefail
die() {{ echo "DIE: $*"; exit 3; }}
gh_get() {{
  case "$1" in
    */deployment-branch-policies) echo '{{"branch_policies": [{{"name": "main", "type": "branch"}}]}}' ;;
    */environments/ucb-prod-plan) echo "$PLAN_JSON" ;;
    */environments/ucb-prod) echo "$ENV_JSON" ;;
  esac
}}
ENV=ucb-prod PIPELINE_REPO=owner/repo SIMULATED_CSPACE=false CONF=ucb-prod.conf
ALLOW_SELF_REVIEW={allow_self_review} PREPRODUCTION={preproduction}
{shell_function("check_github_environments")}
check_github_environments && echo READY
"""
    env = {**os.environ, "PLAN_JSON": plan_json, "ENV_JSON": env_json}
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, check=False)


def test_productions_environments_ready():
    """ucb-prod-plan: main only, no reviewer (anyone may start the plan); ucb-prod: a reviewer, never self-review,
    and no bypass by an administrator (PA5)."""
    r = check_github_environments(environment_json(reviewers=False), environment_json())
    assert "READY" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("env, problem", [
    (dict(can_admins_bypass=True), "Allow administrators to bypass"),
    (dict(prevent_self_review=False), "Prevent self-review"),
    (dict(reviewers=False), "a required reviewer"),
])
def test_productions_approval_rules_are_checked(env, problem):
    r = check_github_environments(environment_json(reviewers=False), environment_json(**env))
    assert "READY" not in r.stdout and problem in r.stdout and "ucb-prod needs" in r.stdout, r.stdout


def test_admin_bypass_is_checked_only_for_production():
    """QA (no PREPRODUCTION) keeps its rules: GitHub's default, which lets administrators bypass, isn't refused."""
    r = check_github_environments(environment_json(reviewers=False), environment_json(can_admins_bypass=True),
                                  preproduction="")
    assert "READY" in r.stdout, r.stdout
