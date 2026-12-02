"""deploy/aws.sh, run against stand-ins for the aws, terraform, docker and curl commands (nothing reaches AWS):

- the museums (CSPACE_TENANTS, or TENANT and CSPACE_URL): checked, and passed to Terraform as its tenants map;
- the museum check: a deployed museum's CollectionSpace server never changes; museums can be added, and removed only
  without unfinished jobs and once its name is typed (check_museums);
- the takeover guard: the first use of an environment on a computer asks first when the account already holds
  Terraform state for that environment's name (check_not_someone_elses);
- the simulated CollectionSpace (SIMULATED_CSPACE=true): its address, label, image and read-only account;
- the read-only accounts' secrets, one per museum (reader-secret MUSEUM, status).
- ci-role: CI's ECR Public role, with the account's GitHub OIDC provider created or reused.
- the front door (FRONT_DOOR, DOMAIN_NAME): its settings, the certificate's DNS record, and no change of front door
  once deployed (check_front_door); REQUIRE_CLEAN (check_clean).
- the settings in SSM Parameter Store (SETTINGS=ssm; settings push, set, pull, show and delete): pushed once by the
  administrator, then changed one at a time (set) without undoing anyone else's change, brought into the files here
  (pull), read by every other command, never written by the deployer.
- the deploy pipeline: UC Berkeley data only in a UC Berkeley account (a deploy asks; the build needs
  REAL_DATA_ACCOUNT), a deploy from here is break-glass once there is a pipeline, pause and resume set RUNNING for it,
  and the plan build (pipeline-plan) in a checkout, as CodeBuild runs it.
"""
import json
import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "aws.sh"
ACCOUNT = "111122223333"

FAKE_AWS = r"""#!/usr/bin/env bash
arg() {  # arg OPTION ARGS...: the value after OPTION
  local want="$1"; shift
  while [ $# -gt 0 ]; do [ "$1" = "$want" ] && { echo "$2"; return; }; shift; done
}
# SSM Parameter Store: one file per parameter under $FAKE_LOG_DIR/ssm (its name is the path); writes are logged with
# the profile that made them.
SSM="$FAKE_LOG_DIR/ssm"
case "$*" in
  *"ssm describe-parameters"*)
    [ "${FAKE_SSM_FAIL:-}" != describe ] || { echo "ThrottlingException" >&2; exit 254; }
    path="$(arg --parameter-filters "$@" | sed 's/.*Values=//')"
    ls "$SSM$path" 2>/dev/null | sed "s|^|$path/|" | paste -s -d '\t' - ;;
  *"ssm get-parameters"*)
    echo "read as $(arg --profile "$@")" >> "$FAKE_LOG_DIR/ssm-reads"
    first="$(arg --names "$@")"
    case "$(arg --query "$@")" in
      'Parameters[0].Value') [ "${FAKE_SSM_FAIL:-}" != value ] || { echo "ThrottlingException" >&2; exit 254; }
        if [ -f "$SSM$first" ]; then cat "$SSM$first"; echo; else echo None; fi ;;
      'Parameters[0].Version') cat "$FAKE_LOG_DIR/ssm-version$first" 2>/dev/null || echo None ;;
      *) take=false
        for a in "$@"; do
          case "$a" in --names) take=true ;; --*) take=false ;;
            *) [ "$take" = false ] || [ ! -f "$SSM$a" ] || printf '%s\t%s\n' "$a" "$(cat "$SSM$a")" ;; esac
        done ;;
    esac ;;
  *"ssm put-parameter"*)
    name="$(arg --name "$@")"; mkdir -p "$(dirname "$SSM$name")" "$(dirname "$FAKE_LOG_DIR/ssm-version$name")"
    printf '%s' "$(arg --value "$@")" > "$SSM$name"
    echo $(( $(cat "$FAKE_LOG_DIR/ssm-version$name" 2>/dev/null || echo 0) + 1 )) > "$FAKE_LOG_DIR/ssm-version$name"
    echo "put $name as $(arg --profile "$@")" >> "$FAKE_LOG_DIR/ssm-writes" ;;
  *"ssm delete-parameter"*)
    rm -f "$SSM$(arg --name "$@")"; echo "delete $(arg --name "$@") as $(arg --profile "$@")" >> "$FAKE_LOG_DIR/ssm-writes" ;;
  *"ssm add-tags-to-resource"*) echo "tag $(arg --resource-id "$@") $(arg --tags "$@")" >> "$FAKE_LOG_DIR/ssm-writes" ;;
  *"s3 cp"*) echo "${FAKE_STATE_JSON:-}" ;;
esac
case "$*" in
  *"sts get-caller-identity"*) echo "$FAKE_ACCOUNT" ;;
  *"s3api head-bucket"*) exit "${FAKE_BUCKET_RC:-0}" ;;
  # The state bucket's settings: private and versioned unless FAKE_BUCKET_READY=false. Setting them is logged, and fails
  # with FAKE_BUCKET_SETUP_RC, as for a deployer, who may only read them.
  *"s3api get-bucket-versioning"*) [ "${FAKE_BUCKET_READY:-true}" = false ] && echo Suspended || echo Enabled ;;
  *"s3api get-public-access-block"*) printf 'True\tTrue\tTrue\tTrue\n' ;;
  *"s3api create-bucket"*|*"s3api put-public-access-block"*|*"s3api put-bucket-"*)
    echo "$(arg s3api "$@") as $(arg --profile "$@")" >> "$FAKE_LOG_DIR/state-bucket"
    [ "${FAKE_BUCKET_SETUP_RC:-0}" = 0 ] || { echo "An error occurred (AccessDenied)" >&2; exit "$FAKE_BUCKET_SETUP_RC"; } ;;
  *"s3api head-object"*) exit "${FAKE_STATE_RC:-1}" ;;
  *"ecr get-login-password"*) echo token ;;
  *"dynamodb query"*) printf '%s\n' "$@" > "$FAKE_LOG_DIR/dynamodb-query"; echo "${FAKE_UNFINISHED_JOBS:-0}" ;;
  *"secretsmanager describe-secret"*)
    case "$*" in *LastChangedDate*) echo "2026-10-07T12:00:00" ;; *) echo "${FAKE_SECRET_VERSIONS-0}" ;; esac ;;
  *"iam list-open-id-connect-providers"*) echo "${FAKE_OIDC_PROVIDERS:-}" ;;
  *"acm describe-certificate"*)
    case "$*" in *Certificate.Status*) echo "${FAKE_CERT_STATUS:-ISSUED}" ;;
      *SubjectAlternativeNames*) echo "${FAKE_CERT_NAMES-*.example.invalid}" ;;
      *InUseBy*) echo "${FAKE_CERT_IN_USE:-0}" ;;
      *Certificate.DomainName*) echo "${FAKE_CERT_DOMAIN:-bmu-qa.example.invalid}" ;;
      *) printf 'CNAME\t_abc.bmu-qa.example.invalid.\t_xyz.acm-validations.aws.\n' ;; esac ;;
  *"secretsmanager put-secret-value"*)
    printf '%s\n' "$@" | grep -A1 -x -e --secret-id | tail -1 > "$FAKE_LOG_DIR/secret-id"
    cat > "$FAKE_LOG_DIR/secret" ;;
esac
"""

FAKE_TERRAFORM = r"""#!/usr/bin/env bash
out() {  # out NAME VALUE-VARIABLE: an output, or Terraform's error when the state doesn't have it
  if [ -n "${!2+x}" ]; then echo "${!2}"; else echo "Error: Output \"$1\" not found" >&2; exit 1; fi
}
case "$*" in
  *" init "*) ;;
  *"output -raw image_uri"*) echo "repo/bmu-dev:abc1234-20261007000000" ;;
  *"output -raw running"*) echo true ;;
  *"output -raw museums"*) out museums FAKE_MUSEUMS ;;
  *"output -raw cspace_url"*) out cspace_url FAKE_URL ;;
  *"output -raw fakecspace_image_uri"*) out fakecspace_image_uri FAKE_SIM_IMAGE ;;
  *"output -raw fakecspace_repository_url"*) echo "repo/bmu-dev-fakecspace" ;;
  *"output -raw repository_url"*) echo "repo/bmu-dev" ;;
  *"output -raw url"*) echo "https://bmu.example.invalid" ;;
  *"output -raw front_door"*) out front_door FAKE_FRONT_DOOR ;;
  *"output -raw domain_name"*) out domain_name FAKE_DOMAIN ;;
  *"output -raw alb_dns_name"*) echo "bmu-dev-123.us-west-2.elb.amazonaws.com" ;;
  *"output -raw certificate_arn"*) echo "${FAKE_CERT_ARN-arn:aws:acm:us-west-2:111122223333:certificate/abc}" ;;
  *"output -raw role_arn"*) echo "arn:aws:iam::$FAKE_ACCOUNT:role/bmu-ci-ecr-public-pull" ;;
  *"state list"*)
    # FAKE_STATE_LIST: none, as for a root never applied; broken, as for a state that can't be read
    case "${FAKE_STATE_LIST:-}" in
      none) echo "No state file was found!" >&2; exit 1 ;;
      broken) echo "Error: Failed to load state: AccessDenied" >&2; exit 1 ;;
    esac
    echo "${FAKE_CI_STATE:-}" ;;
  *" plan "*|*" apply "*|*" destroy "*)
    printf '%s\n' "$@" > "$FAKE_LOG_DIR/terraform-$(printf '%s\n' "$@" | grep -m1 -x -E 'plan|apply|destroy')-${1#-chdir=deploy/terraform/}"
    [ "$2" != plan ] || echo "PLANNED tenants=$(printf '%s\n' "$@" | sed -n 's/^tenants=//p')" ;;
  *) echo "unexpected: terraform $*" >&2; exit 9 ;;
esac
"""

FAKE_DOCKER = r"""#!/usr/bin/env bash
# docker login reads the token from the pipe; without reading it, aws.sh's pipe could fail with SIGPIPE (141)
[ "$1" != login ] || cat > /dev/null
[ "$1" = info ] || echo "DOCKER $*"
"""

FAKE_CURL = r"""#!/usr/bin/env bash
case "$*" in *checkip*) echo 198.51.100.9 ;; *) echo 200 ;; esac
"""

CONF = """AWS_PROFILE=bmu-test
AWS_REGION=us-west-2
BMU_ENV_NAME=dev
{museums}
ENV_LABEL="test"
ALWAYS_RUN_TIME=false
"""
QA = "https://pahma.qa.collectionspace.org"
BAMPFA = "https://bampfa.qa.collectionspace.org"


