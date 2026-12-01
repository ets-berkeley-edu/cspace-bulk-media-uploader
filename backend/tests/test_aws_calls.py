"""The check that every AWS call of the web app and the worker is allowed by its role's policy in iam.tf
(tests/aws_calls.py; design: Concurrency, IAM and security): it reads the policies, sees the calls, tells the two roles
apart, and fails on a missing permission. Every other test is checked by it too (role_calls is autouse)."""
import io

from PIL import Image

from aws_calls import BUCKET, TABLE, allowed, check, needs, policies

STAGED = f"{BUCKET}/staging/pahma/job/00001/abc"


def _since(calls, start, role):
    return {(action, resource) for who, _, _, wanted in calls[start:] if who == role for action, resource in (wanted or [])}


def _job(api, add_uploaded, files):
    job = api.post("/api/jobs", json={"name": "AWS calls"}).json()["id"]
    add_uploaded(job, files)
    return job


# ---- the policies, read from iam.tf -------------------------------------------------------------------------------
def test_the_policies_are_read_with_their_shared_part_and_locals():
    web, worker = policies()["web"], policies()["worker"]
    jobs_index = TABLE % "jobs" + "/index/tenant"
    assert allowed(web, "dynamodb:Query", jobs_index) and allowed(worker, "dynamodb:Query", jobs_index)  # task_common, locals
    assert allowed(web, "s3:PutObject", STAGED) and not allowed(worker, "s3:PutObject", STAGED)  # only the web app adds files
    assert allowed(worker, "dynamodb:GetItem", TABLE % "credentials")
    assert not allowed(web, "dynamodb:GetItem", TABLE % "credentials")  # the web app never reads a job's sign-in
    assert allowed(web, "s3:PutObject", f"{BUCKET}/audit/pahma/x.json")
    assert not allowed(web, "s3:GetObject", f"{BUCKET}/audit/pahma/x.json")  # audit files: add only
    assert not allowed(web, "dynamodb:UpdateItem", TABLE % "audit")


def test_what_each_operation_needs():
    assert needs("s3", "HeadObject", {"Bucket": "b", "Key": "staging/k"}) == [("s3:GetObject", f"{BUCKET}/staging/k")]
    assert needs("s3", "DeleteObject", {"Bucket": "b", "Key": "staging/k", "VersionId": "v"}) == [
        ("s3:DeleteObjectVersion", f"{BUCKET}/staging/k")]
    assert needs("s3", "ListObjectVersions", {"Bucket": "b"}) == [("s3:ListBucketVersions", BUCKET)]
    assert needs("dynamodb", "Query", {"TableName": "t-jobs", "IndexName": "tenant"}) == [
        ("dynamodb:Query", TABLE % "jobs" + "/index/tenant")]
    assert needs("dynamodb", "TransactWriteItems", {"TransactItems": [
        {"Put": {"TableName": "t-credentials"}}, {"ConditionCheck": {"TableName": "t-jobs"}}]}) == [
        ("dynamodb:PutItem", TABLE % "credentials"), ("dynamodb:ConditionCheckItem", TABLE % "jobs")]
    assert needs("dynamodb", "DescribeTable", {"TableName": "t-jobs"}) is None  # not one the roles may make


def test_a_missing_permission_fails():
    delete = [("web", "s3", "DeleteObject", [("s3:DeleteObject", STAGED)])]
    assert check(delete) == []
    without = {**policies(), "web": [st for st in policies()["web"] if st[0] != "StagedFiles"]}
    assert check(delete, without) == [f"web: s3:DeleteObject on {STAGED} (s3:DeleteObject)"]
    assert check([("worker", "s3", "PutObject", [("s3:PutObject", STAGED)])]) == [
        f"worker: s3:PutObject on {STAGED} (s3:PutObject)"]


def test_an_unknown_operation_or_caller_fails():
    assert check([("web", "dynamodb", "DescribeTable", None)]) == [
        "web: dynamodb:DescribeTable is an operation tests/aws_calls.py's needs() doesn't know"]
    assert check([("unknown", "s3", "GetObject", [("s3:GetObject", STAGED)])]) == [
        "s3:GetObject from bmu code that is neither the web app nor the worker"]


