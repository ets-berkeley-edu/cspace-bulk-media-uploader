"""Every AWS call the tests see the web app or the worker make is allowed by that role's policy in
deploy/terraform/app/iam.tf (design: Concurrency, IAM and security). moto doesn't enforce IAM, so without this a
permission a role lacks shows up only as AccessDenied in AWS (the Blocking production item "Exercise the separate role
permissions in AWS"; testing checklist section 42).

The fixture role_calls (autouse, imported by conftest.py) records each call botocore makes during a test, and each
upload or download the web app presigns: those never call AWS themselves, but the browser's request needs the role's
permission. A call is the web app's when it happens while the BMU's FastAPI app handles an HTTP request, its background
tasks included, and the worker's when bmu/worker.py is on the stack. Calls a test makes itself, directly or through
bmu's code (setting up tables, the browser's upload), are nobody's and aren't checked; a call from bmu's code that is
neither fails, so a new thread or entry point can't slip past. After the test, each call becomes the IAM actions and
the resource it needs (needs()), matched against the role's statements as aws_iam_role_policy attaches them. Any that
no statement allows, or an operation needs() doesn't know, fails the test.

Not checked: the KMS keys' own policies (kms.tf, checked by test_deploy.py; the tests use LocalCrypto) and the SSE-KMS
calls S3 makes for an object (the tests have no staging keys), statements' conditions, and the deployer's and the
pipeline's policies.
"""
import contextlib
import contextvars
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import botocore.client
import fastapi
import hcl2
import pytest

import bmu

IAM_TF = Path(__file__).resolve().parents[2] / "deploy" / "terraform" / "app" / "iam.tf"
BMU_DIR = os.path.dirname(os.path.abspath(bmu.__file__)) + os.sep
WORKER_PY = BMU_DIR + "worker.py"
TESTS_DIR = os.path.dirname(os.path.abspath(__file__)) + os.sep
ROLE: contextvars.ContextVar[str | None] = contextvars.ContextVar("bmu_role", default=None)

# The resources as iam.tf names them.
TABLE = '${aws_dynamodb_table.main["%s"].arn}'
BUCKET = "${aws_s3_bucket.staging.arn}"
READER_SECRETS = "${[for secret in aws_secretsmanager_secret.reader : secret.arn]}"
TRANSACT_ITEM = {"Put": "PutItem", "Update": "UpdateItem", "Delete": "DeleteItem", "ConditionCheck": "ConditionCheckItem",
                 "Get": "GetItem"}


# ---- the policies -------------------------------------------------------------------------------------------------
def _plain(v):
    """python-hcl2 keeps string literals in their quotes and adds __is_block__ and __comments__ keys; drop both."""
    if isinstance(v, str):
        return v[1:-1] if len(v) >= 2 and v[0] == v[-1] == '"' else v
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {_plain(k): _plain(x) for k, x in v.items() if not str(k).startswith("__")}
    return v


@lru_cache(maxsize=1)
def policies() -> dict[str, list[tuple[str, list[str], list[str]]]]:
    """Each role's statements, (sid, actions, resources), with source_policy_documents and locals resolved."""
    tf = _plain(hcl2.loads(IAM_TF.read_text()))
    local = {k: v for block in tf.get("locals", []) for k, v in block.items()}
    docs = {name: body for block in tf["data"] for kind, d in block.items() if kind == "aws_iam_policy_document"
            for name, body in d.items()}

    def resolve(value) -> list[str]:
        out: list[str] = []
        for x in value if isinstance(value, list) else [value]:
            m = re.fullmatch(r"\$\{local\.(\w+)\}", x)
            out += resolve(local[m.group(1)]) if m else [x]
        return out

    def statements(doc: str) -> list[tuple[str, list[str], list[str]]]:
        body, out = docs[doc], []
        for source in body.get("source_policy_documents", []):
            out += statements(re.fullmatch(r"\$\{data\.aws_iam_policy_document\.(\w+)\.json\}", source).group(1))
        for st in body.get("statement", []):
            # Only plain Allow statements are understood: anything else needs this check extended first.
            assert st.get("effect", "Allow") == "Allow" and not {"not_actions", "not_resources", "condition"} & set(st), st
            out.append((st.get("sid", ""), resolve(st["actions"]), resolve(st["resources"])))
        return out

    roles = {}
    for block in tf["resource"]:
        for name, body in block.get("aws_iam_role_policy", {}).items():
            roles[name] = statements(re.fullmatch(r"\$\{data\.aws_iam_policy_document\.(\w+)\.json\}", body["policy"]).group(1))
    assert set(roles) == {"web", "worker"}, roles.keys()
    return roles


