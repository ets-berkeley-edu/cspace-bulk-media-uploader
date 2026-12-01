"""Object Lock for the audit files (design: Retention and audit, Tamper resistance; deploy/terraform/app/s3.tf): with
audit_object_lock, each audit file is written with a one-year governance retention, a delete before then is refused,
and staged files in the same bucket still delete. moto stands in for S3; its bucket gets Object Lock in place, as
Terraform's aws_s3_bucket_object_lock_configuration does, with no default retention."""
from datetime import datetime, timedelta, timezone

import pytest
from aws_calls import as_role, check, needs
from botocore.exceptions import ClientError

from bmu.storage import Storage, now


def _lock_bucket(storage):
    storage.s3.put_object_lock_configuration(Bucket=storage.s.s3_bucket,
                                             ObjectLockConfiguration={"ObjectLockEnabled": "Enabled"})


def _head(storage, key):
    # HeadObject, not GetObjectRetention, which moto 5.2 answers with a 500.
    return storage.s3.head_object(Bucket=storage.s.s3_bucket, Key=key)


def test_without_the_setting_audit_files_have_no_retention(services):
    with as_role("worker"):
        key = services.storage.put_audit_detail("pahma", "job1", 1, [{"row": 1}])
    assert "ObjectLockMode" not in _head(services.storage, key)


@pytest.mark.parametrize("role", ["web", "worker"])
def test_an_audit_file_gets_a_one_year_governance_retention(services, role):
    services.settings.audit_object_lock = True
    _lock_bucket(services.storage)
    with as_role(role):  # role_calls checks the write needs only what iam.tf gives the role (PutObjectRetention)
        key = services.storage.put_audit_detail("pahma", "job1", 1, [{"row": 1}])
    head = _head(services.storage, key)
    assert head["ObjectLockMode"] == "GOVERNANCE"
    expected = datetime.fromtimestamp(now(), timezone.utc) + timedelta(days=Storage.AUDIT_RETENTION_DAYS)
    assert abs(head["ObjectLockRetainUntilDate"] - expected) < timedelta(minutes=5)


def test_an_audit_file_cant_be_deleted_before_its_retention_ends_but_a_staged_file_can(services):
    services.settings.audit_object_lock = True
    storage = services.storage
    _lock_bucket(storage)
    key = storage.put_audit_detail("pahma", "job1", 1, [{"row": 1}])
    version = _head(storage, key)["VersionId"]
    with pytest.raises(ClientError) as refused:
        storage.s3.delete_object(Bucket=storage.s.s3_bucket, Key=key, VersionId=version)
    assert refused.value.response["Error"]["Code"] == "AccessDenied"
    assert _head(storage, key)["VersionId"] == version  # still there

    staged = "staging/pahma/job1/00001/photo.jpg"
    storage.put_bytes(staged, b"jpeg", "image/jpeg")
    assert "ObjectLockMode" not in _head(storage, staged)  # no default retention on the bucket
    storage.delete_object(staged)  # every version, as the BMU deletes staged files
    versions = storage.s3.list_object_versions(Bucket=storage.s.s3_bucket, Prefix=staged)
    assert not versions.get("Versions") and not versions.get("DeleteMarkers")


def test_a_locked_write_sends_the_checksum_s3_requires(services):
    """S3 refuses a PutObject with Object Lock parameters without Content-MD5 or x-amz-sdk-checksum-algorithm. boto3's
    default (request_checksum_calculation when_supported) sends the latter, with a CRC32 checksum in a trailer; this
    fails if a setting or an upgrade turns it off."""
    services.settings.audit_object_lock = True
    storage = services.storage
    _lock_bucket(storage)
    headers: dict = {}

    def keep(request, **_):
        headers.update({k.lower(): v for k, v in request.headers.items()})
    storage.s3.meta.events.register("before-send.s3.PutObject", keep)
    storage.put_audit_detail("pahma", "job1", 1, [{"row": 1}])
    assert headers.get("x-amz-object-lock-mode") in ("GOVERNANCE", b"GOVERNANCE")
    assert "x-amz-sdk-checksum-algorithm" in headers or "content-md5" in headers


def test_a_write_with_a_retention_needs_put_object_retention_which_only_audit_files_have():
    params = {"Bucket": "b", "Key": "audit/pahma/j/run-001.json", "ObjectLockMode": "GOVERNANCE"}
    assert [a for a, _ in needs("s3", "PutObject", params)] == ["s3:PutObject", "s3:PutObjectRetention"]
    assert [a for a, _ in needs("s3", "PutObject", {"Bucket": "b", "Key": params["Key"]})] == ["s3:PutObject"]
    staged = {**params, "Key": "staging/pahma/j/00001/photo.jpg"}
    for role in ("web", "worker"):
        assert check([(role, "s3", "PutObject", needs("s3", "PutObject", params))]) == []
        assert check([(role, "s3", "PutObject", needs("s3", "PutObject", staged))]) != []  # never on staged files
