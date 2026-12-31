"""The archive worker: submits waiting TIFFs to Merritt, processes its messages, and flags overdue images.

It stands for the separate worker in the "hybrid" design, the only part that would hold the login for Merritt.
"""
import hashlib
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from .ledger import NOT_ACCEPTED, Ledger, was_submitted
from .local import BUCKET, TIFF_FOLDER, now, require_local
from .messages import Unreadable, manifest, read_state

ARK = re.compile(r"ark:/\d{5}/[A-Za-z0-9]+")


class Worker:
    def __init__(self, ledger: Ledger, s3, merritt_url: str, login: tuple[str, str], *,
                 notification_format: str | None = "json", manifest_size: int = 50,
                 overdue_after: timedelta = timedelta(days=3), retry_after: timedelta = timedelta(minutes=5),
                 url_lifetime: timedelta = timedelta(days=7), timeout: float = 60):
        self.ledger, self.s3, self.login = ledger, s3, login
        self.merritt_url = require_local(merritt_url)
        self.notification_format = notification_format      # None: don't ask, as the legacy scripts don't
        self.manifest_size = manifest_size
        self.overdue_after, self.retry_after, self.url_lifetime = overdue_after, retry_after, url_lifetime
        self.http = httpx.Client(timeout=timeout, trust_env=False)

    def step(self) -> None:
        """One round of the worker's loop."""
        self.process_messages()
        self.submit_waiting()
        self.check_overdue()

    # ---- adding ------------------------------------------------------------------------------------------------
    def add_tiff(self, image: str, content: bytes | Path, title: str = "") -> None:
        """Save a ready-made TIFF in the new BMU's bucket and record it in the ledger."""
        data = content.read_bytes() if isinstance(content, Path) else content
        key = TIFF_FOLDER + image
        self.ledger.check_new(image)
        # The TIFF first: the worker submits an image as soon as it's in the ledger.
        self.s3.put_object(Bucket=BUCKET, Key=key, Body=data, ContentType="image/tiff")
        self.ledger.add(image, key, hashlib.sha256(data).hexdigest(), len(data), title)

    # ---- submitting --------------------------------------------------------------------------------------------
    def submit_waiting(self, at: datetime | None = None) -> int:
        """Submit one manifest of waiting images. Returns how many images it listed."""
        at = at or now()
        due = [e for e in self.ledger.all("WAITING") if e.get("nextTry", "") <= at.isoformat()]
        name = f"bmu-{at:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:8]}.checkm"
        claimed = []
        for entry in due[:self.manifest_size]:
            # One TIFF that Merritt can't download stops the whole manifest, so look before listing it.
            if problem := self._tiff_problem(entry):
                self.ledger.update(entry["image"], Attr("state").eq("WAITING"), state="HELD", note=problem)
                continue
            attempt = {"manifest": name, "at": at.isoformat(), "outcome": "no answer yet", "batchId": ""}
            if self.ledger.update(entry["image"], Attr("state").eq("WAITING"), state="SUBMITTING", note="",
                                  submittedAt=at.isoformat(), attempts=[*entry["attempts"], attempt],
                                  remove=("overdueSince", "nextTry")):
                claimed.append(entry)
        if claimed:
            self._send(name, claimed, at)
        return len(claimed)

    def _tiff_problem(self, entry: dict) -> str:
        try:
            size = self.s3.head_object(Bucket=BUCKET, Key=entry["key"])["ContentLength"]
        except ClientError as e:
            if e.response["Error"]["Code"] not in ("404", "NoSuchKey"):
                raise
            return "The TIFF is not in the new BMU's S3 bucket"
        return "" if size == entry["size"] else "The TIFF in the new BMU's S3 bucket changed size"

    def _send(self, name: str, entries: list[dict], at: datetime) -> None:
        text = manifest([{**e, "url": self.s3.generate_presigned_url(
            "get_object", Params={"Bucket": BUCKET, "Key": e["key"]},
            ExpiresIn=int(self.url_lifetime.total_seconds()))} for e in entries], creator="UC/JEPS Herbaria")
        # `type` is what the legacy archive scripts send, though the manifest's own profile says "single-file".
        form = {"type": "container-batch-manifest", "submitter": "new-bmu-prototype", "profile": "prototype_content",
                "responseForm": "json"}
        if self.notification_format:
            form["notificationFormat"] = self.notification_format
        try:
            answer = self.http.post(self.merritt_url, auth=self.login, data=form,
                                    files={"file": (name, text.encode(), "text/plain")})
        except (httpx.ConnectError, httpx.ConnectTimeout):
            return self._not_accepted(entries, at, "Could not connect to Merritt")
        except httpx.TransportError as e:
            # Sent, but the answer was lost. Merritt may have it, so don't send it again: wait for the callbacks.
            return self._accepted(entries, f"answer lost ({type(e).__name__})")
        if answer.status_code == 503:
            return self._not_accepted(entries, at, "Merritt is unavailable (503)")
        if 400 <= answer.status_code < 500:
            return self._not_accepted(entries, at, f"Merritt refused the manifest ({answer.status_code})", hold=True)
        try:
            batch = read_state(answer.content, "batchState") if answer.is_success else {}
        except Unreadable:
            batch = {}
        if batch.get("batchStatus") == "FAILED":
            message = batch.get("batchStatusMessage", "")[:300]
            return self._not_accepted(entries, at, f"Merritt refused the manifest: {message}", hold=True)
        self._accepted(entries, "accepted" if batch else f"unclear answer ({answer.status_code})", batch.get("batchID", ""))

    def _accepted(self, entries: list[dict], outcome: str, batch_id: str = "") -> None:
        for e in entries:
            self.ledger.set_attempt(e["image"], len(e["attempts"]), outcome=outcome, batchId=batch_id)
            # Only from SUBMITTING: this image's callback may have been processed already.
            self.ledger.update(e["image"], Attr("state").eq("SUBMITTING"), state="SUBMITTED", refusals=0)

    def _not_accepted(self, entries: list[dict], at: datetime, why: str, hold: bool = False) -> None:
        for e in entries:
            self.ledger.set_attempt(e["image"], len(e["attempts"]), outcome=NOT_ACCEPTED)
            refusals = int(e["refusals"]) + 1
            wait = min(self.retry_after * 2 ** min(refusals - 1, 10), timedelta(hours=6))
            self.ledger.update(e["image"], Attr("state").eq("SUBMITTING"), note=why, refusals=refusals,
                               state="HELD" if hold else "WAITING", nextTry=(at + wait).isoformat())

    def resubmit(self, image: str) -> bool:
        """Ask for an image to be sent again. Refused for a confirmed one, and while Merritt may still answer.

        In Merritt's code the same localID gets the same ARK, so a second submission adds a version, not an object.
        """
        return self.ledger.update(
            image, Attr("state").is_in(["FAILED", "HELD"])
            | (Attr("state").is_in(["SUBMITTING", "SUBMITTED"]) & Attr("overdueSince").exists()),
            state="WAITING", note="Asked for again", refusals=0, remove=("overdueSince", "nextTry"))

    # ---- confirmations -----------------------------------------------------------------------------------------
    def process_messages(self) -> None:
        for message in self.ledger.all_messages(unprocessed=True):
            # A crash between the two calls repeats the first, which is safe to repeat.
            result, image = self._apply(message)
            self.ledger.set_result(message["id"], result, image)

    def _apply(self, message: dict) -> tuple[str, str]:
        """Update the image a message is about. Returns what was done, and the image's name."""
        try:
            job = read_state(bytes(message["body"]), "jobState")
        except Unreadable as e:
            return f"refused: {e}", ""
        job_id = message["jobId"]
        if job.get("jobID") != job_id:
            return "refused: the job ID in the message and in the address differ", ""
        entry = self._find(job)
        if not entry:
            return "refused: not an image we submitted", ""
        image, status = entry["image"], job.get("jobStatus")
        if job.get("hashValue", entry["sha256"]).lower() != entry["sha256"]:
            return "refused: the checksum is not our TIFF's", image
        if status == "COMPLETED":
            return self._completed(entry, job, message), image
        if status == "FAILED":
            return self._failed(entry, job), image
        return f"refused: unexpected status {str(status)[:40]!r}", image

    def _find(self, job: dict) -> dict | None:
        """The submitted image a message names. localID can hold several names: "A.TIF; B.TIF"."""
        names = [n.strip() for n in job.get("localID", "").split(";") if n.strip()]
        if job.get("packageName") in names:
            names = [job["packageName"]]            # the name this job was submitted with
        found = [e for n in names[:20] if (e := self.ledger.get(n)) and was_submitted(e)]
        return found[0] if len(found) == 1 else None

    def _completed(self, entry: dict, job: dict, message: dict) -> str:
        ark = job.get("primaryID", "")
        if not ARK.fullmatch(ark):
            return "refused: COMPLETED without a usable ARK"
        if entry["state"] != "CONFIRMED" and self.ledger.update(
                entry["image"], Attr("state").ne("CONFIRMED"), state="CONFIRMED", ark=ark, jobId=job["jobID"],
                note="", confirmedAt=message["receivedAt"],     # our time: Merritt may send no completionDate
                remove=("overdueSince", "nextTry")):
            return "confirmed"
        if self.ledger.get(entry["image"])["ark"] == ark:
            return "already confirmed"
        return "refused: already confirmed with a different ARK"

    def _failed(self, entry: dict, job: dict) -> str:
        """A FAILED message can hold an ARK. It isn't usable, so it stays in the raw message only."""
        job_id, image = job["jobID"], entry["image"]
        if entry["state"] == "CONFIRMED":
            return "ignored: FAILED, but the image is already confirmed"
        if job_id in entry["failedJobs"]:
            return "failure already recorded"
        failed_jobs = [*entry["failedJobs"], job_id]
        # Waiting to be sent again: the failure is of an earlier attempt, so keep it waiting.
        state = "WAITING" if entry["state"] == "WAITING" else "FAILED"
        self.ledger.update(image, Attr("state").eq(entry["state"]), state=state, failedJobs=failed_jobs,
                           note=job.get("jobStatusMessage", "")[:300] or "Merritt gave no reason", remove=("overdueSince",))
        return "failure recorded"

    # ---- overdue -----------------------------------------------------------------------------------------------
    def check_overdue(self, at: datetime | None = None) -> list[str]:
        """Flag images submitted too long ago and not confirmed. This is where an alarm would be raised."""
        at = at or now()
        limit = (at - self.overdue_after).isoformat()
        return [e["image"] for e in self.ledger.all("SUBMITTING", "SUBMITTED")
                if e["submittedAt"] < limit and "overdueSince" not in e
                and self.ledger.update(e["image"], Attr("state").is_in(["SUBMITTING", "SUBMITTED"]),
                                       overdueSince=at.isoformat())]