@pytest.fixture
def tree(tmp_path):
    """A copy of deploy/aws.sh in its own tree, with stand-in aws and terraform first on the PATH."""
    (tmp_path / "deploy" / "environments").mkdir(parents=True)
    shutil.copy(SCRIPT, tmp_path / "deploy" / "aws.sh")
    (tmp_path / "backend" / "bmu" / "tenants").mkdir(parents=True)  # each museum needs its configuration
    for museum in ("pahma", "bampfa"):  # bampfa: a test-only museum
        (tmp_path / "backend" / "bmu" / "tenants" / f"{museum}.yaml").write_text("")
    (tmp_path / "log").mkdir()
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name, body in (("aws", FAKE_AWS), ("terraform", FAKE_TERRAFORM), ("docker", FAKE_DOCKER), ("curl", FAKE_CURL)):
        (bin_ / name).write_text(body)
        (bin_ / name).chmod(stat.S_IRWXU)
    return tmp_path


def write_env(tree, url=QA, account=ACCOUNT, local_extra="", museums=None):
    """museums: a CSPACE_TENANTS value; without it, the one-museum form TENANT=pahma on CSPACE_URL=url."""
    envs = tree / "deploy" / "environments"
    (envs / "t.conf").write_text(CONF.format(museums=f'CSPACE_TENANTS="{museums}"' if museums else f"CSPACE_URL={url}\nTENANT=pahma"))
    local = 'ALLOWED_CIDRS="203.0.113.7/32"\n' + (f'ACCOUNT_ID="{account}"\n' if account else "") + local_extra
    (envs / "t.local.conf").write_text(local)
    return envs / "t.local.conf"


def run(tree, *args, answers="", confirm=True, extra_env=None, **fake):
    # A deploy with a real CollectionSpace first asks for the account's number (UC Berkeley data only in UC Berkeley
    # accounts, BP7): answered here unless confirm=False. With the simulator nothing is asked, and the line is left unread.
    if args and args[0] == "deploy" and confirm:
        answers = f"{ACCOUNT}\n{answers}"
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("FAKE_", "AWS_", "BMU_AWS", "CODEBUILD_", "PIPELINE_", "PLAN_ID"))}
    env.update(extra_env or {})
    env["PATH"] = f"{tree / 'bin'}{os.pathsep}{env['PATH']}"
    env["FAKE_ACCOUNT"] = ACCOUNT
    env["FAKE_LOG_DIR"] = str(tree / "log")
    env.update({f"FAKE_{k.upper()}": str(v) for k, v in fake.items()})
    return subprocess.run(["bash", str(tree / "deploy" / "aws.sh"), "--env", "t", *args], input=answers,
                          capture_output=True, text=True, env=env, timeout=30)


def test_the_script_is_executable():
    """./bmu runs deploy/aws.sh directly, so it must keep its executable bit in git (lost once, in PR #78)."""
    assert os.access(SCRIPT, os.X_OK), "chmod +x deploy/aws.sh && git update-index --chmod=+x deploy/aws.sh"


# ---- the museums and the museum check ---------------------------------------------------------------------------------

def tf_tenants(tree, name="plan-app"):
    """The tenants map passed to the last stand-in terraform plan, apply or destroy, as a dict."""
    return json.loads(tf_args(tree, name)["tenants"].replace('"=', '":'))


def test_one_museum_from_tenant_and_cspace_url(tree):
    write_env(tree, url=QA + "/")  # a trailing slash is the same server
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert f'PLANNED tenants={{"pahma"="{QA}"}}' in r.stdout


def test_several_museums_from_cspace_tenants(tree):
    write_env(tree, museums=f"pahma={QA}/  bampfa={BAMPFA}")
    r = run(tree, "plan", museums=f"pahma={QA} bampfa={BAMPFA}")
    assert r.returncode == 0, r.stderr
    assert tf_tenants(tree) == {"pahma": QA, "bampfa": BAMPFA}
    assert "Adding" not in r.stdout


@pytest.mark.parametrize("museums, message", [
    (f"pahma={QA} pahma={QA}", "lists pahma twice"),
    (f"pahma{QA}", "isn't museum=server"),
    (f"PAHMA={QA}", "isn't museum=server"),
    ("pahma=https://pahma.qa.collectionspace.org/cspace-services", "must be an address alone"),
    ("pahma=https://pahma.qa.collectionspace.org{x}", "must be an address alone"),  # nothing that isn't a host name
    (f"cinefiles={QA}", "no configuration for the museum 'cinefiles'"),
])
def test_bad_museum_lists_are_refused(tree, museums, message):
    write_env(tree, museums=museums)
    r = run(tree, "plan")
    assert r.returncode == 1 and message in r.stderr, r.stderr
    assert not (tree / "log" / "terraform-plan-app").exists()