def _glob(pattern: str) -> re.Pattern:
    """IAM's wildcard: * matches anything; everything else (brackets, quotes, dots) literally."""
    return re.compile(".*".join(re.escape(part) for part in pattern.split("*")) + r"\Z", re.S)


def allowed(statements, action: str, resource: str) -> bool:
    return any(any(_glob(a).match(action) for a in actions) and any(_glob(r).match(resource) for r in resources)
               for _, actions, resources in statements)


# ---- what a call needs --------------------------------------------------------------------------------------------
def _table(name: str, index: str | None = None) -> str:
    resource = TABLE % name.rsplit("-", 1)[-1]  # <table_prefix>-jobs → jobs
    return f"{resource}/index/{index}" if index else resource


def _object(key: str) -> str:
    return f"{BUCKET}/{key}"


def needs(service: str, operation: str, params: dict) -> list[tuple[str, str]] | None:
    """The IAM actions and resources a call needs, or None for an operation this check doesn't know yet."""
    p = params or {}
    if service == "dynamodb":
        if operation in ("GetItem", "PutItem", "UpdateItem", "DeleteItem", "Query", "Scan"):
            return [(f"dynamodb:{operation}", _table(p["TableName"], p.get("IndexName")))]
        if operation in ("BatchGetItem", "BatchWriteItem"):
            return [(f"dynamodb:{operation}", _table(t)) for t in p["RequestItems"]]
        if operation in ("TransactWriteItems", "TransactGetItems"):
            out = []
            for item in p["TransactItems"]:
                kind, body = next(iter(item.items()))
                out.append((f"dynamodb:{TRANSACT_ITEM[kind]}", _table(body["TableName"])))
            return out
    if service == "s3":
        version = "Version" if p.get("VersionId") else ""
        if operation in ("GetObject", "HeadObject"):
            return [(f"s3:GetObject{version}", _object(p["Key"]))]
        if operation in ("PutObject", "CreateMultipartUpload", "UploadPart", "CompleteMultipartUpload"):
            # A write with a retention (Object Lock) is also checked as PutObjectRetention.
            retention = [("s3:PutObjectRetention", _object(p["Key"]))] if p.get("ObjectLockMode") or p.get("ObjectLockRetainUntilDate") else []
            return [("s3:PutObject", _object(p["Key"]))] + retention
        if operation == "DeleteObject":
            return [(f"s3:DeleteObject{version}", _object(p["Key"]))]
        if operation == "DeleteObjects":
            return [(f"s3:DeleteObject{'Version' if o.get('VersionId') else ''}", _object(o["Key"]))
                    for o in p["Delete"]["Objects"]]
        if operation in ("ListObjectsV2", "ListObjects", "HeadBucket"):
            return [("s3:ListBucket", BUCKET)]
        if operation == "ListObjectVersions":
            return [("s3:ListBucketVersions", BUCKET)]
    if service == "secretsmanager" and operation == "GetSecretValue":
        return [("secretsmanager:GetSecretValue", READER_SECRETS)]
    return None


# ---- recording ----------------------------------------------------------------------------------------------------
def _file(frame) -> str:
    """The frame's module's file. Not f_code.co_filename: pytest's rewritten test modules keep the path they were
    first compiled at, which another checkout's or machine's cache can make wrong."""
    return os.path.abspath(frame.f_globals.get("__file__") or "")


