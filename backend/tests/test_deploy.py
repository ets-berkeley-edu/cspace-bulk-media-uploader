"""The AWS deployment (deploy/) agrees with the app: the Terraform configuration creates the tables the app uses
(the same keys, index and TTL as Storage.create_tables makes locally), sets only settings that exist, keeps Demo
tools off, and runs the web app and the worker the way the image expects. Terraform's own checks (terraform validate,
terraform test) cover the configuration itself (deploy/README.md)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
import hcl2
import pytest
from moto import mock_aws

from bmu import app as appmod
from bmu.config import Settings
from bmu.storage import Storage

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
APP = DEPLOY / "terraform" / "app"


def _plain(v):
    """python-hcl2 keeps string literals in their quotes ('"PK"'); strip them, through lists and maps."""
    if isinstance(v, str):
        return v[1:-1] if len(v) >= 2 and v[0] == v[-1] == '"' else v
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {_plain(k): _plain(x) for k, x in v.items() if not str(k).startswith("__")}
    return v


def _tf(name: str) -> dict:
    return _plain(hcl2.loads((APP / name).read_text()))


def _local(name: str, key: str):
    return next(block[key] for block in _tf(name)["locals"] if key in block)


def _blocks(name: str, kind: str, type_: str) -> dict:
    """{resource name: body} for every `kind "type_" "name"` block in the file."""
    return {n: body for block in _tf(name).get(kind, []) for t, named in block.items() if t == type_ for n, body in named.items()}


def test_terraform_creates_the_tables_the_app_uses():
    with mock_aws():
        storage = Storage(Settings(table_prefix="bmu-dev", s3_bucket="bmu-x", aws_region="us-west-2", _env_file=None))
        storage.create_tables()
        client = boto3.client("dynamodb", region_name="us-west-2")
        local = {}
        for name in client.list_tables()["TableNames"]:
            t = client.describe_table(TableName=name)["Table"]
            keys = {k["KeyType"]: k["AttributeName"] for k in t["KeySchema"]}
            gsis = t.get("GlobalSecondaryIndexes", [])
            ttl = client.describe_time_to_live(TableName=name)["TimeToLiveDescription"]
            local[name.removeprefix("bmu-dev-")] = {
                "hash_key": keys["HASH"], "range_key": keys.get("RANGE"),
                "attributes": {a["AttributeName"]: a["AttributeType"] for a in t["AttributeDefinitions"]},
                "gsi": {"name": gsis[0]["IndexName"], **{("hash_key" if k["KeyType"] == "HASH" else "range_key"): k["AttributeName"]
                                                         for k in gsis[0]["KeySchema"]}} if gsis else None,
                "ttl": ttl.get("TimeToLiveStatus") == "ENABLED" and ttl.get("AttributeName") == "expires",
            }
    tables = _local("dynamodb.tf", "tables")
    assert {name: {k: v for k, v in t.items() if k != "pitr"} for name, t in tables.items()} == local
    # design: no backups of passwords, even encrypted
    assert {name: t["pitr"] for name, t in tables.items()} == {"jobs": True, "audit": True, "sessions": False, "credentials": False}
    resource = _blocks("dynamodb.tf", "resource", "aws_dynamodb_table")["main"]
    assert resource["name"] == "${local.name}-${each.key}" and resource["billing_mode"] == "PAY_PER_REQUEST"
    assert 'attribute_name = "expires"' in (APP / "dynamodb.tf").read_text()  # the attribute Storage sets


def test_containers_set_only_real_settings_and_never_demo():
    env = _local("ecs.tf", "app_environment")
    fields = set(Settings.model_fields)
    for name in env:
        assert name.startswith("BMU_") and name[4:].lower() in fields, name
    assert env["BMU_DEMO"] == "false" and env["BMU_CRYPTO_MODE"] == "kms" and env["BMU_COOKIE_SECURE"] == "true"
    assert {"BMU_KMS_SESSION_KEY_ID", "BMU_KMS_JOB_KEY_ID", "BMU_S3_KMS_KEY_IDS", "BMU_S3_BUCKET", "BMU_TENANTS"} <= set(env)
    assert "BMU_CREATE_TABLES" not in env and "BMU_SESSION_KEY_B64" not in env  # tables and keys come from Terraform
    # several museums (design: One deployment for several museums): no single-museum setting to fall back on
    assert not {"BMU_TENANT", "BMU_CSPACE_URL", "BMU_S3_KMS_KEY_ID", "BMU_READER_SECRET_ID"} & set(env)
    assert env["BMU_TENANTS"] == "${jsonencode(var.tenants)}"
    assert env["BMU_S3_KMS_KEY_IDS"] == "${jsonencode({for m, key in aws_kms_key.staging : m => key.arn})}"
    assert env["BMU_READER_SECRET_IDS"] == "${jsonencode({for m, secret in aws_secretsmanager_secret.reader : m => secret.arn})}"
    assert env["BMU_TABLE_PREFIX"] == "${local.name}"  # the tables are named ${local.name}-<table>
    source = (APP / "ecs.tf").read_text()
    web, worker = (source[source.index(f'resource "aws_ecs_task_definition" "{n}"'):] for n in ("web", "worker"))
    web = web[:web.index('resource "aws_ecs_task_definition" "worker"')]
    assert 'command     = ["python", "-m", "bmu.worker"]' in worker and "command" not in web.split("container_definitions")[1]
    assert "containerPort = 8000" in web  # the image's CMD: uvicorn on port 8000
    assert web.count("environment  = local.container_environment") == 1 and "environment = local.container_environment" in worker


def test_the_load_balancer_checks_a_route_the_app_has():
    path = _blocks("alb.tf", "resource", "aws_lb_target_group")["web"]["health_check"][0]["path"]
    assert path == "/api/health" and f'@app.get("{path}")' in Path(appmod.__file__).read_text()


def test_the_app_keeps_idle_connections_longer_than_the_load_balancer():
    """If the app closes an idle connection first, a request the load balancer sends on it at that moment gets a 502
    (MON-119; Serena's was MON-112)."""
    command = re.search(r"^CMD (\[.*?\])$", (DEPLOY / "Dockerfile").read_text().replace("\\\n", ""), re.MULTILINE)
    assert command, "no CMD found in deploy/Dockerfile"
    arguments = json.loads(command[1])
    keep_alive = int(arguments[arguments.index("--timeout-keep-alive") + 1])
    assert keep_alive > _blocks("alb.tf", "resource", "aws_lb")["main"]["idle_timeout"]


def test_key_policies_follow_the_design():
    docs = _blocks("kms.tf", "data", "aws_iam_policy_document")

    def grants(doc):
        return {s["principals"][0]["identifiers"][0]: (s["actions"], s["condition"][0]["values"])
                for s in docs[doc]["statement"] if s["sid"] != "AccountManagesTheKeyButCannotUseIt"}
    assert grants("session_key") == {"${aws_iam_role.web.arn}": (["kms:GenerateDataKey", "kms:Decrypt"], ["session"])}
    assert grants("job_key") == {"${aws_iam_role.web.arn}": (["kms:GenerateDataKey"], ["job"]),
                                 "${aws_iam_role.worker.arn}": (["kms:Decrypt"], ["job"])}
    # the account manages these two keys but can't use them, or grant their use
    admin = set(_local("kms.tf", "key_admin_actions"))
    assert not {"kms:Decrypt", "kms:GenerateDataKey", "kms:Encrypt", "kms:CreateGrant", "kms:*", "kms:Create*"} & admin
    for doc in ("session_key", "job_key"):
        assert docs[doc]["statement"][0]["actions"] == "${local.key_admin_actions}"


def test_the_image_builds_the_production_app():
    dockerfile = (DEPLOY / "Dockerfile").read_text()
    assert "RUN npm run build\n" in dockerfile  # not build:demo: the Demo tools pane is left out of the bundle
    assert "BMU_STATIC_DIR=/app/static" in dockerfile and "USER bmu" in dockerfile
    ignore = (DEPLOY.parent / ".dockerignore").read_text()
    assert "**/.env" in ignore and "deploy/environments/*.local.conf" in ignore and "**/.terraform" in ignore


def test_the_python_images_share_one_base_image():
    # Dependabot's images group has proposed new digests for backend/Dockerfile only (PRs 189 and 227) and closed its
    # one deploy/Dockerfile proposal as "no longer updatable" (PR 138); ECR Public serves the Docker Hub digest. Move
    # all three together, so the local stack and CI test the base image production runs.
    paths = ("backend/Dockerfile", "deploy/Dockerfile", "deploy/fakecspace.Dockerfile")
    bases = {}
    for path in paths:
        froms = re.findall(r"^FROM \S*python:(\S+)", (DEPLOY.parent / path).read_text(), re.MULTILINE)
        assert len(froms) == 1, path
        bases[path] = froms[0]
    assert len(set(bases.values())) == 1, f"the python base images differ: {bases}"
    assert all("@sha256:" in base for base in bases.values())  # pinned by digest as well as tag (review 5.7)


def test_the_bmus_images_have_no_simulator_and_the_simulators_image_has_no_bmu():
    production = (DEPLOY / "Dockerfile").read_text()
    local = (DEPLOY.parent / "backend" / "Dockerfile").read_text()
    simulator = (DEPLOY / "fakecspace.Dockerfile").read_text()
    for bmu_image in (production, local):  # the fakecspace package is only in requirements-sim.txt and the dev pins
        commands = "\n".join(line for line in bmu_image.splitlines() if not line.lstrip().startswith("#"))
        assert "requirements-sim" not in commands and "fakecspace" not in commands
    assert "-r requirements-sim.txt" in simulator and "--require-hashes" in simulator  # the package, pinned with hashes
    assert "requirements.txt" not in simulator.replace("requirements-sim.txt", "") and "backend/bmu" not in simulator
    assert "USER fakecspace" in simulator and 'CMD ["python", "fakecspace_start.py"]' in simulator
    start = (DEPLOY / "fakecspace_start.py").read_text()
    assert 'seeds.seed(stores["pahma"], "bmu")' in start and "port=8180" in start  # the BMU's samples at every start
    sim_in = (DEPLOY.parent / "backend" / "requirements-sim.in").read_text()
    assert "-c requirements.txt" in sim_in and "\nfakecspace[server]==" in sim_in  # an exact version, held to the app's pins
    compose = (DEPLOY.parent / "docker-compose.yml").read_text()
    assert "dockerfile: deploy/fakecspace.Dockerfile" in compose  # locally the same image as in AWS


def test_the_simulator_is_off_by_default_never_with_protected_data_and_wholly_optional():
    variables = {name: body for block in _tf("variables.tf")["variable"] for name, body in block.items()}
    assert variables["simulated_cspace"]["default"] is False and variables["fakecspace_image_uri"]["default"] == ""
    conditions = [v["condition"] for v in variables["simulated_cspace"]["validation"]]
    assert any("var.protect_data" in c for c in conditions)
    # every simulator resource exists only with simulated_cspace (fakecspace.tf)
    resources = [(t, n, body) for block in _tf("fakecspace.tf")["resource"] for t, named in block.items()
                 for n, body in named.items()]
    assert len(resources) >= 8 and all(body.get("count") == "${local.simulated}" for _, _, body in resources), resources
    assert 'count                = var.simulated_cspace ? 1 : 0' in (DEPLOY / "terraform" / "registry" / "main.tf").read_text()
    # only the web app and the worker can reach it
    rules = _blocks("fakecspace.tf", "resource", "aws_vpc_security_group_ingress_rule")
    assert {r["referenced_security_group_id"] for r in rules.values()} == {"${aws_security_group.web.id}",
                                                                          "${aws_security_group.worker.id}"}
    assert _local("ecs.tf", "app_environment")["BMU_CSPACE_SIMULATED"] == "${tostring(var.simulated_cspace)}"


def test_state_and_local_settings_are_never_committed():
    ignore = (DEPLOY.parent / ".gitignore").read_text()
    for pattern in (".terraform/", "*.tfstate", "deploy/environments/*.local.conf"):
        assert pattern in ignore, pattern
    for part in ("registry", "app"):  # state lives in S3, configured by ./bmu aws; nothing account-specific in the code
        text = "".join(p.read_text() for p in (DEPLOY / "terraform" / part).glob("*.tf"))
        assert 'backend "s3" {}' in text and not re.search(r"\b\d{12}\b", text)


# ---- the two task roles (design: Concurrency, IAM and security) ---------------------------------------------------
def _statements(doc: str) -> dict:
    docs = _blocks("iam.tf", "data", "aws_iam_policy_document")
    return {s["sid"]: (set(s["actions"]), s["resources"]) for s in docs[doc]["statement"]}


SESSIONS, CREDENTIALS = '${aws_dynamodb_table.main["sessions"].arn}', '${aws_dynamodb_table.main["credentials"].arn}'


def test_each_role_has_only_what_its_code_uses():
    web, worker = _statements("web"), _statements("worker")
    assert web["Sessions"] == ({"dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem"}, [SESSIONS])
    assert web["CredentialsPutAndDelete"] == ({"dynamodb:PutItem", "dynamodb:DeleteItem"}, [CREDENTIALS])  # never read
    assert worker["SessionsSweep"] == ({"dynamodb:Scan", "dynamodb:DeleteItem"}, [SESSIONS])
    assert worker["CredentialsReadAndDelete"] == ({"dynamodb:GetItem", "dynamodb:DeleteItem", "dynamodb:ConditionCheckItem"}, [CREDENTIALS])
    assert "s3:PutObject" in web["StagedFiles"][0] and "s3:PutObject" not in worker["StagedFiles"][0]  # only the web app adds files
    # the read-only CollectionSpace accounts' secrets: the web app reads those, one per museum, and nothing else may
    assert web["ReaderSecrets"] == ({"secretsmanager:GetSecretValue"}, "${[for secret in aws_secretsmanager_secret.reader : secret.arn]}")
    others = {**_statements("task_common"), **worker}
    assert not any(a.startswith("secretsmanager:") for actions, _ in others.values() for a in actions)
    roles = _blocks("iam.tf", "resource", "aws_iam_role_policy")
    assert roles["web"]["policy"] == "${data.aws_iam_policy_document.web.json}" and roles["web"]["role"] == "${aws_iam_role.web.id}"
    assert roles["worker"]["policy"] == "${data.aws_iam_policy_document.worker.json}" and roles["worker"]["role"] == "${aws_iam_role.worker.id}"
    for doc in ("web", "worker"):
        source = _blocks("iam.tf", "data", "aws_iam_policy_document")[doc]["source_policy_documents"]
        assert source == ["${data.aws_iam_policy_document.task_common.json}"]


def test_the_roles_match_what_the_code_calls():
    """The policy lists above are what the code needs: the web app never reads a job's sign-in, and the worker never
    reads or writes a session or saves a sign-in. If this fails, the code changed and iam.tf must follow."""
    package = Path(appmod.__file__).parent
    web_code = (package / "app.py").read_text() + (package / "thumbnails.py").read_text()
    worker_code = (package / "worker.py").read_text()
    assert "get_credential(" not in web_code and "claim_job(" not in web_code
    for call in ("put_session(", "get_session(", "update_session", "touch_session(", "put_credential(", "queue_with_credential(",
                 "presign_upload(", "store_thumbnail(", "put_bytes("):
        assert call not in worker_code, call


def test_no_role_can_delete_read_or_replace_audit_records():
    everything = {**{f"common:{k}": v for k, v in _statements("task_common").items()},
                  **{f"web:{k}": v for k, v in _statements("web").items()},
                  **{f"worker:{k}": v for k, v in _statements("worker").items()}}
    for sid, (actions, resources) in everything.items():
        assert not any(a.endswith("*") for a in actions), sid  # no wildcards
        if actions & {"s3:GetObject", "s3:GetObjectVersion", "s3:DeleteObject", "s3:DeleteObjectVersion"}:
            assert resources == ["${local.staged_objects}"], sid  # staged files only, never audit files
        if any("audit" in r for r in resources):
            assert actions in ({"dynamodb:PutItem"}, {"s3:PutObject", "s3:PutObjectRetention"}), sid  # the audit log is add-only
        assert "s3:BypassGovernanceRetention" not in actions, sid  # no role can shorten or remove an audit file's lock
    assert _local("iam.tf", "staged_objects") == "${aws_s3_bucket.staging.arn}/staging/*"
    assert _local("iam.tf", "audit_objects") == "${aws_s3_bucket.staging.arn}/audit/*"


def test_lifecycle_rules_keep_audit_versions_and_clear_staged_ones():
    rules = {r["id"]: r for r in _blocks("s3.tf", "resource", "aws_s3_bucket_lifecycle_configuration")["staging"]["rule"]}
    audit, staged = rules["expire-audit-detail"], rules["remove-deleted-versions"]
    assert audit["filter"][0]["prefix"] == "audit/" and audit["expiration"][0]["days"] == 365
    assert audit["noncurrent_version_expiration"][0]["noncurrent_days"] == 365
    assert staged["filter"][0]["prefix"] == "staging/" and staged["noncurrent_version_expiration"][0]["noncurrent_days"] == 1


def test_object_lock_is_turned_on_in_place_with_no_default_retention():
    """Design (Retention and audit, Tamper resistance): Object Lock comes from its own resource, only with
    audit_object_lock; object_lock_enabled on the bucket would replace it, and a default retention would lock staged
    uploads too. The app's retention (Storage.AUDIT_RETENTION_DAYS) ends within the audit files' lifecycle rule."""
    bucket = _blocks("s3.tf", "resource", "aws_s3_bucket")["staging"]
    assert "object_lock_enabled" not in bucket
    lock = _blocks("s3.tf", "resource", "aws_s3_bucket_object_lock_configuration")["staging"]
    assert lock["count"] == "${var.audit_object_lock ? 1 : 0}" and lock["object_lock_enabled"] == "Enabled"
    assert "rule" not in lock
    rules = {r["id"]: r for r in _blocks("s3.tf", "resource", "aws_s3_bucket_lifecycle_configuration")["staging"]["rule"]}
    assert Storage.AUDIT_RETENTION_DAYS <= rules["expire-audit-detail"]["expiration"][0]["days"]
    assert _local("ecs.tf", "app_environment")["BMU_AUDIT_OBJECT_LOCK"] == "${tostring(var.audit_object_lock)}"


def test_the_audit_trail_records_writes_to_the_audit_log_out_of_the_task_roles_reach():
    """Design (Retention and audit, Tamper resistance): with audit_trail, the BMU's own CloudTrail trail records every
    write (data events, no management events) to the audit table and to audit/ in the staging bucket, into a bucket
    the web and worker roles can't reach. Its name is the one the deployer policy's AuditTrail statement allows."""
    trail = _blocks("trail.tf", "resource", "aws_cloudtrail")["audit"]
    assert trail["count"] == "${var.audit_trail ? 1 : 0}" and "event_selector" not in trail
    assert trail["is_multi_region_trail"] is False and trail["include_global_service_events"] is False
    assert trail["enable_log_file_validation"] is True
    selectors = {s["name"]: {f["field"]: f for f in s["field_selector"]} for s in trail["advanced_event_selector"]}
    assert set(selectors) == {"Writes to the audit files", "Writes to the audit table"}
    for fields in selectors.values():
        assert fields["eventCategory"]["equals"] == ["Data"] and fields["readOnly"]["equals"] == ["false"]
    assert selectors["Writes to the audit files"]["resources.ARN"]["starts_with"] == ["${local.audit_files_prefix}"]
    assert _local("trail.tf", "audit_files_prefix") == "arn:${local.partition}:s3:::${local.staging_bucket}/audit/"
    assert selectors["Writes to the audit table"]["resources.ARN"]["equals"] == ["${local.audit_table_arn}"]
    assert _local("trail.tf", "audit_table_arn").endswith(":table/${local.name}-audit")
    assert "audit" in _local("dynamodb.tf", "tables")  # the table the selector names, bmu-<env>-audit

    assert _local("trail.tf", "audit_trail_name") == "${local.name}-audit"
    policy = json.loads((DEPLOY / "iam" / "bmu-deployer-policy.json").read_text())
    allowed = next(s for s in policy["Statement"] if s["Sid"] == "AuditTrail")
    assert allowed["Resource"] == ["arn:aws:cloudtrail:us-west-2:*:trail/bmu-@ENV@-audit"]
    assert {"cloudtrail:CreateTrail", "cloudtrail:PutEventSelectors", "cloudtrail:StartLogging"} <= set(allowed["Action"])

    assert "audit_trail" not in (DEPLOY / "terraform" / "app" / "iam.tf").read_text()  # no grant to either task role
    bucket_policy = _blocks("trail.tf", "data", "aws_iam_policy_document")["audit_trail_bucket"]
    deny = next(s for s in bucket_policy["statement"] if s.get("sid") == "NotTheTaskRoles")
    assert deny["effect"] == "Deny" and deny["actions"] == ["s3:*"]
    assert deny["principals"][0]["identifiers"] == ["${aws_iam_role.web.arn}", "${aws_iam_role.worker.arn}"]
    writes = next(s for s in bucket_policy["statement"] if s.get("sid") == "CloudTrailWrite")
    assert writes["principals"][0]["identifiers"] == ["cloudtrail.amazonaws.com"]
    assert any(c["variable"] == "aws:SourceArn" and c["values"] == ["${local.audit_trail_arn}"] for c in writes["condition"])


def test_the_reader_accounts_secret_is_created_empty_and_only_named_in_the_settings():
    """Design (Roles, The read-only service account): Terraform makes the secret but never its value, so the
    password is not in the code or in Terraform's state; the app is told only which secret to read."""
    text = (APP / "secrets.tf").read_text()
    reader = _blocks("secrets.tf", "resource", "aws_secretsmanager_secret")["reader"]
    assert reader["name"] == "${local.name}/cspace-reader/${each.key}" and reader["for_each"] == "${var.tenants}"  # one per museum
    assert "aws_secretsmanager_secret_version" not in "".join(p.read_text() for p in APP.glob("*.tf"))
    assert "secret_string" not in text
    env = _local("ecs.tf", "app_environment")
    assert "aws_secretsmanager_secret.reader" in env["BMU_READER_SECRET_IDS"]
    assert "BMU_READER_USER" not in env and "BMU_READER_PASSWORD" not in env
    assert "reader.py" not in (Path(appmod.__file__).parent / "worker.py").read_text()  # the worker never uses it


def test_what_the_app_writes_to_s3_names_the_staging_key_as_the_bucket_policy_requires(settings, aws):
    """The bucket refuses a PutObject without SSE-KMS and the staging key (s3.tf: StringNotEqualsIfExists also
    refuses a request that names neither). Thumbnails and audit detail are written by the app itself."""
    policy = (APP / "s3.tf").read_text()
    # The third is the upload address rule's aws:SourceVpce (front_door alb), which isn't about encryption.
    assert policy.count("StringNotEqualsIfExists") == 3 and "OnlyKmsEncryptedUploads" in policy and "OnlyTheStagingKeyOf" in policy
    sent = []
    for key_id in (None, "arn:aws:kms:us-west-2:111122223333:key/abc"):
        settings.s3_kms_key_id = key_id
        storage = Storage(settings)
        storage.s3 = type("S3", (), {"put_object": lambda self, **kw: sent.append(kw)})()
        storage.put_bytes("staging/pahma/j/00001/thumb-x", b"jpeg", "image/jpeg")
    assert "ServerSideEncryption" not in sent[0]  # locally: no key, plain upload
    assert sent[1]["ServerSideEncryption"] == "aws:kms" and sent[1]["SSEKMSKeyId"] == "arn:aws:kms:us-west-2:111122223333:key/abc"
    assert "put_object(" not in (Path(appmod.__file__).parent / "storage.py").read_text().replace("self.s3.put_object(Bucket=self.s.s3_bucket, Key=key, Body=data, ContentType=content_type, **extra)", "")


# ---- several museums (design: One deployment for several museums) ---------------------------------------------------
def test_each_museum_has_its_staging_key_limited_to_its_objects():
    key = _blocks("kms.tf", "resource", "aws_kms_key")["staging"]
    assert key["for_each"] == "${var.tenants}" and key["policy"] == "${data.aws_iam_policy_document.staging_key[each.key].json}"
    assert _blocks("kms.tf", "resource", "aws_kms_alias")["staging"]["name"] == "alias/${local.name}-staging-${each.key}"
    doc = _blocks("kms.tf", "data", "aws_iam_policy_document")["staging_key"]
    deny = next(s for s in doc["statement"] if s.get("effect") == "Deny")
    assert deny["principals"] == [{"type": "AWS", "identifiers": ["*"]}]
    assert {"kms:Decrypt", "kms:GenerateDataKey*", "kms:Encrypt", "kms:ReEncrypt*"} == set(deny["actions"])
    # StringNotLike: a request whose context isn't one of the museum's objects, or has none (not through S3), is refused
    assert deny["condition"] == [{"test": "StringNotLike", "variable": "kms:EncryptionContext:aws:s3:arn",
                                  "values": "${local.museum_objects[each.key]}"}]
    objects = _local("kms.tf", "museum_objects")
    assert "${local.staging_bucket}/staging/${m}/*" in objects and "${local.staging_bucket}/audit/${m}/*" in objects
    # S3 Bucket Keys off: the encryption context is each object's ARN, and CloudTrail records each file's use
    sse = _blocks("s3.tf", "resource", "aws_s3_bucket_server_side_encryption_configuration")["staging"]["rule"][0]
    assert sse["bucket_key_enabled"] is False and "kms_master_key_id" not in sse["apply_server_side_encryption_by_default"][0]


def test_the_bucket_takes_each_museums_files_only_under_its_prefixes_with_its_key():
    doc = _blocks("s3.tf", "data", "aws_iam_policy_document")["staging_bucket"]
    prefixes = next(s for s in doc["statement"] if s["sid"] == "OnlyTheMuseumsPrefixes")
    assert prefixes["effect"] == "Deny" and prefixes["actions"] == ["s3:PutObject"]
    assert "/staging/${m}/*" in prefixes["not_resources"] and "/audit/${m}/*" in prefixes["not_resources"]
    per_museum = doc["dynamic"][0]["statement"]
    assert per_museum["for_each"] == "${var.tenants}"
    content = per_museum["content"][0]
    assert content["resources"] == ["${aws_s3_bucket.staging.arn}/staging/${statement.key}/*",
                                    "${aws_s3_bucket.staging.arn}/audit/${statement.key}/*"]
    assert content["condition"][0]["values"] == ["${aws_kms_key.staging[statement.key].arn}"]
    assert _statements("task_common")["StagingKeys"][1] == "${[for key in aws_kms_key.staging : key.arn]}"


def test_storage_writes_only_where_the_bucket_policy_allows():
    """The bucket allows writes only under staging/<museum>/ and audit/<museum>/ (above); Storage refuses any other
    key before asking S3 (storage.py, _kms_key)."""
    storage = (Path(appmod.__file__).parent / "storage.py").read_text()
    assert 'f"staging/{tenant}/' in storage and 'f"audit/{tenant}/' in storage


def test_what_terraform_passes_is_what_the_app_reads(monkeypatch):
    """BMU_TENANTS, BMU_S3_KMS_KEY_IDS and BMU_READER_SECRET_IDS are JSON objects (jsonencode in ecs.tf), read into
    Settings' dicts; with them, every museum has its server, key and secret, with nothing to fall back on."""
    tenants = {"bampfa": "https://bampfa.qa.collectionspace.org", "pahma": "https://pahma.qa.collectionspace.org"}
    monkeypatch.setenv("BMU_TENANTS", json.dumps(tenants))
    monkeypatch.setenv("BMU_S3_KMS_KEY_IDS", json.dumps({m: f"arn:aws:kms:us-west-2:111122223333:key/{m}" for m in tenants}))
    monkeypatch.setenv("BMU_READER_SECRET_IDS", json.dumps({m: f"arn:aws:secretsmanager:us-west-2:111122223333:secret:r-{m}" for m in tenants}))
    settings = Settings(_env_file=None)
    assert settings.museums() == tenants
    assert settings.kms_key_for("bampfa").endswith("key/bampfa") and settings.reader_secret_for("pahma").endswith("r-pahma")
    assert settings.s3_kms_key_id is None and settings.reader_secret_id is None


def test_each_museum_in_the_settings_has_a_configuration():
    for conf in (DEPLOY / "environments").glob("*.conf"):
        if conf.name.endswith(".local.conf"):
            continue  # never read: not committed, and may hold an account number
        lines = conf.read_text().splitlines()
        if any(l.startswith("SIMULATED_CSPACE=true") for l in lines):
            line = "CSPACE_TENANTS=pahma=simulator"  # the simulator is PAHMA alone (deploy/aws.sh); CSPACE_TENANTS is ignored
        elif any(l.startswith("SETTINGS=ssm") for l in lines) and not any(l.startswith("CSPACE_TENANTS=") for l in lines):
            continue  # production's museums are in SSM only (ucb-prod.conf); ./bmu aws checks them there (read_museums)
        else:
            line = next(l for l in lines if l.startswith("CSPACE_TENANTS="))
        for entry in line.split("=", 1)[1].strip('"').split():
            museum = entry.split("=", 1)[0]
            assert (Path(appmod.__file__).parent / "tenants" / f"{museum}.yaml").exists(), (conf.name, museum)


def _split_policy():
    import importlib.util
    spec = importlib.util.spec_from_file_location("split_policy", DEPLOY / "iam" / "split-policy.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Every committed environment's, production's (ucb-prod.conf) among them (PA2).
POLICY_ENVS = sorted(set(_split_policy().committed_envs()) | {"qa", "prod"})


@pytest.mark.parametrize("env", POLICY_ENVS)
def test_the_deployer_policy_fits_in_three_managed_policies_each_with_the_region_deny(env):
    sp = _split_policy()
    policy = sp.render(sp.POLICY, env)
    parts = sp.split(policy)
    assert 1 < len(parts) <= 3
    assert all(sp.size(p) <= 6144 and p["Statement"][0]["Sid"] == "OnlyItsRegion" for p in parts)
    together = [s for p in parts for s in p["Statement"][1:]]
    assert sorted(s["Sid"] for s in together) == sorted(s["Sid"] for s in policy["Statement"][1:])  # each once
    assert len({s["Sid"] for s in policy["Statement"]}) == len(policy["Statement"])


def test_the_deployer_policy_names_no_account_or_network_and_limits_writes_to_the_bmu():
    text = (DEPLOY / "iam" / "bmu-deployer-policy.json").read_text()
    assert not re.search(r"\d{12}|\b(vpc|subnet|rtb|sg)-[0-9a-f]{8,}\b", text)  # the repository is public
    policy = json.loads(text)
    for st in policy["Statement"]:
        resources = st["Resource"] if isinstance(st["Resource"], list) else [st["Resource"]]
        assert "serena" not in json.dumps(st), st["Sid"]  # a separate policy, not Serena's
        for r in resources:
            # A named resource is the environment's own; the other forms are limited by tag or are generated IDs
            # (README.md), and the state bucket is shared, each environment writing only its own key (below).
            assert r == "*" or "bmu-@ENV@" in r or ":log-group:/bmu/@ENV@/" in r or re.search(r":log-group:/pipeline/bmu-ucb-@ENV@(:\*)?$", r) or r in ("arn:aws:s3:::bmu-tfstate-*", "arn:aws:s3:::bmu-tfstate-*/bmu/@ENV@/*") or r.endswith((
                ":vpc/*", ":route-table/*", ":security-group/*", ":security-group-rule/*", ":vpc-endpoint/*",
                ":certificate/*", "/managedruleset/*/*", ":key/*")), (st["Sid"], r)
    assert "cloudfront" not in text  # no CloudFront in UC Berkeley's account (BQ6): the load balancer is the front door
    # No Route 53 or Cloud Map, but the region Deny's exemption: Operations handles DNS (BQ32), and only the simulator
    # needs them, which the rehearsal's role alone gets (bmu-simulator-dns-policy.json). The exemption allows nothing.
    for st in policy["Statement"][1:]:
        assert not any(a.startswith(("route53:", "servicediscovery:")) for a in st["Action"]), st["Sid"]
    assert _local("versions.tf", "name") == "bmu-${var.env_name}"  # every name the policy allows starts bmu-<env>


def test_the_deployer_reads_only_its_pipelines_build_logs():
    # PipelineLogsRead (as Serena's): the deployer reads the plan a reviewer approves, in the log group of its UC Berkeley
    # environment's pipeline, ucb-<BMU_ENV_NAME>, and can't write to it or delete it (it isn't under /bmu/<env>/).
    policy = json.loads((DEPLOY / "iam" / "bmu-deployer-policy.json").read_text())
    st = next(s for s in policy["Statement"] if s["Sid"] == "PipelineLogsRead")
    assert st["Action"] == ["logs:FilterLogEvents", "logs:GetLogEvents"]
    assert _resources(st) == ["arn:aws:logs:*:*:log-group:/pipeline/bmu-ucb-@ENV@", "arn:aws:logs:*:*:log-group:/pipeline/bmu-ucb-@ENV@:*"]
    assert 'name              = "/pipeline/bmu-${var.environment}"' in (DEPLOY / "terraform" / "pipeline" / "build.tf").read_text()
    for name, env in (("ucb-qa", "qa"), ("ucb-prod", "prod")):  # the pipeline's environment is ucb-<BMU_ENV_NAME>
        assert re.search(rf"^BMU_ENV_NAME={env}\b", (DEPLOY / "environments" / f"{name}.conf").read_text(), re.M), name


def _resources(st):
    return st["Resource"] if isinstance(st["Resource"], list) else [st["Resource"]]


def test_each_environments_policy_reaches_only_its_own_names_tags_and_state():
    """PA2 (decided 30 November 2026): QA's roles can't change production's resources, settings, state, secrets or keys,
    nor production's QA's. Each name the policy allows is bmu-<env> or starts bmu-<env>- or bmu-<env>/ (no environment's
    name has a hyphen, so no other environment's names start that way), and every tag condition names the
    environment too."""
    sp = _split_policy()
    for env, other in (("qa", "prod"), ("prod", "qa")):
        policy = sp.render(sp.POLICY, env)
        assert "bmu-*" not in json.dumps(policy) and "/bmu/*" not in json.dumps(policy)
        assert f"bmu-{other}" not in json.dumps(policy) and f"/bmu/{other}/" not in json.dumps(policy)
        for st in policy["Statement"][1:]:
            for r in _resources(st):
                name = r.split(":", 5)[-1]
                if "bmu" in name and r != "arn:aws:s3:::bmu-tfstate-*":
                    assert re.search(rf"(^|[/:])(bmu-{env}([-/:]|$)|bmu/{env}/|aws-waf-logs-bmu-{env}(:|$)|/pipeline/bmu-ucb-{env}(:|$)|bmu-tfstate-\*/bmu/{env}/)", name), (env, st["Sid"], r)
            for op in st.get("Condition", {}).values():
                for key in [k for k in op if k.endswith("Tag/project")]:
                    assert op[key.replace("project", "environment")] == env, (env, st["Sid"])
        writes = [st for st in policy["Statement"][1:] if any(r.startswith("arn:aws:s3:::bmu-tfstate-") for r in _resources(st))]
        for st in writes:  # the shared state bucket: its own key's objects; the bucket itself is only read
            for action in st["Action"]:
                assert action.startswith(("s3:Get", "s3:List")) or _resources(st) == [f"arn:aws:s3:::bmu-tfstate-*/bmu/{env}/*"], (st["Sid"], action)
    assert sp.committed_envs() and all(sp.ENV_NAME.match(e) for e in sp.committed_envs())


@pytest.mark.parametrize("env", ["qa", "prod"])
def test_the_deployer_policy_allows_the_load_balancer_its_exact_name(env):
    """The load balancer is named bmu-<env> exactly (alb.tf: local.name), with no suffix, so a pattern bmu-<env>-*
    misses it and its listeners: production's first deploy was refused CreateLoadBalancer (December 3, 2026)."""
    import fnmatch
    sp = _split_policy()
    policy = sp.render(sp.POLICY, env)
    arn = "arn:aws:elasticloadbalancing:us-west-2:111122223333:"
    names = {
        "elasticloadbalancing:CreateLoadBalancer": f"{arn}loadbalancer/app/bmu-{env}/50dc6c495c0c9188",
        "elasticloadbalancing:CreateListener": f"{arn}listener/app/bmu-{env}/50dc6c495c0c9188/f2f7dc8efc522ab2",
        "elasticloadbalancing:CreateTargetGroup": f"{arn}targetgroup/bmu-{env}-web/73e2d6bc24d8a067",
        "elasticloadbalancing:ModifyLoadBalancerAttributes": f"{arn}loadbalancer/app/bmu-{env}/50dc6c495c0c9188",
        "wafv2:AssociateWebACL": f"{arn}loadbalancer/app/bmu-{env}/50dc6c495c0c9188",
    }
    for action, resource in names.items():
        allowed = [st for st in policy["Statement"][1:] if st["Effect"] == "Allow" and action in st["Action"]
                   and any(fnmatch.fnmatchcase(resource, r) for r in _resources(st))]
        assert allowed, (env, action, resource)
    assert 'name               = local.name' in (DEPLOY / "terraform" / "app" / "alb.tf").read_text()


@pytest.mark.parametrize("name", ["qa-x", "tfstate", "Qa", "q", "a" * 17])
def test_a_name_that_could_reach_another_environments_resources_gets_no_policy(name):
    sp = _split_policy()
    with pytest.raises(ValueError, match="can't name an environment's policy"):
        sp.render(sp.POLICY, name)


def test_every_terraform_root_refuses_the_names_split_policy_refuses():
    """The same rule in aws.sh, split-policy.py and each root's env_name validation."""
    rule = 'can(regex("^[a-z][a-z0-9]{1,15}$", var.env_name)) && var.env_name != "tfstate"'
    for f in ("app/variables.tf", "registry/main.tf", "pipeline/variables.tf", "rehearsal/variables.tf"):
        assert rule in (DEPLOY / "terraform" / f).read_text(), f
    assert '[[ "$BMU_ENV_NAME" =~ ^[a-z][a-z0-9]{1,15}$ ]] && [ "$BMU_ENV_NAME" != tfstate ]' in (DEPLOY / "aws.sh").read_text()
    assert _split_policy().ENV_NAME.pattern == "^[a-z][a-z0-9]{1,15}$" and _split_policy().RESERVED == {"tfstate"}


# What AmazonECSTaskExecutionRolePolicy, attached to the execution role, allows (AWS managed; iam.tf).
ECS_EXECUTION_ACTIONS = {"ecr:GetAuthorizationToken", "ecr:BatchCheckLayerAvailability", "ecr:GetDownloadUrlForLayer",
                         "ecr:BatchGetImage", "logs:CreateLogStream", "logs:PutLogEvents"}


def _app_role_actions() -> set[str]:
    """Every action the web and worker roles are given: their own statements (iam.tf), and what the key policies grant
    them by name (kms.tf), which their permissions boundary limits too."""
    iam_tf = (DEPLOY / "terraform" / "app" / "iam.tf").read_text()
    actions = set(re.findall(r'"((?:dynamodb|s3|kms|secretsmanager):[A-Za-z]+)"', iam_tf))
    kms_tf = (DEPLOY / "terraform" / "app" / "kms.tf").read_text()
    for statement in re.split(r"\n  statement \{", kms_tf):
        if re.search(r"aws_iam_role\.(web|worker)\.arn", statement) and 'effect    = "Deny"' not in statement:
            for listed in re.findall(r"actions\s*=\s*\[([^\]]*)\]", statement):  # not the condition keys
                actions |= set(re.findall(r'"(kms:[A-Za-z]+)"', listed))
    return actions | ECS_EXECUTION_ACTIONS


@pytest.mark.parametrize("env", ["qa", "prod"])
def test_the_app_roles_boundary_allows_what_they_use_in_their_own_environment_only(env):
    """PA2: whatever a deployer writes into a bmu-<env>-* role, the boundary keeps it to that environment's tables,
    buckets, keys, secrets, images and logs; and it allows everything the app's roles are given."""
    sp = _split_policy()
    boundary = sp.render(sp.BOUNDARY_POLICY, env)
    allowed = {a for st in boundary["Statement"] for a in st["Action"]}
    assert all(st["Effect"] == "Allow" for st in boundary["Statement"])
    assert sorted(_app_role_actions() - allowed) == []
    assert not any(a.startswith(("iam:", "sts:")) or "*" in a for a in allowed)  # no way to widen itself
    other = "prod" if env == "qa" else "qa"
    for st in boundary["Statement"]:
        for r in _resources(st):
            assert r == "*" and st["Action"] == ["ecr:GetAuthorizationToken"] or f"bmu-{env}" in r or f"/bmu/{env}/" in r or (
                r.endswith(":key/*") and st["Condition"]["StringEquals"]["aws:ResourceTag/environment"] == env), (st["Sid"], r)
    assert f"bmu-{other}" not in json.dumps(boundary) and sp.size(boundary) <= 6144


def test_the_deployer_changes_a_role_only_with_its_environments_boundary():
    """CreateRole, PutRolePolicy, AttachRolePolicy and PutRolePermissionsBoundary need the role's boundary to be
    rtl-Bmu<Env>RoleBoundary, the name Terraform (app/iam.tf) and the rehearsal (rehearsal/deployer.tf) use, and nothing
    may remove it."""
    sp = _split_policy()
    policy = sp.render(sp.POLICY, "qa")
    boundary_arn = "arn:aws:iam::*:policy/rtl-BmuQaRoleBoundary"
    for st in policy["Statement"][1:]:
        writes = {"iam:CreateRole", "iam:PutRolePolicy", "iam:AttachRolePolicy", "iam:PutRolePermissionsBoundary"} & set(st["Action"])
        if writes:
            assert st["Condition"]["ArnEquals"]["iam:PermissionsBoundary"] == boundary_arn, st["Sid"]
        assert "iam:DeleteRolePermissionsBoundary" not in st["Action"] and not any(
            a.startswith(("iam:CreatePolicy", "iam:DeletePolicy", "iam:SetDefaultPolicyVersion")) for a in st["Action"]), st["Sid"]
    name = "rtl-Bmu${title(var.env_name)}RoleBoundary"
    assert f"policy/{name}" in (DEPLOY / "terraform" / "app" / "iam.tf").read_text()
    assert f'name   = "{name}"' in (DEPLOY / "terraform" / "rehearsal" / "deployer.tf").read_text()
    assert sp.main(["--env", "devqar", "--boundary-json"]) == 0


def test_every_environment_deployed_with_the_deployer_policy_sets_its_roles_boundary():
    for conf in (DEPLOY / "environments").glob("*.conf"):
        text = conf.read_text()
        if conf.name.endswith(".local.conf"):
            continue
        uses_policy = re.search(r"^(REHEARSAL=true|SETTINGS=ssm)\b", text, re.M)
        assert bool(uses_policy) == bool(re.search(r"^ROLE_BOUNDARY=true\b", text, re.M)), conf.name


def test_the_simulators_dns_policy_is_only_route53_and_cloud_map():
    policy = json.loads((DEPLOY / "iam" / "bmu-simulator-dns-policy.json").read_text())
    for st in policy["Statement"]:
        assert st["Effect"] == "Allow" and st["Resource"] == "*", st["Sid"]
        assert all(a.startswith(("route53:", "servicediscovery:")) for a in st["Action"]), st["Sid"]


def test_the_rehearsal_gets_the_parts_operations_attaches_and_never_museum_data(capsys):
    sp = _split_policy()
    assert sp.main(["--env", "devqar", "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert [json.loads(p) for p in printed] == sp.split(sp.render(sp.POLICY, "devqar"))
    aws_sh = (DEPLOY / "aws.sh").read_text()
    assert aws_sh.count('split-policy.py --env "$BMU_ENV_NAME" --json') == 2 and "split-policy.py --json" not in aws_sh
    for conf in (DEPLOY / "environments").glob("*.conf"):
        text = conf.read_text()
        if not conf.name.endswith(".local.conf") and re.search(r"^REHEARSAL=true", text, re.M):
            assert re.search(r"^SIMULATED_CSPACE=true", text, re.M) and not re.search(r"^PROTECT_DATA=true", text, re.M), conf.name
            profile = re.search(r"^AWS_PROFILE=(\S+)", text, re.M).group(1)
            assert profile != re.search(r"^ADMIN_PROFILE=(\S+)", text, re.M).group(1)  # the deployer isn't the administrator


SAMPLE_AWS_CONFIG = """\
[profile admin-sso]
sso_session = campus
sso_account_id = 111111111111
sso_role_name = Developer

[sso-session campus]
sso_start_url = https://example.awsapps.com/start
sso_region = us-west-2

[profile deployer]
role_arn = arn:aws:iam::111111111111:role/deployer
source_profile = admin-sso

[profile old-style]
sso_start_url = https://example.awsapps.com/start
sso_region = us-west-2
sso_account_id = 111111111111
sso_role_name = Developer

[profile old-style-deployer]
role_arn = arn:aws:iam::111111111111:role/deployer
source_profile = old-style
"""


@pytest.mark.skipif(not shutil.which("aws"), reason="needs the AWS CLI, which reads the sample configuration")
@pytest.mark.parametrize(("profile", "hint"), [
    ("deployer", "aws sso login --sso-session campus"),  # a role through a profile on an SSO session (UC Berkeley's)
    ("admin-sso", "aws sso login --sso-session campus"),
    ("old-style-deployer", "aws sso login --profile old-style"),  # a role through a profile with its own SSO settings
    ("old-style", "aws sso login --profile old-style"),
    ("missing", "aws sso login --profile missing"),
])
def test_the_sign_in_hint_names_what_signs_in(tmp_path, profile, hint):
    """aws.sh's "Not signed in" message: aws sso login --profile fails for a profile that takes a role from another."""
    function = _aws_sh_functions("sso_profile", "sign_in_hint")
    (tmp_path / "config").write_text(SAMPLE_AWS_CONFIG)
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "AWS_PROFILE": profile,
           "AWS_CONFIG_FILE": str(tmp_path / "config"), "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / "credentials")}
    out = subprocess.run(["bash", "-c", f"{function}\nsign_in_hint"], env=env, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == hint


def _aws_sh_functions(*names):
    script = (DEPLOY / "aws.sh").read_text()
    return "".join(re.search(rf"^{n}\(\) \{{(?: [^\n]*\}}\n|\n.*?^\}}\n)", script, re.S | re.M).group(0) for n in names)


def _sso_cache(home, key, expires, refresh=False):
    """A made-up token file where the SDKs look for one: ~/.aws/sso/cache/<sha1(key)>.json."""
    cache = home / ".aws" / "sso" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    token = {"accessToken": "made-up", "expiresAt": expires.strftime("%Y-%m-%dT%H:%M:%SZ")}
    if refresh:
        token["refreshToken"] = "made-up"
    (cache / (hashlib.sha1(key.encode()).hexdigest() + ".json")).write_text(json.dumps(token))


@pytest.mark.skipif(not shutil.which("aws"), reason="needs the AWS CLI, which reads the sample configuration")
@pytest.mark.parametrize(("profile", "token", "signed_in"), [
    ("deployer", None, False),  # aws sso logout with the role's credentials still cached: the hint, not terraform init
    ("deployer", ("campus", 1, False), True),
    ("deployer", ("campus", -1, False), False),  # expired
    ("deployer", ("campus", -1, True), True),  # expired, but the SDK renews it with the refresh token
    ("old-style-deployer", None, False),
    ("old-style-deployer", ("https://example.awsapps.com/start", 1, False), True),
    ("old-style-deployer", ("https://example.awsapps.com/start", -1, True), False),  # no sso-session: no renewing
])
def test_cached_role_credentials_without_an_sso_token_are_not_signed_in(tmp_path, profile, token, signed_in):
    """aws.sh's check_account: sts passes on the CLI's cached role credentials, but Terraform needs the SSO token."""
    (tmp_path / "config").write_text(SAMPLE_AWS_CONFIG)
    if token:
        key, hours, refresh = token
        _sso_cache(tmp_path, key, datetime.now(timezone.utc) + timedelta(hours=hours), refresh)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "aws"  # answers sts as cached credentials would; everything else is the real CLI
    fake.write_text(f'#!/bin/bash\ncase "$*" in *"sts get-caller-identity"*) echo 111111111111 ;; '
                    f'*) exec {shutil.which("aws")} "$@" ;; esac\n')
    fake.chmod(0o755)
    env = {"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(tmp_path), "AWS_PROFILE": profile,
           "AWS_CONFIG_FILE": str(tmp_path / "config"), "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / "credentials")}
    functions = _aws_sh_functions("die", "aws_", "sso_profile", "missing_profile", "sign_in_hint", "sso_token_ok",
                                  "signed_in_as", "signed_in_account", "check_account")
    out = subprocess.run(["bash", "-c", f"ENV=ucb-qa AWS_REGION=us-west-2 ACCOUNT_ID=111111111111\n{functions}\n"
                          "check_account && echo signed-in"], env=env, capture_output=True, text=True)
    if signed_in:
        assert out.returncode == 0 and out.stdout.strip() == "signed-in", out.stderr
    else:
        hint = "aws sso login --sso-session campus" if profile == "deployer" else "aws sso login --profile old-style"
        assert out.returncode == 1 and out.stderr.strip() == f"Not signed in to AWS for 'ucb-qa'. Run: {hint}"
        assert "made-up" not in out.stdout + out.stderr


@pytest.mark.skipif(not shutil.which("aws"), reason="needs the AWS CLI, which reads the sample configuration")
@pytest.mark.parametrize(("profile", "missing"), [
    ("bmu-prod-deploy", "bmu-prod-deploy"),  # Operations' alone: signing in can't help anyone else
    ("orphan", "gone"),  # the profile is there, but not the one it takes its role from
])
def test_a_missing_profile_is_not_reported_as_not_signed_in(tmp_path, profile, missing):
    """The real AWS CLI fails on a profile it can't find before it calls AWS, so this needs no network."""
    (tmp_path / "config").write_text(SAMPLE_AWS_CONFIG + "\n[profile orphan]\n"
                                     "role_arn = arn:aws:iam::111111111111:role/deployer\nsource_profile = gone\n")
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "AWS_PROFILE": profile,
           "AWS_CONFIG_FILE": str(tmp_path / "config"), "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / "credentials")}
    functions = _aws_sh_functions("die", "aws_", "sso_profile", "missing_profile", "sign_in_hint", "sso_token_ok",
                                  "signed_in_account")
    out = subprocess.run(["bash", "-c", f"set -euo pipefail\nENV=ucb-prod AWS_REGION=us-west-2\n{functions}\n"
                          "signed_in_account"], env=env, capture_output=True, text=True)
    assert out.returncode == 1 and out.stdout == ""
    assert out.stderr.startswith(f"No AWS profile '{missing}' on this computer") and "'ucb-prod' needs it" in out.stderr
    assert "Not signed in" not in out.stderr and "sso login" not in out.stderr


def _shell_words(aws_sh: str, variable: str) -> set[str]:
    """The words of a "VARIABLE=..." list in deploy/aws.sh, which may continue over several lines."""
    match = re.search(rf'^{variable}="([^"]*)"', aws_sh, re.MULTILINE)
    assert match, f"{variable} isn't in deploy/aws.sh"
    return set(match.group(1).split())


def test_every_setting_is_either_in_ssm_or_in_the_files():
    """With SETTINGS=ssm (design: Deploys, BP4), load_env reads every setting from SSM but the few that say how to reach
    the account: a new setting must be listed in SSM_SETTINGS or FILE_SETTINGS, or an environment that keeps its
    settings in SSM would never get it."""
    aws_sh = (DEPLOY / "aws.sh").read_text()
    in_ssm, in_files = _shell_words(aws_sh, "SSM_SETTINGS"), _shell_words(aws_sh, "FILE_SETTINGS")
    in_ssm_only = _shell_words(aws_sh, "PIPELINE_SETTINGS")  # written by commands, never pushed from the files
    assert in_ssm & in_files == set() and in_ssm_only & (in_ssm | in_files) == set()
    load_env = aws_sh[aws_sh.index("load_env() {"):]
    resets = load_env[: load_env.index('. "$CONF"')]  # what load_env empties before reading the files
    started_empty = set(re.findall(r'\b([A-Z][A-Z0-9_]+)=""', resets))
    assert started_empty == (in_ssm | in_files | in_ssm_only) - {"AWS_PROFILE", "AWS_REGION", "BMU_ENV_NAME"}
    committed = [f for f in (DEPLOY / "environments").glob("*.conf") if not f.name.endswith(".local.conf")]
    set_in_committed_files = {name for f in committed
                              for name in re.findall(r"^([A-Z][A-Z0-9_]+)=", f.read_text(), re.MULTILINE)}
    assert sorted(set_in_committed_files - in_ssm - in_files) == []
    assert set_in_committed_files & in_ssm_only == set()


def test_the_deployer_only_reads_the_settings_in_ssm():
    """The account's administrator writes an environment's settings (./bmu aws settings push); the deployer, and so the
    pipeline's build, only reads them, and only the BMU's."""
    sp = _split_policy()
    policy = sp.render(sp.POLICY, "qa")
    ssm = {st["Sid"]: (sorted(a for a in st["Action"] if a.startswith("ssm:")), st["Resource"])
           for st in policy["Statement"][1:] if any(a.startswith("ssm:") for a in st["Action"])}
    assert ssm == {
        "ReadMetadata": (["ssm:DescribeParameters"], "*"),  # names and metadata only, never values
        "SettingsRead": (["ssm:GetParameters"], ["arn:aws:ssm:us-west-2:*:parameter/bmu-qa/settings/*"]),
    }
    aws_sh = (DEPLOY / "aws.sh").read_text()
    assert 'echo "/$NAME/settings"' in aws_sh and _local("versions.tf", "name") == "bmu-${var.env_name}"


def test_the_qa_settings_role_writes_only_qas_settings_and_never_the_account_check():
    """ucb-qa's SETTINGS_PROFILE (deploy/iam/README.md): its settings, RUNNING included, but not REAL_DATA_ACCOUNT,
    which only an administrator confirms (BP7); nothing outside SSM."""
    assert not re.search(r"\d{12}", (DEPLOY / "iam" / "bmu-settings-policy.json").read_text())  # the repository is public
    sp = _split_policy()
    statements = {st["Sid"]: st for st in sp.render(sp.SETTINGS_POLICY, "qa")["Statement"]}
    assert all(a.startswith("ssm:") for st in statements.values() for a in st["Action"])
    assert statements["ReadMetadata"]["Action"] == ["ssm:DescribeParameters"]  # names, never values
    writes = statements["QaSettings"]
    assert writes["Effect"] == "Allow" and writes["Resource"] == ["arn:aws:ssm:us-west-2:*:parameter/bmu-qa/settings/*"]
    deny = statements["NotTheAccountCheck"]
    assert deny["Effect"] == "Deny" and set(deny["Action"]) == set(writes["Action"]) - {"ssm:GetParameters"}
    assert deny["Resource"] == ["arn:aws:ssm:*:*:parameter/bmu-qa/settings/REAL_DATA_ACCOUNT"]
    conf = (DEPLOY / "environments" / "ucb-qa.conf").read_text()
    assert re.search(r"^BMU_ENV_NAME=qa\b", conf, re.M)  # /bmu-qa/settings/ is ucb-qa's


# ---- the deploy pipeline (design: Deploys) ----------------------------------------------------------------------------

WORKFLOWS = DEPLOY.parent / ".github" / "workflows"


def test_the_buildspecs_install_cis_terraform():
    """The builds install Terraform at CI's version, checked against its SHA256 (Dependabot reads neither file)."""
    ci_version = re.search(r'terraform_version: "([0-9.]+)"', (WORKFLOWS / "ci.yml").read_text())
    assert ci_version
    pins = set()
    for mode in ("plan", "apply"):
        buildspec = (DEPLOY / "pipeline" / f"buildspec-{mode}.yml").read_text()
        version = re.search(r'TERRAFORM_VERSION: "([0-9.]+)"', buildspec)
        sha = re.search(r'TERRAFORM_SHA256: "([0-9a-f]{64})"', buildspec)
        assert version and sha, f"buildspec-{mode}.yml pins Terraform's version and SHA256"
        assert version.group(1) == ci_version.group(1), f"buildspec-{mode}.yml installs CI's Terraform"
        assert f"deploy/aws.sh pipeline-{mode}" in buildspec
        pins.add((version.group(1), sha.group(1)))
    assert len(pins) == 1, "both buildspecs install the same Terraform"


def test_the_deploy_workflow_is_started_by_hand_for_environments_that_exist():
    text = (WORKFLOWS / "deploy.yml").read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert "pull_request" not in code  # never pull_request_target: a fork's pull request must never reach AWS
    assert re.search(r"^on:\n  workflow_dispatch:", text, re.MULTILINE)
    options = re.search(r"options: \[([^\]]+)\]", text)
    assert options
    for env in (e.strip() for e in options.group(1).split(",")):
        assert (DEPLOY / "environments" / f"{env}.conf").exists(), env
    # Every action is pinned by its commit (40 hex characters), with the version in a comment.
    for use in re.findall(r"uses: (\S+)", text):
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", use), use
    # The jobs start the projects the pipeline root makes: pipeline-bmu-<environment>-plan and -apply.
    # The buildspecs and the workflow run these directly, so they keep their executable bit in git.
    for script in ("prepare.sh", "run-build.sh"):
        assert os.access(DEPLOY / "pipeline" / script, os.X_OK), f"chmod +x deploy/pipeline/{script}"
    run_build = (DEPLOY / "pipeline" / "run-build.sh").read_text()
    assert 'project="pipeline-bmu-$ENVIRONMENT-$mode"' in run_build
    assert _local_in("pipeline", "versions.tf", "name") == "pipeline-bmu-${var.environment}"


def _local_in(root: str, name: str, key: str):
    with open(DEPLOY / "terraform" / root / name) as f:
        return _plain(next(b[key] for b in hcl2.load(f).get("locals", []) if key in b))
