"""Settings, read from environment variables prefixed with BMU_ (see .env.example)."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BMU_", env_file=".env", extra="ignore")

    # CollectionSpace server (without /cspace-services), e.g. https://pahma.qa.collectionspace.org
    cspace_url: str = "http://localhost:8180"
    # The museums (tenants) this deployment serves, each with its CollectionSpace server (design: One deployment for
    # several museums): {"pahma": "https://...", ...}, from BMU_TENANTS as JSON. Empty: the one museum of `tenant`
    # on `cspace_url`, as before. See museums().
    tenants: dict[str, str] = {}
    # true when cspace_url is the simulated CollectionSpace under a name the host check below can't recognise (an AWS
    # environment with SIMULATED_CSPACE=true: http://fakecspace.bmu-<env>.internal:8180). Only the label uses it.
    cspace_simulated: bool = False
    cspace_timeout_seconds: float = 300.0
    tenant: str = "pahma"

    # AWS (or local stand-ins: DynamoDB Local, moto)
    aws_region: str = "us-west-2"
    dynamodb_endpoint: str | None = None
    s3_endpoint: str | None = None
    # Endpoint the browser uses for presigned uploads (differs from s3_endpoint inside Docker)
    s3_public_endpoint: str | None = None
    s3_bucket: str = "bmu-staging"
    s3_kms_key_id: str | None = None  # SSE-KMS key for staged files (AWS); uploads must use it
    # A staging key per museum (AWS, design: One deployment for several museums), from BMU_S3_KMS_KEY_IDS as JSON;
    # a museum without one uses s3_kms_key_id. See kms_key_for().
    s3_kms_key_ids: dict[str, str] = {}
    upload_url_seconds: int = 900  # a presigned upload is good for about 15 minutes
    abandoned_upload_hours: float = 24  # staged files no document refers to are deleted after about a day
    table_prefix: str = "bmu"
    create_tables: bool = False  # local development only

    # Credential encryption: "local" uses keys from the environment, "kms" uses AWS KMS envelope encryption
    crypto_mode: Literal["local", "kms"] = "local"
    session_key_b64: str | None = None
    job_key_b64: str | None = None
    kms_session_key_id: str | None = None
    kms_job_key_id: str | None = None

    session_hours: float = 8.0  # absolute session timeout
    session_idle_minutes: int = 30  # signed out after this long without activity
    draft_days: int = 30  # a draft that has never run is deleted (a fix is reverted) this long after it was last saved
    completed_days: int = 30  # a Completed job is removed this long after it finished
    protected_draft_days: int = 7  # a draft with a protected file expires this long after it was last saved
    protected_staged_days: int = 7  # a protected file's staged upload is removed this long after its job stopped
    # Design (Login and session): failed sign-ins allowed per username and museum in a window, as CollectionSpace has no
    # lockout of its own
    login_failures_allowed: int = 10
    login_failure_window_seconds: float = 900.0
    credential_hours: float = 96.0  # 4 days: the longest run-day gap (3 days, 73 hours over the fall DST change) plus the wait behind other jobs
    cookie_secure: bool = True
    # The session cookie's name. Environments that share a host name (two local stacks on different ports) need
    # different names: browsers send a host's cookies to every port, so one would otherwise sign the other out.
    cookie_name: str = "bmu_session"
    # Which environment this is, shown on the sign-in page and in the header (e.g. "Local · PAHMA QA"); empty: none.
    env_label: str = ""
    # Which code this is, shown beside the label: in AWS the image's tag (the commit), locally the branch and commit
    # (./bmu up); empty: none.
    build: str = ""
    max_file_bytes: int = 2 * 1024**3
    max_rows: int = 1000

    # Development only (design: Job scheduling): every moment counts as run time, so a queued job without its own
    # run time is due at once, as before scheduling existed. Pause and hold still apply. Env BMU_ALWAYS_RUN_TIME.
    always_run_time: bool = False
    # Production only (design: Retention and audit, Tamper resistance): the staging bucket has Object Lock on, and every
    # audit file is written with a one-year governance retention (Storage.put_audit_detail). Env BMU_AUDIT_OBJECT_LOCK,
    # from Terraform's audit_object_lock; off locally and in test environments, whose buckets must stay deletable.
    audit_object_lock: bool = False
    # Demo builds only: the Demo tools pane's endpoints (/api/_demo/...), which slow the browser's uploads, control the
    # simulated CollectionSpace and delete every job in the tenant. Off (404) unless BMU_DEMO=true; never in production.
    demo: bool = False
    # The simulated CollectionSpace is the one shared with Serena (./bmu up shared; fakecspace's compose.shared.yml).
    # Demo tools then never reset it: a reset empties every museum's store, Serena's records included. Env BMU_SIM_SHARED.
    sim_shared: bool = False

    # The read-only CollectionSpace account that checks an intern's drafts (design: Roles; bmu/reader.py). In AWS:
    # the id of a Secrets Manager secret holding {"username": ..., "password": ...}. Locally: the two settings
    # below (the simulator's "bmureader"). Without either, an intern's documents are checked with the intern's own
    # account, which can read nothing.
    reader_secret_id: str | None = None
    reader_secret_ids: dict[str, str] = {}  # one secret per museum (AWS), from BMU_READER_SECRET_IDS as JSON
    reader_user: str | None = None
    reader_password: str | None = None
    reader_cache_seconds: float = 300.0  # how long the account's sign-in and permissions are kept in memory
    reader_lookups_per_hour: int = 20000  # each intern's limit; a 1,000-document job needs about 3,000

    worker_poll_seconds: float = 2.0
    worker_lock_seconds: int = 120
    heartbeat_seconds: float = 30.0  # a running job's heartbeat is renewed this often
    heartbeat_stale_seconds: float = 300.0  # a Running job whose heartbeat is older stops as "worker_stopped"
    # after SIGTERM, a step still running this long (a long upload) is cut off, so the run ends before ECS's
    # stopTimeout (120 s, deploy/terraform/app/ecs.tf) sends SIGKILL
    worker_stop_grace_seconds: float = 90.0
    static_dir: str | None = None  # serve the built Vue app from here, if set

    def museums(self) -> dict[str, str]:
        """{museum: its CollectionSpace server}, in the order configured: `tenants`, or else `tenant` on `cspace_url`.
        Design (Other security notes): Basic Auth is never sent in the clear, so a server must be https://, except the
        simulated CollectionSpace (its host names, or cspace_simulated in AWS). ValueError otherwise."""
        out = {k: v.rstrip("/") for k, v in (self.tenants or {self.tenant: self.cspace_url}).items()}
        for museum, url in out.items():
            if not url.startswith("https://") and not self.cspace_simulated and (urlparse(url).hostname or "") not in SIMULATOR_HOSTS:
                raise ValueError(f"{museum}'s CollectionSpace server must be an https:// address, not {url}")
        return out

    def kms_key_for(self, tenant: str) -> str | None:
        """The SSE-KMS key for one museum's staged files, thumbnails and audit files; None locally."""
        return self.s3_kms_key_ids.get(tenant) or self.s3_kms_key_id

    def reader_secret_for(self, tenant: str) -> str | None:
        """The Secrets Manager secret of one museum's read-only account; None locally."""
        return self.reader_secret_ids.get(tenant) or self.reader_secret_id

    def draft_days_for(self, job: dict | None) -> int:
        """A draft's expiry period: 7 days if any of its documents is a protected file (excluded ones too), 30
        otherwise (design: Drafts, Expiry)."""
        return self.protected_draft_days if (job or {}).get("protectedCount") else self.draft_days


# The simulated CollectionSpace's host names (the fakecspace package): locally, in Docker and in the tests; and PAHMA's
# on the simulator shared with Serena (./bmu up shared).
SIMULATOR_HOSTS = {"localhost", "127.0.0.1", "fakecspace", "fake", "pahma.fakecspace"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