def _role() -> str | None:
    """Whose call this is: "web", "worker", None (the test's own) or "unknown" (bmu's code, from neither)."""
    if role := ROLE.get():
        return role
    frame, outermost = sys._getframe(2), None
    while frame:
        name = _file(frame)
        if name == WORKER_PY:
            return "worker"
        if name.startswith(BMU_DIR):
            outermost = frame
        frame = frame.f_back
    if outermost is None:
        return None
    caller = outermost.f_back
    return None if caller and _file(caller).startswith(TESTS_DIR) else "unknown"


def check(calls, roles=None) -> list[str]:
    """The calls no statement of their role allows, one line each."""
    roles = roles or policies()
    problems = []
    for role, service, operation, wanted in calls:
        if role == "unknown":
            problems.append(f"{service}:{operation} from bmu code that is neither the web app nor the worker")
        elif wanted is None:
            problems.append(f"{role}: {service}:{operation} is an operation tests/aws_calls.py's needs() doesn't know")
        else:
            problems += [f"{role}: {action} on {resource} ({service}:{operation})"
                         for action, resource in wanted if not allowed(roles[role], action, resource)]
    return sorted(set(problems))


@contextlib.contextmanager
def as_role(role: str):
    """For a test that does one role's part inside the other's, e.g. the worker claiming a job while the web app
    handles a request: the calls inside are that role's."""
    token = ROLE.set(role)
    try:
        yield
    finally:
        ROLE.reset(token)


@pytest.fixture(autouse=True)
def role_calls():
    """Records the web app's and the worker's AWS calls in this test, then checks each against iam.tf."""
    calls: list[tuple[str, str, str, list | None]] = []

    def record(client, operation: str, params: dict) -> None:
        role = _role()
        if role and role != "demo":
            service = client.meta.service_model.endpoint_prefix
            calls.append((role, service, operation, needs(service, operation, params)))

    make_api_call = botocore.client.BaseClient._make_api_call

    def _make_api_call(client, operation_name, api_params):
        record(client, operation_name, api_params)
        return make_api_call(client, operation_name, api_params)

    init = botocore.client.BaseClient.__init__

    def _init(client, *args, **kwargs):
        init(client, *args, **kwargs)
        if client.meta.service_model.endpoint_prefix != "s3":
            return
        presign_post, presign_url = client.generate_presigned_post, client.generate_presigned_url

        def generate_presigned_post(Bucket, Key, *a, **kw):  # noqa: N803 (botocore's names)
            record(client, "PutObject", {"Bucket": Bucket, "Key": Key})
            return presign_post(Bucket, Key, *a, **kw)

        def generate_presigned_url(ClientMethod, Params=None, *a, **kw):  # noqa: N803
            record(client, client.meta.method_to_api_mapping.get(ClientMethod, ClientMethod), Params or {})
            return presign_url(ClientMethod, Params, *a, **kw)

        client.generate_presigned_post, client.generate_presigned_url = generate_presigned_post, generate_presigned_url

    app_call = fastapi.FastAPI.__call__

    async def _app_call(app, scope, receive, send):
        # The BMU's app, not the simulated CollectionSpace's (also FastAPI), which the BMU's code calls through. Demo
        # tools' endpoints answer 404 in AWS (BMU_DEMO is set only in the local Docker Compose stack): not checked.
        if scope["type"] == "http" and app.openapi_url == "/api/openapi.json":
            with as_role("demo" if scope.get("path", "").startswith("/api/_demo/") else "web"):
                return await app_call(app, scope, receive, send)
        return await app_call(app, scope, receive, send)

    # Its own MonkeyPatch, not the test's monkeypatch fixture, so a test's monkeypatch.undo() can't switch it off.
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(botocore.client.BaseClient, "_make_api_call", _make_api_call)
        mp.setattr(botocore.client.BaseClient, "__init__", _init)
        mp.setattr(fastapi.FastAPI, "__call__", _app_call)
        yield calls
    if problems := check(calls):
        pytest.fail("AWS calls their role's policy in deploy/terraform/app/iam.tf doesn't allow (moto doesn't enforce "
                    "IAM; in AWS each is AccessDenied):\n  " + "\n  ".join(problems), pytrace=False)