def test_cspace_tenants_with_tenant_or_cspace_url_is_refused(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=f"CSPACE_URL={QA}\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "not both" in r.stderr


def test_a_museums_new_server_is_refused_before_terraform_changes_anything(tree):
    write_env(tree, museums="pahma=https://other.collectionspace.org")
    for command in ("plan", "pause", "resume"):
        r = run(tree, command, museums=f"pahma={QA}")
        assert r.returncode == 1, command
        assert "Stopped; nothing was changed" in r.stderr
        assert f"was deployed with pahma on {QA}" in r.stderr and "now say https://other.collectionspace.org" in r.stderr
        assert "PLANNED" not in r.stdout and not (tree / "log" / "terraform-apply-app").exists()


def test_a_deploy_to_a_new_server_stops_before_building_the_image(tree):
    write_env(tree, url="https://other.collectionspace.org")
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 1
    assert "Stopped; nothing was changed" in r.stderr
    assert "DOCKER" not in r.stdout and "Image repository" not in r.stdout


def test_a_museum_can_be_added(tree):
    write_env(tree, museums=f"pahma={QA} bampfa={BAMPFA}")
    r = run(tree, "resume", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert f"Adding the museum bampfa ({BAMPFA})" in r.stdout
    assert tf_tenants(tree, "apply-app") == {"pahma": QA, "bampfa": BAMPFA}


def test_removing_a_museum_without_unfinished_jobs_needs_its_name_typed(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "resume", answers="pahma\n", museums=f"pahma={QA} bampfa={BAMPFA}")
    assert r.returncode == 1 and "Stopped; nothing was changed" in r.stderr
    assert not (tree / "log" / "terraform-apply-app").exists()
    r = run(tree, "resume", answers="bampfa\n", museums=f"pahma={QA} bampfa={BAMPFA}")
    assert r.returncode == 0, r.stderr
    assert "bampfa is no longer in the settings" in r.stdout and "unreadable" in r.stdout
    assert tf_tenants(tree, "apply-app") == {"pahma": QA}
    query = (tree / "log" / "dynamodb-query").read_text().splitlines()
    assert query[query.index("--table-name") + 1] == "bmu-dev-jobs" and query[query.index("--index-name") + 1] == "tenant"
    values = json.loads(query[query.index("--expression-attribute-values") + 1])
    assert values == {":t": {"S": "bampfa"}, ":meta": {"S": "META"}, ":done": {"S": "Completed"}}
    names = json.loads(query[query.index("--expression-attribute-names") + 1])
    assert names == {"#t": "tenant", "#k": "SK", "#s": "status"}
    assert query[query.index("--key-condition-expression") + 1] == "#t = :t"
    assert query[query.index("--filter-expression") + 1] == "#k = :meta AND #s <> :done"  # jobs, not their rows
    assert query[query.index("--select") + 1] == "COUNT" and query[query.index("--query") + 1] == "Count"


def test_plan_shows_a_removal_without_asking(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "plan", museums=f"pahma={QA} bampfa={BAMPFA}")
    assert r.returncode == 0, r.stderr
    assert "bampfa is no longer in the settings" in r.stdout and "PLANNED" in r.stdout


def test_a_museum_with_unfinished_jobs_is_never_removed(tree):
    write_env(tree, museums=f"pahma={QA}")
    for command in ("plan", "resume"):
        r = run(tree, command, answers="bampfa\n", museums=f"pahma={QA} bampfa={BAMPFA}", unfinished_jobs=2)
        assert r.returncode == 1, command
        assert "it has 2 unfinished job(s)" in r.stderr and "Stopped; nothing was changed" in r.stderr
        assert "PLANNED" not in r.stdout and not (tree / "log" / "terraform-apply-app").exists()


def test_a_museum_is_never_removed_where_data_is_protected(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra="PROTECT_DATA=true\n")
    r = run(tree, "resume", answers="bampfa\n", museums=f"pahma={QA} bampfa={BAMPFA}")
    assert r.returncode == 1 and "protects its data" in r.stderr
    assert not (tree / "log" / "dynamodb-query").exists()


def test_an_environment_deployed_before_museums_were_listed_is_refused(tree):
    """No migration (a prototype): its single staging key and secret would be replaced. Destroy, then deploy."""
    write_env(tree)
    for command in ("deploy", "plan", "resume"):
        r = run(tree, command, url=QA)  # the state has the old cspace_url output and no museums
        assert r.returncode == 1, command
        assert "deployed before environments listed their museums" in r.stderr and "./bmu aws destroy" in r.stderr
        assert "DOCKER" not in r.stdout and "PLANNED" not in r.stdout and not (tree / "log" / "terraform-apply-app").exists()


def test_a_first_deploy_checks_nothing(tree):
    write_env(tree, museums=f"pahma={QA} bampfa={BAMPFA}")
    r = run(tree, "deploy")  # the state has no museums output yet
    assert r.returncode == 0, r.stderr
    assert "Adding" not in r.stdout and tf_tenants(tree, "apply-app") == {"pahma": QA, "bampfa": BAMPFA}
    assert f"  pahma: {QA}" in r.stdout and f"  bampfa: {BAMPFA}" in r.stdout  # where jobs create real records


# ---- the state bucket and the environment's name (PA2) ----------------------------------------------------------------

def test_a_ready_state_bucket_is_only_read(tree):
    """Each environment's deployer may change only its own state: the shared bucket's settings are read, never set."""
    write_env(tree)
    r = run(tree, "resume", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert not (tree / "log" / "state-bucket").exists() and "Setting up the Terraform state bucket" not in r.stdout


def test_a_state_bucket_that_isnt_ready_is_set_up_by_whoever_may(tree):
    write_env(tree)
    r = run(tree, "resume", museums=f"pahma={QA}", bucket_ready="false")  # as an administrator, or personal-dev's profile
    assert r.returncode == 0, r.stderr
    assert (tree / "log" / "state-bucket").read_text().split("\n")[:3] == [
        "put-public-access-block as bmu-test", "put-bucket-versioning as bmu-test", "put-bucket-tagging as bmu-test"]


@pytest.mark.parametrize("ready, bucket_rc", [("false", 0), ("true", 1)])  # not set up; not made at all
def test_a_deployer_that_cant_set_up_the_state_bucket_is_sent_to_an_administrator(tree, ready, bucket_rc):
    write_env(tree)
    r = run(tree, "resume", museums=f"pahma={QA}", bucket_ready=ready, bucket_rc=bucket_rc, bucket_setup_rc=254)
    assert r.returncode == 1
    assert "An administrator of the" in r.stderr and "ADMIN_PROFILE" in r.stderr, r.stderr
    assert not (tree / "log" / "terraform-apply-app").exists()


@pytest.mark.parametrize("name", ["qa-x", "tfstate", "Prod", "p"])
def test_an_environment_name_that_could_reach_another_environments_resources_is_refused(tree, name):
    write_env(tree)
    conf = tree / "deploy" / "environments" / "t.conf"
    conf.write_text(conf.read_text().replace("BMU_ENV_NAME=dev", f"BMU_ENV_NAME={name}"))
    r = run(tree, "plan")
    assert r.returncode == 1 and "BMU_ENV_NAME must be 2 to 16 lowercase letters or digits" in r.stderr, r.stderr


def test_the_roles_boundary_is_passed_to_terraform(tree):
    write_env(tree)
    conf = tree / "deploy" / "environments" / "t.conf"
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["role_boundary"] == "false"  # personal-dev: its administrator deploys it
    conf.write_text(conf.read_text() + "ROLE_BOUNDARY=true\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["role_boundary"] == "true"


@pytest.mark.parametrize("line", ["REHEARSAL=true"])
def test_an_environment_deployed_with_the_deployer_policy_needs_its_roles_boundary(tree, line):
    """That policy changes bmu-<env>-* roles only with their permissions boundary (PA2): without it, the first deploy
    would fail with AccessDenied part way, so it stops first."""
    write_env(tree)
    conf = tree / "deploy" / "environments" / "t.conf"
    conf.write_text(conf.read_text() + line + "\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "add ROLE_BOUNDARY=true to" in r.stderr, r.stderr


def test_the_roles_boundary_goes_only_in_the_committed_file(tree):
    write_env(tree, local_extra="ROLE_BOUNDARY=false\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "ROLE_BOUNDARY go only in" in r.stderr, r.stderr


# ---- the takeover guard ---------------------------------------------------------------------------------------------

def test_first_use_with_no_state_in_the_account_asks_only_for_the_account(tree):
    local = write_env(tree, account=None)
    r = run(tree, "plan", answers="y\n", bucket_rc=1)  # no state bucket: nothing deployed, stops there
    assert r.returncode == 0, r.stderr
    assert "already has a BMU environment" not in r.stdout
    assert f'ACCOUNT_ID="{ACCOUNT}"' in local.read_text()


def test_first_use_where_the_name_is_taken_stops_unless_it_is_yours(tree):
    local = write_env(tree, account=None)
    r = run(tree, "plan", answers="y\nn\n", state_rc=0)
    assert r.returncode == 1
    assert "already has a BMU environment named 'dev'" in r.stdout
    assert "BMU_ENV_NAME" in r.stdout
    assert "Stopped; nothing was changed" in r.stderr
    assert "ACCOUNT_ID" not in local.read_text()  # asked again next time


def test_first_use_where_the_name_is_yours_carries_on(tree):
    local = write_env(tree, account=None)
    r = run(tree, "plan", answers="y\ny\n", state_rc=0, bucket_rc=1)
    assert r.returncode == 0, r.stderr
    assert "already has a BMU environment named 'dev'" in r.stdout
    assert f'ACCOUNT_ID="{ACCOUNT}"' in local.read_text()


def test_a_known_account_is_never_asked_again(tree):
    write_env(tree)
    r = run(tree, "plan", state_rc=0, museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "already has a BMU environment" not in r.stdout


# ---- the simulated CollectionSpace ----------------------------------------------------------------------------------

SIM_URL = "http://fakecspace.bmu-dev.internal:8180"  # local.fakecspace_url in deploy/terraform/app/fakecspace.tf


def tf_args(tree, name):
    """The arguments of the last stand-in terraform plan, apply or destroy, e.g. tf_args(tree, "apply-app")."""
    lines = (tree / "log" / f"terraform-{name}").read_text().splitlines()
    return {k: v for k, _, v in (a.partition("=") for a in lines if "=" in a and not a.startswith("-"))}


def test_the_simulators_address_is_the_one_terraform_gives_it():
    fakecspace_tf = (SCRIPT.parent / "terraform" / "app" / "fakecspace.tf").read_text()
    variables_tf = (SCRIPT.parent / "terraform" / "app" / "variables.tf").read_text()
    assert 'fakecspace_url = "http://fakecspace.${local.name}.internal:8180"' in fakecspace_tf
    assert 'name        = "${local.name}.internal"' in fakecspace_tf and 'name  = "fakecspace"' in fakecspace_tf
    assert '"http://fakecspace.bmu-${var.env_name}.internal:8180"' in variables_tf
    assert 'sim_url() { echo "http://fakecspace.$NAME.internal:8180"; }' in SCRIPT.read_text()


def test_with_the_simulator_the_bmu_uses_it_and_says_so(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\n")  # CSPACE_URL in the settings is ignored
    r = run(tree, "plan", museums=f"pahma={SIM_URL}", sim_image="repo/bmu-dev-fakecspace:abc")
    assert r.returncode == 0, r.stderr
    args = tf_args(tree, "plan-app")
    assert tf_tenants(tree) == {"pahma": SIM_URL} and args["simulated_cspace"] == "true"
    assert args["fakecspace_image_uri"] == "repo/bmu-dev-fakecspace:abc"
    assert args["env_label"] == "AWS · t · simulated CollectionSpace"


def test_a_label_set_in_the_local_settings_is_kept_with_the_simulator(tree):
    write_env(tree, local_extra='SIMULATED_CSPACE=true\nENV_LABEL="My sandbox"\n')
    r = run(tree, "plan", museums=f"pahma={SIM_URL}", sim_image="x:1")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["env_label"] == "My sandbox"


def test_without_the_simulator_nothing_changes(tree):
    write_env(tree)
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    args = tf_args(tree, "plan-app")
    assert args["simulated_cspace"] == "false" and args["fakecspace_image_uri"] == "" and args["env_label"] == "test"


def test_turning_the_simulator_on_in_a_deployed_environment_is_a_change_of_server(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 1
    assert f"now say {SIM_URL}" in r.stderr and "Stopped; nothing was changed" in r.stderr


def test_the_simulator_serves_pahma_alone_whatever_the_museums_in_the_settings(tree):
    write_env(tree, museums=f"pahma={QA} bampfa={BAMPFA}", local_extra="SIMULATED_CSPACE=true\n")
    r = run(tree, "plan", museums=f"pahma={SIM_URL}", sim_image="x:1")
    assert r.returncode == 0, r.stderr
    assert tf_tenants(tree) == {"pahma": SIM_URL}


def test_the_simulator_is_refused_where_data_is_protected(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\nPROTECT_DATA=true\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "can't be used with PROTECT_DATA=true" in r.stderr


def test_simulated_cspace_must_be_true_or_false(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=yes\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "SIMULATED_CSPACE must be true or false" in r.stderr


def test_a_deploy_with_the_simulator_builds_its_image_and_sets_the_read_only_account_once(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\n")
    r = run(tree, "deploy", bucket_rc=0)  # a first deploy: no outputs yet
    assert r.returncode == 0, r.stderr
    builds = [line for line in r.stdout.splitlines() if line.startswith("DOCKER build")]
    assert len(builds) == 2 and "-f deploy/Dockerfile" in builds[0] and "-f deploy/fakecspace.Dockerfile" in builds[1]
    assert tf_args(tree, "apply-registry")["simulated_cspace"] == "true"
    args = tf_args(tree, "apply-app")
    assert args["fakecspace_image_uri"].startswith("repo/bmu-dev-fakecspace:nogit-")
    assert tf_tenants(tree, "apply-app") == {"pahma": SIM_URL} and args["simulated_cspace"] == "true"
    assert (tree / "log" / "secret").read_text() == '{"username":"bmureader","password":"bmureader"}'
    assert (tree / "log" / "secret-id").read_text() == "bmu-dev/cspace-reader/pahma\n"
    assert "simulated CollectionSpace" in r.stdout and "real records" not in r.stdout


def test_a_later_deploy_with_the_simulator_leaves_the_read_only_account_alone(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\n")
    r = run(tree, "deploy", museums=f"pahma={SIM_URL}", sim_image="x:1", secret_versions=1)
    assert r.returncode == 0, r.stderr
    assert not (tree / "log" / "secret").exists()


def test_a_deploy_without_the_simulator_builds_one_image_and_leaves_the_secret_alone(tree):
    write_env(tree)
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert [line for line in r.stdout.splitlines() if line.startswith("DOCKER build")] == [
        next(line for line in r.stdout.splitlines() if "-f deploy/Dockerfile" in line)]
    assert tf_args(tree, "apply-registry")["simulated_cspace"] == "false"
    assert not (tree / "log" / "secret").exists()
    assert "real records" in r.stdout


def test_the_reader_secret_command_is_refused_with_the_simulator(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\n")
    r = run(tree, "reader-secret")
    assert r.returncode == 1 and "simulated CollectionSpace" in r.stderr


# ---- the read-only accounts' secrets, one per museum ----------------------------------------------------------------

def test_reader_secret_with_one_museum_needs_no_name(tree):
    write_env(tree)
    r = run(tree, "reader-secret", answers="reader\nsecret-value\nsecret-value\n")
    assert r.returncode == 0, r.stderr
    assert (tree / "log" / "secret-id").read_text() == "bmu-dev/cspace-reader/pahma\n"
    assert "secret-value" not in r.stdout + r.stderr  # never shown


def test_reader_secret_with_several_museums_asks_which(tree):
    write_env(tree, museums=f"pahma={QA} bampfa={BAMPFA}")
    r = run(tree, "reader-secret")
    assert r.returncode == 1 and "one of: pahma bampfa" in r.stderr
    r = run(tree, "reader-secret", "cinefiles")
    assert r.returncode == 1 and "doesn't serve a museum 'cinefiles'" in r.stderr
    r = run(tree, "reader-secret", "bampfa", answers="reader\nsecret-value\nsecret-value\n")
    assert r.returncode == 0, r.stderr
    assert (tree / "log" / "secret-id").read_text() == "bmu-dev/cspace-reader/bampfa\n"
    assert f"bampfa's read-only CollectionSpace account on {BAMPFA}" in r.stdout


def test_status_lists_each_deployed_museum_and_its_read_only_account(tree):
    write_env(tree, museums=f"pahma={QA} bampfa={BAMPFA}")
    r = run(tree, "status", museums=f"bampfa={BAMPFA} pahma={QA}", secret_versions=0)  # Terraform's order: by name
    assert r.returncode == 0, r.stderr
    assert f"  pahma: {QA}" in r.stdout and f"  bampfa: {BAMPFA}" in r.stdout
    assert "NOT SET (./bmu aws reader-secret bampfa)" in r.stdout and "plan shows the change" not in r.stdout
    r = run(tree, "status", museums=f"pahma={QA}", secret_versions=1)
    assert "set, last changed 2026-10-07" in r.stdout and "  bampfa:" not in r.stdout  # what is deployed, not the settings
    assert "./bmu aws plan shows the change" in r.stdout


# ---- review 29 October 2026, section 5 -------------------------------------------------------------------------------

def test_a_real_collectionspace_must_be_https(tree):
    write_env(tree, museums="pahma=http://pahma.qa.collectionspace.org")
    r = run(tree, "plan")
    assert r.returncode == 1 and "must be https://" in r.stderr, r.stderr
    assert not (tree / "log" / "terraform-plan-app").exists()


def test_an_environment_whose_data_is_protected_is_never_destroyed(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra="PROTECT_DATA=true\n")
    r = run(tree, "destroy", answers="t\n")
    assert r.returncode == 1 and "can't be destroyed" in r.stderr, r.stderr
    assert not (tree / "log" / "terraform-destroy-app").exists()


@pytest.mark.parametrize("extra, waf", [("", "false"), ("PROTECT_DATA=true\n", "true"),
                                        ("PROTECT_DATA=true\nWAF_ENABLED=false\n", "false"), ("WAF_ENABLED=true\n", "true")])
def test_with_alb_the_waf_comes_with_protected_data_unless_the_settings_say_otherwise(tree, extra, waf):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + extra)
    r = run(tree, "plan", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["waf_enabled"] == waf


def test_a_cloudfront_environment_has_no_waf(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra="PROTECT_DATA=true\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["waf_enabled"] == "false"
    write_env(tree, museums=f"pahma={QA}", local_extra="WAF_ENABLED=true\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 1 and "WAF_ENABLED=true needs FRONT_DOOR=alb" in r.stderr


def test_https_to_the_load_balancer_needs_both_settings(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra="ORIGIN_DOMAIN=bmu-dev-origin.example.berkeley.edu\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "ORIGIN_DOMAIN and ORIGIN_CERTIFICATE_ARN together" in r.stderr
    arn = "arn:aws:acm:us-west-2:111122223333:certificate/abc"
    write_env(tree, museums=f"pahma={QA}", local_extra=f"ORIGIN_DOMAIN=bmu-dev-origin.example.berkeley.edu\nORIGIN_CERTIFICATE_ARN={arn}\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    args = tf_args(tree, "plan-app")
    assert args["origin_domain"] == "bmu-dev-origin.example.berkeley.edu" and args["origin_certificate_arn"] == arn


# ---- ci-role: the role CI assumes to sign in to ECR Public (deploy/terraform/ci) -----------------------------------
def test_ci_role_creates_the_oidc_provider_when_the_account_has_none_and_prints_the_variable_command(tree):
    write_env(tree)
    r = run(tree, "ci-role")
    assert r.returncode == 0, r.stderr
    apply = (tree / "log" / "terraform-apply-ci").read_text().splitlines()
    assert f"account_id={ACCOUNT}" in "\n".join(apply) and "-var=create_oidc_provider=true" in apply
    assert "gh variable set ECR_PUBLIC_ROLE_ARN --repo ets-berkeley-edu/cspace-bulk-media-uploader" in r.stdout
    assert f"arn:aws:iam::{ACCOUNT}:role/bmu-ci-ecr-public-pull" in r.stdout


def test_ci_role_uses_an_oidc_provider_the_account_already_has(tree):
    write_env(tree)
    existing = f"arn:aws:iam::{ACCOUNT}:oidc-provider/token.actions.githubusercontent.com"
    r = run(tree, "ci-role", oidc_providers=existing)
    assert r.returncode == 0, r.stderr
    assert "-var=create_oidc_provider=false" in (tree / "log" / "terraform-apply-ci").read_text().splitlines()
    assert "already has GitHub's OIDC provider" in r.stdout


def test_ci_role_keeps_an_oidc_provider_its_own_state_created(tree):
    write_env(tree)
    existing = f"arn:aws:iam::{ACCOUNT}:oidc-provider/token.actions.githubusercontent.com"
    r = run(tree, "ci-role", oidc_providers=existing, ci_state="aws_iam_openid_connect_provider.github[0]")
    assert r.returncode == 0, r.stderr
    assert "-var=create_oidc_provider=true" in (tree / "log" / "terraform-apply-ci").read_text().splitlines()


@pytest.mark.parametrize("providers, create", [("", "true"), (f"arn:aws:iam::{ACCOUNT}:oidc-provider/token.actions.githubusercontent.com", "false")])
def test_a_root_never_applied_has_no_state_yet_and_holds_no_provider(tree, providers, create):
    """terraform state list fails with "No state file was found!" before a root's first apply (checklist section 32,
    step 4): the root holds nothing, so it makes the provider only where the account has none."""
    write_env(tree)
    r = run(tree, "ci-role", oidc_providers=providers, state_list="none")
    assert r.returncode == 0, r.stderr
    assert f"-var=create_oidc_provider={create}" in (tree / "log" / "terraform-apply-ci").read_text().splitlines()


def test_a_state_that_cant_be_read_stops_before_anything_is_planned(tree):
    write_env(tree)
    r = run(tree, "ci-role", state_list="broken")
    assert r.returncode == 1
    assert "Couldn't read ci's Terraform state" in r.stderr
    assert not (tree / "log" / "terraform-apply-ci").exists()


# ---- the front door (FRONT_DOOR, DOMAIN_NAME) and REQUIRE_CLEAN -------------------------------------------------------

ALB = ('FRONT_DOOR=alb\nVPC_ID=vpc-00000000000000001\nAPP_SUBNET_IDS="subnet-0000000000000000a,subnet-0000000000000000b"\n'
       'LB_SUBNET_IDS="subnet-0000000000000000c,subnet-0000000000000000d"\nDOMAIN_NAME=bmu-qa.example.invalid\n')


def test_by_default_the_front_door_is_cloudfront_with_no_domain(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    args = tf_args(tree, "apply-app")
    assert args["front_door"] == "cloudfront" and args["domain_name"] == "" and args["certificate_arn"] == ""
    assert tf_args(tree, "apply-registry")["domain_name"] == ""
    assert "15-25 minutes (CloudFront)" in r.stdout and "DNS:" not in r.stdout


def test_alb_passes_the_domain_and_the_registrys_certificate(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB)
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "apply-registry")["domain_name"] == "bmu-qa.example.invalid"
    args = tf_args(tree, "apply-app")
    assert args["front_door"] == "alb" and args["domain_name"] == "bmu-qa.example.invalid"
    assert args["certificate_arn"] == f"arn:aws:acm:us-west-2:{ACCOUNT}:certificate/abc"
    assert args["lb_subnet_ids"] == '["subnet-0000000000000000c","subnet-0000000000000000d"]'
    assert args["waf_managed_rules"] == "count"
    assert "DNS: bmu-qa.example.invalid must point at the load balancer bmu-dev-123.us-west-2.elb.amazonaws.com" in r.stdout


def test_while_the_certificate_isnt_issued_deploy_prints_its_record_and_stops_before_the_app(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB)
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb", cert_status="PENDING_VALIDATION")
    assert r.returncode == 1, r.stdout
    assert "The certificate for bmu-qa.example.invalid is PENDING_VALIDATION" in r.stdout
    assert "_abc.bmu-qa.example.invalid." in r.stdout and "_xyz.acm-validations.aws." in r.stdout
    assert "once the record is in DNS and the certificate is ISSUED" in r.stderr
    assert "DOCKER build" not in r.stdout and not (tree / "log" / "terraform-apply-app").exists()


@pytest.mark.parametrize("drop, message", [("VPC_ID", "needs VPC_ID and LB_SUBNET_IDS"), ("LB_SUBNET_IDS", "needs VPC_ID and LB_SUBNET_IDS"),
                                           ("DOMAIN_NAME", "needs DOMAIN_NAME")])
def test_alb_needs_an_existing_vpcs_public_subnets_and_a_domain(tree, drop, message):
    extra = "".join(line + "\n" for line in ALB.splitlines() if not line.startswith(drop + "="))
    if drop == "VPC_ID":
        extra = "".join(line + "\n" for line in extra.splitlines() if not line.startswith(("APP_SUBNET_IDS=", "LB_SUBNET_IDS=")))
    write_env(tree, museums=f"pahma={QA}", local_extra=extra)
    r = run(tree, "plan", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 1 and message in r.stderr, r.stderr


def test_the_domain_goes_only_in_the_local_settings(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB)
    conf = tree / "deploy" / "environments" / "t.conf"
    conf.write_text(conf.read_text() + "DOMAIN_NAME=bmu-qa.example.invalid\n")
    r = run(tree, "plan", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 1 and "not in" in r.stderr and "DOMAIN_NAME" in r.stderr


def test_a_domain_or_an_origin_domain_belongs_to_one_front_door(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra="DOMAIN_NAME=bmu-qa.example.invalid\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 1 and "DOMAIN_NAME is for FRONT_DOOR=alb" in r.stderr
    arn = "arn:aws:acm:us-west-2:111122223333:certificate/abc"
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"ORIGIN_DOMAIN=bmu-dev-origin.example.invalid\nORIGIN_CERTIFICATE_ARN={arn}\n")
    r = run(tree, "plan", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 1 and "are for FRONT_DOOR=cloudfront" in r.stderr


# Operations' certificate already in ACM (CERTIFICATE_ARN, as Serena's D310), in place of the one ../registry requests.
OPS_CERT = f"arn:aws:acm:us-west-2:{ACCOUNT}:certificate/0a1b2c3d-0000-4000-8000-000000000000"


def test_with_operations_certificate_the_registry_requests_none_and_the_load_balancer_takes_it(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb", cert_arn="")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "apply-registry")["domain_name"] == ""
    assert tf_args(tree, "apply-app")["certificate_arn"] == OPS_CERT
    assert "Operations adds this record" not in r.stdout


# The old name: Operations' certificate may come with a new DOMAIN_NAME, and the BMU's own is kept under its own name.
@pytest.mark.parametrize("in_use, registry_domain, note", [("1", "bmu-old.example.invalid", True), ("0", "", False)])
def test_the_bmus_own_certificate_is_deleted_only_once_the_load_balancer_no_longer_uses_it(tree, in_use, registry_domain,
                                                                                            note):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb", cert_in_use=in_use,
            cert_domain="bmu-old.example.invalid")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "apply-registry")["domain_name"] == registry_domain
    assert tf_args(tree, "apply-app")["certificate_arn"] == OPS_CERT  # the listener always moves at once
    assert ("next deploy deletes the BMU's own" in r.stderr) is note


@pytest.mark.parametrize("names, covers", [
    ("bmu-qa.example.invalid", True),
    ("*.example.invalid", True),
    ("other.example.invalid\t*.example.invalid", True),
    ("*.invalid", False),  # a wildcard covers one label only
    ("*.other.example.net", False),
    ("example.invalid", False),
    ("", False),
])
def test_operations_certificate_must_name_the_domain(tree, names, covers):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb", cert_arn="", cert_names=names)
    assert (r.returncode == 0) is covers, r.stderr
    if not covers:
        assert "not bmu-qa.example.invalid" in r.stderr and not (tree / "log" / "terraform-apply-app").exists()


def test_a_wildcard_name_is_never_expanded_as_a_file_name(tree):
    (tree / "x.invalid").write_text("")  # deploy runs in the tree, where *.invalid would match this file
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb", cert_arn="", cert_names="*.invalid")
    assert r.returncode == 1 and "for *.invalid, not" in r.stderr


@pytest.mark.parametrize("status", ["PENDING_VALIDATION", "EXPIRED"])
def test_operations_certificate_not_issued_stops_the_deploy_before_the_app(tree, status):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "deploy", museums=f"pahma={QA}", front_door="alb", cert_arn="", cert_status=status)
    assert r.returncode == 1 and f"is {status}, not ISSUED" in r.stderr
    assert "DOCKER build" not in r.stdout and not (tree / "log" / "terraform-apply-app").exists()


@pytest.mark.parametrize("arn, message", [
    ("bmu-qa.example.invalid", "must be a certificate's ARN"),
    (OPS_CERT.replace("us-west-2", "us-east-1"), "only one in us-west-2"),
    (OPS_CERT.replace(ACCOUNT, "999988887777"), "another account"),
])
def test_certificate_arn_is_a_certificate_in_the_environments_region_and_account(tree, arn, message):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB + f"CERTIFICATE_ARN={arn}\n")
    r = run(tree, "plan", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 1 and message in r.stderr, r.stderr


def test_certificate_arn_goes_only_in_the_local_settings_and_only_with_alb(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB)
    conf = tree / "deploy" / "environments" / "t.conf"
    conf.write_text(conf.read_text() + f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "plan", museums=f"pahma={QA}", front_door="alb")
    assert r.returncode == 1 and "CERTIFICATE_ARN in" in r.stderr and "not in" in r.stderr
    write_env(tree, museums=f"pahma={QA}", local_extra=f"CERTIFICATE_ARN={OPS_CERT}\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 1 and "CERTIFICATE_ARN is for FRONT_DOOR=alb" in r.stderr


@pytest.mark.parametrize("deployed, now", [(None, "alb"), ("cloudfront", "alb"), ("alb", "cloudfront")])
def test_a_deployed_environments_front_door_never_changes(tree, deployed, now):
    """None: deployed before FRONT_DOOR existed, so behind CloudFront."""
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB if now == "alb" else "")
    fake = {"museums": f"pahma={QA}"} | ({"front_door": deployed} if deployed else {})
    for cmd in ("plan", "deploy", "pause", "destroy"):
        r = run(tree, cmd, answers="t\n", **fake)
        assert r.returncode == 1 and f"deployed with FRONT_DOOR={deployed or 'cloudfront'}" in r.stderr, (cmd, r.stderr)
    assert not list((tree / "log").glob("terraform-*-app")), "nothing was planned, applied or destroyed"
    assert "DOCKER build" not in r.stdout


def test_status_shows_the_front_door(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=ALB)
    r = run(tree, "status", museums=f"pahma={QA}", front_door="alb", domain="bmu-qa.example.invalid")
    assert r.returncode == 0, r.stderr
    assert "Front door: the load balancer bmu-dev-123.us-west-2.elb.amazonaws.com, on bmu-qa.example.invalid" in r.stdout


def git(tree, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=tree, check=True,
                   capture_output=True, text=True)


@pytest.fixture
def clean_checkout(tree, tmp_path_factory):
    """tree as a git checkout of main, with an origin (a bare repository) at the same commit."""
    origin = tmp_path_factory.mktemp("origin")
    git(origin, "init", "--bare", "-b", "main")
    (tree / ".gitignore").write_text("log/\nbin/\n*.local.conf\n")
    git(tree, "init", "-b", "main")
    git(tree, "remote", "add", "origin", str(origin))
    return tree


def commit_and_push(tree):
    git(tree, "add", "-A")
    git(tree, "commit", "-m", "c")
    git(tree, "push", "-q", "origin", "main")


def test_require_clean_deploys_from_a_clean_checkout_on_main(clean_checkout):
    tree = clean_checkout
    write_env(tree, museums=f"pahma={QA}", local_extra="REQUIRE_CLEAN=true\n")
    commit_and_push(tree)
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "-dirty" not in tf_args(tree, "apply-app")["image_uri"]


def test_require_clean_refuses_changes_or_untracked_files(clean_checkout):
    tree = clean_checkout
    write_env(tree, museums=f"pahma={QA}", local_extra="REQUIRE_CLEAN=true\n")
    commit_and_push(tree)
    (tree / "medium.jpg").write_text("x")
    for cmd in ("deploy", "pause"):
        r = run(tree, cmd, museums=f"pahma={QA}")
        assert r.returncode == 1 and "only from a clean checkout" in r.stderr, (cmd, r.stderr)
    assert "DOCKER build" not in r.stdout and not list((tree / "log").glob("terraform-apply-*"))


def test_require_clean_refuses_a_head_that_isnt_on_origin_main(clean_checkout):
    tree = clean_checkout
    write_env(tree, museums=f"pahma={QA}", local_extra="REQUIRE_CLEAN=true\n")
    commit_and_push(tree)
    (tree / "change.txt").write_text("x")
    git(tree, "add", "-A")
    git(tree, "commit", "-m", "not pushed")
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 1 and "isn't on origin/main" in r.stderr, r.stderr
    assert not list((tree / "log").glob("terraform-apply-*"))


def test_without_require_clean_a_dirty_checkout_deploys_with_a_dirty_tag(clean_checkout):
    tree = clean_checkout
    write_env(tree, museums=f"pahma={QA}")
    commit_and_push(tree)
    (tree / "medium.jpg").write_text("x")
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "-dirty-" in tf_args(tree, "apply-app")["image_uri"]


# ---- settings in SSM Parameter Store (SETTINGS=ssm; design: Deploys, BP4) -------------------------------------------

SSM_LOCAL = "SETTINGS=ssm\nADMIN_PROFILE=bmu-admin\n"


SETTINGS_DIR = ("log", "ssm", "bmu-dev", "settings")


def settings_dir(tree):
    return tree.joinpath(*SETTINGS_DIR)


def doc_text(tree):
    """The settings document's text, /bmu-dev/settings/all."""
    return (settings_dir(tree) / "all").read_text()


def ssm(tree):
    """The stand-in SSM's settings under /bmu-dev/settings/, as {SETTING: value}: the document's lines, and the
    parameters beside it (RUNNING, REAL_DATA_ACCOUNT; before the document, one per setting)."""
    root = settings_dir(tree)
    if not root.exists():
        return {}
    settings = {p.name: p.read_text() for p in root.iterdir() if p.name != "all"}
    if (root / "all").exists():
        for line in doc_text(tree).splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                settings[key.strip()] = value.strip().strip('"')
    return settings


def ops_edit(tree, key, value=None):
    """Operations edits the document in the console: KEY's line gets VALUE, or goes (no VALUE); the version goes up."""
    lines = [line for line in doc_text(tree).splitlines() if not line.startswith(f"{key}=")]
    if value is not None:
        lines.append(f'{key}="{value}"')
    (settings_dir(tree) / "all").write_text("\n".join(lines))
    version = tree / "log" / "ssm-version" / "bmu-dev" / "settings" / "all"
    version.write_text(str(int(version.read_text()) + 1) + "\n")


def ssm_writes(tree):
    log = tree / "log" / "ssm-writes"
    return log.read_text().splitlines() if log.exists() else []


def push(tree, answers="y\n"):
    return run(tree, "settings", "push", answers=answers)


def test_settings_needs_an_environment_that_keeps_them_in_ssm(tree):
    write_env(tree)
    r = push(tree)
    assert r.returncode == 1
    assert "add SETTINGS=ssm to" in r.stderr and ssm(tree) == {}


def test_settings_push_shows_the_changes_and_writes_them_as_the_administrator_only_when_told(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    r = push(tree, answers="n\n")
    assert r.returncode == 1
    assert "  + ALLOWED_CIDRS=203.0.113.7/32" in r.stdout and "  + CSPACE_URL=" + QA in r.stdout
    assert ssm(tree) == {}
    r = push(tree)
    assert r.returncode == 0, r.stderr
    settings = ssm(tree)
    assert settings["ACCOUNT_ID"] == ACCOUNT and settings["ALLOWED_CIDRS"] == "203.0.113.7/32"
    assert settings["TENANT"] == "pahma" and settings["CSPACE_URL"] == QA
    assert settings["FRONT_DOOR"] == "cloudfront"  # load_env's defaults go too, so SSM says what a deploy uses
    # What says how to reach the account, SETTINGS itself and REQUIRE_CLEAN stay in the files.
    assert not {"AWS_PROFILE", "AWS_REGION", "BMU_ENV_NAME", "ADMIN_PROFILE", "SETTINGS", "REQUIRE_CLEAN"} & set(settings)
    writes = [w for w in ssm_writes(tree) if w.startswith("put ")]
    assert writes and all(w.endswith(" as bmu-admin") for w in writes)  # never as the deployer (bmu-test)
    assert any("Key=project,Value=bmu" in w for w in ssm_writes(tree))


def test_settings_push_only_adds(tree):
    """SSM is the settings' one copy (Operations may change one in the console): a push from files that may be out of
    date adds what SSM doesn't have, and leaves what it has as it is, naming set and pull."""
    local = write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    ops_edit(tree, "ALLOWED_CIDRS", "198.51.100.0/24")
    before = ssm(tree)
    r = push(tree)
    assert r.returncode == 0, r.stderr
    assert "  ALLOWED_CIDRS=198.51.100.0/24   (the files here: 203.0.113.7/32)" in r.stdout
    assert "settings set --env t" in r.stdout and "settings pull --env t" in r.stdout
    assert "Nothing to add" in r.stdout and ssm(tree) == before
    local.write_text(local.read_text() + 'VPC_ID="vpc-0abc"\nAPP_SUBNET_IDS="subnet-0a,subnet-0b"\n')
    r = push(tree)
    assert r.returncode == 0, r.stderr
    assert "  + VPC_ID=vpc-0abc" in r.stdout and "  + APP_SUBNET_IDS=subnet-0a,subnet-0b" in r.stdout
    assert ssm(tree) == {**before, "VPC_ID": "vpc-0abc", "APP_SUBNET_IDS": "subnet-0a,subnet-0b"}


def test_the_settings_are_one_document_with_its_comments_kept(tree):
    """One parameter, /bmu-dev/settings/all, NAME="value" per line; set changes one line and keeps the rest, comments
    included; RUNNING stays a parameter of its own."""
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    root = settings_dir(tree)
    assert sorted(p.name for p in root.iterdir()) == ["all"]
    text = doc_text(tree)
    assert text.startswith("# The BMU's settings for 't' (account 111122223333).")
    assert 'ALLOWED_CIDRS="203.0.113.7/32"' in text.splitlines()
    (root / "all").write_text(text + "\n# Ops: the VPN range is the second one\n")
    assert set_(tree, "ENV_LABEL", "New label").returncode == 0
    text = doc_text(tree)
    assert "# Ops: the VPN range is the second one" in text and 'ENV_LABEL="New label"' in text
    assert 'ALLOWED_CIDRS="203.0.113.7/32"' in text


@pytest.mark.parametrize("line, message", [
    ('ALLOWED_CIDRS="203.0.113.7/32', "must be in double quotes"),
    ("ALLOWED_CIDRS=203.0.113.7/32 198.51.100.0/24", "must be in double quotes"),
    ('ENV_LABEL="$(touch /tmp/x)"', "must be in double quotes"),
    ('ENV_LABEL="a`b`"', "must be in double quotes"),
    ('OLD_SETTING="x"', "OLD_SETTING isn't a setting ./bmu aws reads"),
    ('RUNNING="false"', "RUNNING isn't kept in the document"),
    ('ALLOWED_CIDRS="198.51.100.0/24"', "ALLOWED_CIDRS is set twice"),
    ("allowed_cidrs=x", "isn't NAME=\"value\""),
    ("VPC_ID='vpc-1'", "must be in double quotes"),
    ("ENV_LABEL=a#b", "must be in double quotes"),
    ("VPC_ID=\u201cvpc-1\u201d", "has a curly quote in it"),
])
def test_a_mistake_in_the_document_stops_every_command_and_names_its_line(tree, line, message):
    """The document is data, never run, so a value can't run a command; a line that isn't NAME="value" for a setting
    ./bmu aws reads stops the plan (and the pipeline's build) before Terraform, naming the line."""
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    key = line.split("=", 1)[0]
    if "twice" not in message:
        ops_edit(tree, key)  # the line replaces the setting's own
    root = settings_dir(tree)
    text = doc_text(tree)
    (root / "all").write_text(text + "\n" + line)
    number = len(text.splitlines()) + 1
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 1
    assert f"Line {number} of /bmu-dev/settings/all in SSM" in r.stderr and message in r.stderr, r.stderr
    assert not (tree / "log" / "terraform-plan-app").exists()


def test_a_value_set_quoted_or_bare_with_a_comment_reads_the_same(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    ops_edit(tree, "ALLOWED_CIDRS")
    (settings_dir(tree) / "all").write_text(doc_text(tree) + "\n  ALLOWED_CIDRS=198.51.100.0/24   # the VPN\n")
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["allowed_cidrs"] == '["198.51.100.0/24"]'


def test_set_stops_if_someone_saved_the_document_meanwhile(tree):
    """set reads the document, then writes it back: if its version changed in between, it stops rather than undo
    that change. Here the stand-in's version changes on every read of it, as if someone kept saving."""
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    version = tree / "log" / "ssm-version" / "bmu-dev" / "settings" / "all"
    fake = tree / "bin" / "aws"
    fake.write_text(fake.read_text().replace(
        "'Parameters[0].Version') cat",
        "'Parameters[0].Version') echo $(( $(cat \"$FAKE_LOG_DIR/ssm-version$first\") + 1 )) > \"$FAKE_LOG_DIR/ssm-version$first\"; cat"))
    before = doc_text(tree)
    r = set_(tree, "ENV_LABEL", "x")
    assert r.returncode == 1 and "Someone saved /bmu-dev/settings/all just now" in r.stderr, r.stderr
    assert doc_text(tree) == before and version.exists()


def legacy_settings(tree, values):
    """An environment from before the settings document: one parameter per setting."""
    root = settings_dir(tree)
    root.mkdir(parents=True, exist_ok=True)
    for key, value in values.items():
        (root / key).write_text(value)


LEGACY = {"ACCOUNT_ID": ACCOUNT, "ALLOWED_CIDRS": "198.51.100.0/24", "TENANT": "pahma", "CSPACE_URL": QA,
          "FRONT_DOOR": "cloudfront", "RUNNING": "true", "OLD_SETTING": "x"}


def test_before_migrate_the_parameters_are_read_and_set_and_push_refuse(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    legacy_settings(tree, LEGACY)
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["allowed_cidrs"] == '["198.51.100.0/24"]'
    r = run(tree, "settings", "show")
    assert "one parameter per setting" in r.stdout and "settings migrate --env t" in r.stdout
    for result in (set_(tree, "ENV_LABEL", "x"), push(tree)):
        assert result.returncode == 1 and "settings migrate --env t" in result.stderr
        assert "Write th" not in result.stdout  # refused before it asks
    assert not (settings_dir(tree) / "all").exists()


def test_migrate_moves_the_parameters_into_the_document_from_ssms_values(tree):
    """From SSM's values, never the files'; RUNNING stays a parameter of its own; a parameter ./bmu aws doesn't read
    is left alone; the old parameters go only once the document reads back."""
    write_env(tree, local_extra=SSM_LOCAL)  # its files say ALLOWED_CIDRS=203.0.113.7/32: SSM's 198.51.100.0/24 wins
    legacy_settings(tree, LEGACY)
    r = run(tree, "settings", "migrate", answers="n\n")
    assert r.returncode == 1 and not (settings_dir(tree) / "all").exists()
    assert 'ALLOWED_CIDRS="198.51.100.0/24"' in r.stdout and "Left alone, as ./bmu aws doesn't read them: OLD_SETTING" in r.stdout
    r = run(tree, "settings", "migrate", answers="y\n")
    assert r.returncode == 0, r.stderr
    assert sorted(p.name for p in settings_dir(tree).iterdir()) == ["OLD_SETTING", "RUNNING", "all"]
    assert ssm(tree) == LEGACY
    assert all(w.endswith(" as bmu-admin") for w in ssm_writes(tree) if w.startswith(("put ", "delete ")))
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["allowed_cidrs"] == '["198.51.100.0/24"]'
    assert "already keeps its settings in one document" in run(tree, "settings", "migrate").stdout


@pytest.mark.parametrize("fail", ["describe", "value"])
@pytest.mark.parametrize("command", [("settings", "push"), ("settings", "set", "ENV_LABEL", "x"),
                                     ("settings", "pull"), ("settings", "show"), ("settings", "migrate"), ("plan",)])
def test_a_failed_ssm_read_stops_every_command_before_it_changes_anything(tree, fail, command):
    """A read refused or throttled by AWS must never pass for "no settings": push would then rewrite the document
    from the files here, undoing Operations' changes."""
    local = write_env(tree, local_extra=SSM_LOCAL + 'VPC_ID="vpc-0abc"\nAPP_SUBNET_IDS="subnet-0a,subnet-0b"\n')
    push(tree)
    ops_edit(tree, "ENV_LABEL", "Set by Ops")
    before, writes, files = doc_text(tree), ssm_writes(tree), local.read_text()
    r = run(tree, *command, answers="y\n", ssm_fail=fail, museums=f"pahma={QA}")
    if command[-1] == "migrate" and fail == "value":  # it needn't read the document to see it's there
        assert "already keeps its settings in one document" in r.stdout
    else:
        assert r.returncode != 0, r.stdout
        assert "Couldn't" in r.stderr, r.stderr
    assert doc_text(tree) == before and ssm_writes(tree) == writes and local.read_text() == files


def test_a_line_break_in_running_cant_add_a_setting(tree):
    """RUNNING and REAL_DATA_ACCOUNT are read one at a time and checked, so a line break in one can't pass for a
    setting's line, which pull would write into the sourced .local.conf."""
    local = write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    (settings_dir(tree) / "RUNNING").write_text('true\nENV_LABEL\tx"; touch PWNED; #')
    files = local.read_text()
    for command in (("settings", "pull"), ("plan",)):
        r = run(tree, *command, museums=f"pahma={QA}")
        assert r.returncode == 1 and "/bmu-dev/settings/RUNNING in SSM must be true or false" in r.stderr, r.stderr
    assert local.read_text() == files and not (tree / "PWNED").exists()


@pytest.mark.parametrize("value, message", [
    ('x"; touch PWNED; #', "fix it in SSM first"),  # would run when the .local.conf is sourced
    ("first line\nENV_LABEL\tsecond", "has a line break in it"),
])
def test_before_migrate_a_value_that_could_run_never_reaches_the_files_here(tree, value, message):
    local = write_env(tree, local_extra=SSM_LOCAL)
    legacy_settings(tree, {**LEGACY, "ENV_LABEL": value})
    files = local.read_text()
    r = run(tree, "settings", "pull")
    assert r.returncode == 1 and message in r.stderr, r.stderr
    assert local.read_text() == files and not (tree / "PWNED").exists()
    r = run(tree, "settings", "migrate", answers="y\n")
    assert r.returncode == 1 and not (settings_dir(tree) / "all").exists()


def test_push_leaves_a_setting_set_to_nothing_on_purpose(tree):
    """A line Operations set to "" is a value: push doesn't fill it in from the files here."""
    write_env(tree, local_extra=SSM_LOCAL + 'ENV_LABEL="From the files"\n')
    push(tree)
    ops_edit(tree, "ENV_LABEL", "")
    r = push(tree)
    assert r.returncode == 0, r.stderr
    assert "ENV_LABEL" not in [line.split("=")[0].strip(" +") for line in r.stdout.splitlines() if line.startswith("  +")]
    assert 'ENV_LABEL=""' in doc_text(tree)


def test_set_refuses_a_value_that_would_run_in_the_files_here(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    r = set_(tree, "ENV_LABEL", "$(whoami)")
    assert r.returncode == 1 and "can't have" in r.stderr


def set_(tree, *args, answers="y\n"):
    return run(tree, "settings", "set", *args, answers=answers)


def test_settings_set_changes_one_setting_and_leaves_the_others_alone(tree):
    """Operations changes ENV_LABEL in the console; a developer whose files still have the old one sets ALLOWED_CIDRS:
    only ALLOWED_CIDRS changes, in SSM and in the files here, written as the administrator, after asking."""
    local = write_env(tree, local_extra=SSM_LOCAL + 'ENV_LABEL="AWS · test"\n')
    push(tree)
    ops_edit(tree, "ENV_LABEL", "Set by Ops")
    r = set_(tree, "ALLOWED_CIDRS", "198.51.100.0/24", answers="n\n")
    assert r.returncode == 1 and ssm(tree)["ALLOWED_CIDRS"] == "203.0.113.7/32"
    assert "  ~ ALLOWED_CIDRS=198.51.100.0/24 (was 203.0.113.7/32)" in r.stdout
    r = set_(tree, "ALLOWED_CIDRS", "198.51.100.0/24")
    assert r.returncode == 0, r.stderr
    assert ssm(tree)["ALLOWED_CIDRS"] == "198.51.100.0/24" and ssm(tree)["ENV_LABEL"] == "Set by Ops"
    assert 'ALLOWED_CIDRS="198.51.100.0/24"' in local.read_text()
    assert ssm_writes(tree)[-2:] == ["put /bmu-dev/settings/all as bmu-admin",
                                     "tag /bmu-dev/settings/all Key=project,Value=bmu"]


def test_settings_set_with_no_value_removes_the_setting(tree):
    local = write_env(tree, local_extra=SSM_LOCAL + 'ENV_LABEL="AWS · test"\n')
    push(tree)
    r = set_(tree, "ENV_LABEL")
    assert r.returncode == 0, r.stderr
    assert "  - ENV_LABEL (was AWS · test)" in r.stdout
    assert "ENV_LABEL" not in ssm(tree) and 'ENV_LABEL=""' in local.read_text()


@pytest.mark.parametrize("args, message", [
    (("RUNNING", "false"), "set by ./bmu aws pause and resume"),
    (("REAL_DATA_ACCOUNT", ACCOUNT), "set by ./bmu aws pipeline"),
    (("ACCOUNT_ID", "999988887777"), "ACCOUNT_ID is the account the settings are in"),
    (("AWS_PROFILE", "x"), "isn't a setting ./bmu aws keeps in SSM"),
    (("PROTECT_DATA", "yes"), "PROTECT_DATA must be true or false"),
    (("WAF_MANAGED_RULES", "on"), "WAF_MANAGED_RULES must be count or block"),
    (("CERTIFICATE_ARN", "bmu-qa.example.invalid"), "CERTIFICATE_ARN must be a certificate's ARN"),
    (("ALLOWED_CIDRS", "a", "b"), "SETTING [VALUE]"),
])
def test_settings_set_refuses_what_it_cant_set(tree, args, message):
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    before = ssm(tree)
    r = set_(tree, *args)
    assert r.returncode == 1 and message in r.stderr, r.stderr
    assert ssm(tree) == before


def test_settings_set_needs_settings_pushed_first(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    r = set_(tree, "ALLOWED_CIDRS", "198.51.100.0/24")
    assert r.returncode == 1 and "settings push --env t" in r.stderr and ssm(tree) == {}


def test_settings_pull_brings_the_files_here_up_to_date_as_the_deployer(tree):
    """Operations changed two settings in SSM and removed one: pull writes them into the .local.conf and changes
    nothing in SSM; the profiles stay, and a setting that is only a default here isn't written."""
    local = write_env(tree, local_extra=SSM_LOCAL + 'ENV_LABEL="AWS · test"\n')
    push(tree)
    ops_edit(tree, "ALLOWED_CIDRS", "198.51.100.0/24")
    ops_edit(tree, "CSPACE_URL", BAMPFA)
    ops_edit(tree, "ENV_LABEL")
    ops_edit(tree, "FRONT_DOOR")  # a default here: not written
    before = ssm_writes(tree)
    r = run(tree, "settings", "pull")
    assert r.returncode == 0, r.stderr
    assert "  ALLOWED_CIDRS=198.51.100.0/24   (was 203.0.113.7/32)" in r.stdout
    assert "Updated 3 setting(s)" in r.stdout and "from SSM (/bmu-dev/settings/all)." in r.stdout
    text = local.read_text()
    assert 'ALLOWED_CIDRS="198.51.100.0/24"' in text and f'CSPACE_URL="{BAMPFA}"' in text and 'ENV_LABEL=""' in text
    assert "ADMIN_PROFILE=bmu-admin" in text and "FRONT_DOOR" not in text
    assert ssm_writes(tree) == before
    assert "already match SSM (/bmu-dev/settings/all)." in run(tree, "settings", "pull").stdout
    assert "differ from SSM" not in run(tree, "plan", museums=f"pahma={BAMPFA}").stderr


def test_settings_pull_and_show_run_as_the_deployer(tree):
    """They only read, which the deployer may: every developer can bring their files up to date."""
    write_env(tree, local_extra=SSM_LOCAL + "SETTINGS_PROFILE=bmu-settings\n")
    push(tree)
    reads = tree / "log" / "ssm-reads"
    for sub in ("pull", "show"):
        reads.unlink(missing_ok=True)
        r = run(tree, "settings", sub)
        assert r.returncode == 0, r.stderr
        assert set(reads.read_text().splitlines()) == {"read as bmu-test"}
    reads.unlink()
    set_(tree, "ENV_LABEL", "x")
    assert set(reads.read_text().splitlines()) == {"read as bmu-settings"}


def test_with_settings_in_ssm_a_command_uses_ssms_and_says_where_the_files_differ(tree):
    local = write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    local.write_text(local.read_text().replace("203.0.113.7/32", "198.51.100.0/24"))
    r = run(tree, "plan", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["allowed_cidrs"] == '["203.0.113.7/32"]'
    assert "differ from SSM in ALLOWED_CIDRS; SSM's are used" in r.stderr
    assert ssm_writes(tree) and all(w.endswith(" as bmu-admin") or w.startswith("tag ") for w in ssm_writes(tree))


def test_with_no_settings_in_ssm_a_command_says_who_puts_them_there(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    r = run(tree, "plan")
    assert r.returncode == 1
    assert "has none under /bmu-dev/settings/" in r.stderr and "./bmu aws settings push --env t" in r.stderr


def test_settings_in_ssm_from_another_account_are_refused(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    ops_edit(tree, "ACCOUNT_ID", "999988887777")
    r = run(tree, "plan")
    assert r.returncode == 1
    assert "SSM's ACCOUNT_ID for 't' (999988887777) isn't the account it is in" in r.stderr


def test_the_deployer_never_writes_a_setting_to_ssm(tree):
    local = write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    before = ssm_writes(tree)
    r = run(tree, "allow-my-ip")
    assert r.returncode == 1
    assert 'settings set --env t ALLOWED_CIDRS "203.0.113.7/32,198.51.100.9/32"' in r.stderr
    assert ssm_writes(tree) == before
    # With no allowed addresses in SSM, a deploy stops instead of adding this computer's.
    set_(tree, "ALLOWED_CIDRS")
    assert "ALLOWED_CIDRS" not in ssm(tree)
    before = ssm_writes(tree)
    r = run(tree, "deploy")
    assert r.returncode == 1
    assert "has no ALLOWED_CIDRS in SSM" in r.stderr
    assert ssm_writes(tree) == before
    assert local.read_text().count("ALLOWED_CIDRS=") == 1 and 'ALLOWED_CIDRS=""' in local.read_text()


def test_settings_show_marks_what_the_files_here_disagree_with(tree):
    local = write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    local.write_text(local.read_text().replace("203.0.113.7/32", "198.51.100.0/24"))
    r = run(tree, "settings", "show")
    assert r.returncode == 0, r.stderr
    assert "  ALLOWED_CIDRS=203.0.113.7/32   (the files here: 198.51.100.0/24)" in r.stdout
    assert f"  CSPACE_URL={QA}\n" in r.stdout
    assert "the document /bmu-dev/settings/all (version 1)" in r.stdout
    assert "To bring the files here up to date: ./bmu aws settings pull --env t" in r.stdout


def test_settings_delete_waits_until_the_environment_is_destroyed(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    r = run(tree, "settings", "delete", answers="t\n", state_json='{"resources": [{"type": "x"}]}')
    assert r.returncode == 1
    assert "is still deployed" in r.stderr and ssm(tree)
    r = run(tree, "settings", "delete", answers="nope\n")
    assert r.returncode == 1 and ssm(tree)
    r = run(tree, "settings", "delete", answers="t\n")
    assert r.returncode == 0, r.stderr
    assert ssm(tree) == {}
    assert (tree / "deploy" / "environments" / "t.local.conf").exists()  # the files stay


def test_status_says_where_the_settings_are(tree):
    write_env(tree, local_extra=SSM_LOCAL)
    push(tree)
    r = run(tree, "status", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "Settings: SSM Parameter Store, /bmu-dev/settings/" in r.stdout


def test_a_rehearsals_settings_can_be_deleted_once_its_vpc_is_gone(tree):
    """rehearsal-vpc destroy removes VPC_ID (and the subnets); settings delete comes after it (checklist section 31)."""
    local = write_env(tree, local_extra=SSM_LOCAL + 'REHEARSAL=true\nVPC_ID="vpc-0abc"\nAPP_SUBNET_IDS="subnet-0a,subnet-0b"\n')
    conf = tree / "deploy" / "environments" / "t.conf"
    conf.write_text(conf.read_text() + "ROLE_BOUNDARY=true\n")  # a rehearsal's deployer has the deployer policy
    push(tree)
    for key in ("VPC_ID", "APP_SUBNET_IDS"):
        ops_edit(tree, key)
    local.write_text("\n".join(l for l in local.read_text().splitlines() if not l.startswith(("VPC_ID", "APP_SUBNET"))) + "\n")
    assert "is a rehearsal: first" in run(tree, "plan").stderr  # the other commands still need the VPC
    r = run(tree, "settings", "delete", answers="t\n")
    assert r.returncode == 0, r.stderr
    assert ssm(tree) == {}


# ---- the deploy pipeline (design: Deploys) ----------------------------------------------------------------------------

DEPLOYED = '{"resources": [{"type": "x"}]}'  # a state with something in it: here, every one of the environment's


def test_a_deploy_with_a_real_collectionspace_asks_for_the_accounts_number(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "deploy", answers="999988887777\n", confirm=False)
    assert r.returncode == 1
    assert "WARNING: 't' uses a real CollectionSpace: pahma" in r.stdout and "UC Berkeley AWS account" in r.stdout
    assert "Stopped; nothing was deployed." in r.stderr and "DOCKER" not in r.stdout
    r = run(tree, "deploy", answers=f"{ACCOUNT}\n", confirm=False)
    assert r.returncode == 0, r.stderr


def test_a_deploy_with_the_simulator_asks_nothing(tree):
    write_env(tree, local_extra="SIMULATED_CSPACE=true\n")
    r = run(tree, "deploy", confirm=False, secret_versions=1)
    assert r.returncode == 0, r.stderr
    assert "WARNING" not in r.stdout


def test_once_an_environment_has_a_pipeline_a_deploy_from_here_is_break_glass(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "deploy", answers="yes\n", confirm=False, state_json=DEPLOYED, museums=f"pahma={QA}")
    assert r.returncode == 1
    assert "has a deploy pipeline (pipeline-bmu-t-…)" in r.stdout and "as a break-glass deploy" in r.stdout
    assert "Stopped; nothing was deployed." in r.stderr and "DOCKER" not in r.stdout
    r = run(tree, "deploy", answers=f"break glass\n{ACCOUNT}\n", confirm=False, state_json=DEPLOYED, museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert (tree / "log" / "terraform-apply-app").exists()


def test_without_a_pipeline_a_deploy_from_here_is_an_ordinary_one(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "deploy", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "break glass" not in r.stdout


def test_in_a_pipeline_environment_pause_and_resume_set_running_for_the_pipeline(tree):
    write_env(tree, museums=f"pahma={QA}", local_extra=SSM_LOCAL)
    push(tree)
    r = run(tree, "pause", state_json=DEPLOYED, museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert ssm(tree)["RUNNING"] == "false"
    assert "put /bmu-dev/settings/RUNNING as bmu-admin" in ssm_writes(tree)  # the administrator, not the deployer
    assert "The pipeline applies it: Actions › Deploy" in r.stdout
    assert not (tree / "log" / "terraform-apply-app").exists()  # nothing is applied from here
    r = run(tree, "status", state_json=DEPLOYED, museums=f"pahma={QA}")
    assert "Deployed by: its pipeline" in r.stdout and "RUNNING=false in SSM" in r.stdout
    r = run(tree, "resume", state_json=DEPLOYED, museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert ssm(tree)["RUNNING"] == "true"
    # settings push leaves RUNNING alone: it isn't in the files
    assert "RUNNING" not in push(tree).stdout and ssm(tree)["RUNNING"] == "true"


def test_a_settings_profile_writes_the_settings_and_the_administrator_deletes_them(tree):
    """In UC Berkeley's account the person deploying isn't the account's administrator: a role that can write only the
    environment's settings (SETTINGS_PROFILE; deploy/iam/bmu-settings-policy.json, rendered for qa) pushes them and pauses or
    resumes, and the administrator, who made the pipeline, alone deletes them."""
    write_env(tree, museums=f"pahma={QA}", local_extra=SSM_LOCAL + "SETTINGS_PROFILE=bmu-settings\n")
    r = push(tree)
    assert r.returncode == 0, r.stderr
    puts = [w for w in ssm_writes(tree) if w.startswith("put ")]
    assert puts and all(w.endswith(" as bmu-settings") for w in puts)
    assert "SETTINGS_PROFILE" not in ssm(tree)  # it says how to reach the account: always from the files
    r = run(tree, "pause", state_json=DEPLOYED, museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "put /bmu-dev/settings/RUNNING as bmu-settings" in ssm_writes(tree)
    assert "Saved RUNNING=false in SSM (/bmu-dev/settings/RUNNING), as bmu-settings." in r.stdout
    r = run(tree, "settings", "delete", answers="t\n")
    assert r.returncode == 0, r.stderr
    deletes = [w for w in ssm_writes(tree) if w.startswith("delete ")]
    assert deletes and all(w.endswith(" as bmu-admin") for w in deletes) and ssm(tree) == {}


def test_without_a_pipeline_pause_applies_at_once(tree):
    write_env(tree, museums=f"pahma={QA}")
    r = run(tree, "pause", museums=f"pahma={QA}")
    assert r.returncode == 0, r.stderr
    assert "Paused: no tasks run" in r.stdout and tf_args(tree, "apply-app")["running"] == "false"


@pytest.mark.parametrize("line, where", [("ALLOW_SELF_REVIEW=true", "local"), ("RUNNING=false", "local"),
                                         ("REAL_DATA_ACCOUNT=111122223333", "local"), ("RUNNING=false", "conf")])
def test_settings_that_belong_elsewhere_are_refused(tree, line, where):
    """ALLOW_SELF_REVIEW only in the committed .conf (BP8); REAL_DATA_ACCOUNT and RUNNING only in SSM."""
    local = write_env(tree, local_extra=line + "\n" if where == "local" else "")
    if where == "conf":
        conf = tree / "deploy" / "environments" / "t.conf"
        conf.write_text(conf.read_text() + line + "\n")
    r = run(tree, "plan")
    assert r.returncode == 1 and "Remove them from" in r.stderr, r.stderr
    assert local.exists()


@pytest.mark.parametrize("committed, local, refusal", [
    ("PREPRODUCTION=o", "", None),
    ("PREPRODUCTION=t", "", "must name another environment"),  # itself
    ("PREPRODUCTION=nowhere", "", "must name another environment"),
    ("PREPRODUCTION=o\nALLOW_SELF_REVIEW=true", "", "can't have ALLOW_SELF_REVIEW=true"),
    ("", "PREPRODUCTION=o", "go only in"),  # the deploy workflow reads only the committed file
])
def test_preproduction_is_another_environment_named_in_the_committed_file(tree, committed, local, refusal):
    """BP14: production names its pre-production environment (ucb-qa) in its committed settings file."""
    write_env(tree, local_extra=local + "\n" if local else "")
    envs = tree / "deploy" / "environments"
    (envs / "o.conf").write_text("AWS_PROFILE=o\nAWS_REGION=us-west-2\nBMU_ENV_NAME=other\n")
    conf = envs / "t.conf"
    conf.write_text(conf.read_text() + committed + "\n")
    r = run(tree, "plan")
    if refusal:
        assert r.returncode == 1 and refusal in r.stderr, r.stderr
    else:
        assert "PREPRODUCTION" not in r.stderr and "ALLOW_SELF_REVIEW" not in r.stderr, r.stderr


def test_pipeline_needs_settings_in_ssm(tree):
    write_env(tree)
    r = run(tree, "pipeline")
    assert r.returncode == 1 and "add SETTINGS=ssm to" in r.stderr


@pytest.mark.parametrize("command", ["pipeline-plan", "pipeline-apply"])
def test_the_build_commands_run_only_in_a_build(tree, command):
    write_env(tree)
    r = run(tree, command)
    assert r.returncode == 1 and "runs only in the pipeline's builds" in r.stderr


def plan_build(tree, **fake):
    """./bmu aws pipeline-plan as the plan build runs it: no profile, the settings from SSM, its result in a file."""
    result = tree / "log" / "result"
    env = {"CODEBUILD_BUILD_ID": "pipeline-bmu-t-plan:0123abcd-4567", "PIPELINE_PLANS": "plans-bucket",
           "PIPELINE_RESULT": str(result), "BMU_AWS_ENV": "t"}
    r = run(tree, "pipeline-plan", extra_env=env, **fake)
    return r, (result.read_text() if result.exists() else "")


def test_the_plan_build_with_no_changes(clean_checkout):
    tree = clean_checkout
    write_env(tree, local_extra=SSM_LOCAL + "SIMULATED_CSPACE=true\n")
    commit_and_push(tree)
    push(tree)
    before = ssm_writes(tree)
    r, result = plan_build(tree)
    assert r.returncode == 0, r.stderr
    assert "PLAN_STATUS=no-changes" in result and "PLAN_ID=0123abcd-4567" in result
    args = tf_args(tree, "plan-app")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, capture_output=True, text=True).stdout.strip()
    assert args["image_uri"] == f"repo/bmu-dev:{commit[:12]}"  # tagged with the commit, not the time
    assert args["running"] == "true"
    assert "-detailed-exitcode" in (tree / "log" / "terraform-plan-app").read_text()
    assert ssm_writes(tree) == before  # the build writes no setting


def test_the_plan_build_keeps_a_paused_environment_paused(clean_checkout):
    tree = clean_checkout
    write_env(tree, local_extra=SSM_LOCAL + "SIMULATED_CSPACE=true\n")
    commit_and_push(tree)
    push(tree)
    (tree / "log" / "ssm" / "bmu-dev" / "settings" / "RUNNING").write_text("false")
    r, _ = plan_build(tree)
    assert r.returncode == 0, r.stderr
    assert tf_args(tree, "plan-app")["running"] == "false"


def test_the_plan_build_needs_an_administrators_confirmation_for_uc_berkeley_data(clean_checkout):
    tree = clean_checkout
    write_env(tree, museums=f"pahma={QA}", local_extra=SSM_LOCAL)
    commit_and_push(tree)
    push(tree)
    r, _ = plan_build(tree)
    assert r.returncode == 1
    assert "no administrator has confirmed that its account is UC Berkeley's" in r.stderr
    assert not (tree / "log" / "terraform-plan-registry").exists()
    (tree / "log" / "ssm" / "bmu-dev" / "settings" / "REAL_DATA_ACCOUNT").write_text(ACCOUNT)
    r, result = plan_build(tree)
    assert r.returncode == 0, r.stderr
    assert "PLAN_STATUS=no-changes" in result