# ---- the calls, seen and told apart -------------------------------------------------------------------------------
def test_an_upload_form_is_the_web_apps_put_and_the_browsers_upload_is_nobodys(api, login, add_uploaded, role_calls):
    login()
    start = len(role_calls)
    _job(api, add_uploaded, ["15-1234_1.jpg"])
    web = _since(role_calls, start, "web")
    assert any(a == "s3:PutObject" and r.startswith(f"{BUCKET}/staging/pahma/") for a, r in web)  # the presigned form
    assert any(a == "s3:GetObject" for a, _ in web)  # /uploaded's HEAD
    assert not _since(role_calls, start, "worker")


def test_a_tests_own_monkeypatch_undo_leaves_the_check_on(api, login, monkeypatch, role_calls):
    monkeypatch.setattr("bmu.app.UPLOADED_ATTEMPTS", 3)
    monkeypatch.undo()
    start = len(role_calls)
    login()
    assert ("dynamodb:PutItem", TABLE % "sessions") in _since(role_calls, start, "web")


def test_deleting_a_document_is_the_web_apps_s3_delete(api, login, add_uploaded, role_calls):
    login()
    job = _job(api, add_uploaded, ["15-1234_1.jpg", "12-5678_1.jpg"])
    api.patch(f"/api/jobs/{job}/rows/1", json={"include": False})
    start = len(role_calls)
    assert api.delete(f"/api/jobs/{job}/rows/1").status_code == 200
    web = _since(role_calls, start, "web")
    assert any(a in ("s3:DeleteObject", "s3:DeleteObjectVersion") and r.startswith(f"{BUCKET}/staging/") for a, r in web)
    assert not _since(role_calls, start, "worker")


def test_a_tiff_thumbnail_made_in_a_background_task_is_the_web_apps(api, login, services, role_calls):
    login()
    out = io.BytesIO()
    Image.new("RGB", (400, 300), (10, 90, 200)).save(out, "TIFF")
    data = out.getvalue()
    job = api.post("/api/jobs", json={"name": "TIFF"}).json()["id"]
    row = api.post(f"/api/jobs/{job}/files", json={"files": [{"name": "15-1234_2.tif", "size": len(data),
                                                              "type": "image/tiff"}]}).json()["rows"][0]
    services.storage.s3.put_object(Bucket=services.settings.s3_bucket, Key=row["s3Key"], Body=data)  # the browser
    start = len(role_calls)
    assert api.post(f"/api/jobs/{job}/rows/{row['n']}/uploaded").status_code == 200
    web = _since(role_calls, start, "web")
    assert ("s3:GetObject", f"{BUCKET}/{row['s3Key']}") in web  # tiff_thumbnail_step reads the staged file
    assert any(a == "s3:PutObject" and r != f"{BUCKET}/{row['s3Key']}" for a, r in web)  # and stores the thumbnail
    assert not [c for c in role_calls[start:] if c[0] == "unknown"]


def test_a_run_is_the_workers_and_reads_the_sign_in_the_web_app_saved(api, login, add_uploaded, worker, role_calls):
    login()
    job = _job(api, add_uploaded, ["15-1234_a.jpg"])
    start = len(role_calls)
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    web = _since(role_calls, start, "web")
    assert any(r == TABLE % "credentials" and a == "dynamodb:PutItem" for a, r in web)
    start = len(role_calls)
    worker.tick()
    ran, web_meanwhile = _since(role_calls, start, "worker"), _since(role_calls, start, "web")
    assert api.get(f"/api/jobs/{job}").json()["job"]["status"] == "Completed"
    assert ("dynamodb:GetItem", TABLE % "credentials") in ran
    # the version uploaded, sent to CollectionSpace, then deleted
    assert any(a == "s3:GetObjectVersion" and r.startswith(f"{BUCKET}/staging/") for a, r in ran)
    assert any(a == "s3:DeleteObjectVersion" and r.startswith(f"{BUCKET}/staging/") for a, r in ran)
    assert ("dynamodb:Scan", TABLE % "sessions") in ran  # the sweeper
    assert not web_meanwhile
