"""A stand-in for Merritt's ingest service, written from its public source (README.md, "How the fake was made").

It follows github.com/CDLUC3/mrt-ingest (commit ed1cb86, December 15, 2026) and mrt-core2:
  - The answer to a submission holds a batch ID only; the split into jobs comes later (BatchManager, BatchConsumer).
  - Every file in the manifest is downloaded before any job exists. If one can't be, the whole batch fails and
    nothing is sent to the callback for any of its images (queue/HandlerDisaggregate).
  - The callback's format is `notificationFormat` from the request, else the collection's setting, else XML
    (batchProcess/HandlerSubmit). `responseForm` sets only the format of the answer to the submission.
  - The callback is labelled JSON in both formats, and tried again only when Merritt can't connect: four tries in
    all, one right after the other (HandlerCallback).
  - No completionDate: the line that set it is commented out (HandlerTransfer).
  - The same localID gets the same ARK again, with a new version (HandlerMinter).

`behaviors` makes an image misbehave: {"JEPS1.TIF": {"fail"}}. See Behavior.
"""
import base64
import hashlib
import json
import secrets
import threading
import time
import uuid
from enum import StrEnum
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

import httpx
from fastapi import FastAPI, Request, Response

from .local import now, require_local


class Behavior(StrEnum):
    FAIL = "fail"                           # fails after the ARK is assigned, so the FAILED message holds an ARK
    CORRUPT = "corrupt"                     # the file is damaged on the way: its checksum is wrong, and no ARK
    UNREACHABLE = "unreachable"             # the file can't be downloaded, which fails its whole batch
    DUPLICATE = "duplicate"                 # the callback is sent twice
    LATE = "late"                           # the callback waits `late_seconds`
    LOST = "lost"                           # the callback is never sent
    COMPLETION_DATE = "completion date"     # with a completionDate, as in 2023
    EARLIER_NAME = "earlier name"           # localID also holds a name from an earlier version, joined with ";"


class FakeMerritt:
    def __init__(self, callback_url: str, login: tuple[str, str], late_seconds: float = 1.0,
                 profile_format: str | None = None):
        """`callback_url` holds the callback's login, as in the collection's settings at Merritt."""
        self.callback_url, self.login = require_local(callback_url), login
        self.late_seconds, self.profile_format = late_seconds, profile_format
        self.behaviors: dict[str, set[Behavior]] = {}
        self.answer_with: int | None = None     # answer every submission with this HTTP status
        self.objects: dict[str, dict] = {}      # localID to its ARK and number of versions
        self.batches: dict[str, dict] = {}      # batch ID to its status and why it failed
        self.callbacks: list[dict] = []         # every callback: image, tries, and our endpoint's answer (or None)
        self._threads: list[threading.Thread] = []
        self.app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        self.app.post("/object/update")(self._submit)

    # ---- the submission ----------------------------------------------------------------------------------------
    async def _submit(self, request: Request) -> Response:
        expected = "Basic " + base64.b64encode(":".join(self.login).encode()).decode()
        if not secrets.compare_digest(request.headers.get("authorization", ""), expected):
            return Response(status_code=401)
        if self.answer_with:
            return Response(status_code=self.answer_with)
        form = await request.form()
        text = (await form["file"].read()).decode()
        batch_id = f"bid-{uuid.uuid4()}"
        self.batches[batch_id] = {"status": "QUEUED", "why": ""}
        # The format is settled here, at the batch step, and passed to each job as if the request had asked for it.
        callback_format = form.get("notificationFormat") or self.profile_format or "xml"
        self._start(self._run_batch, batch_id, text, callback_format)
        state = {"batchID": batch_id, "batchStatus": "QUEUED", "submissionDate": self._date(),
                 "packageName": form["file"].filename, "userAgent": form.get("submitter", "")}
        response_form = form.get("responseForm", "xml")
        return Response(format_state("bat", "batchState", state, response_form),
                        media_type="application/json" if response_form == "json" else "text/xml")

    def _start(self, target, *args) -> None:
        thread = threading.Thread(target=target, args=args, daemon=True)
        self._threads.append(thread)
        thread.start()

    def wait(self) -> None:
        """Wait until everything submitted so far is finished, callbacks included."""
        while self._threads:
            self._threads.pop().join()

    @staticmethod
    def _date() -> str:
        return now().astimezone().isoformat(timespec="seconds")

    # ---- the batch, then its jobs ------------------------------------------------------------------------------
    def _run_batch(self, batch_id: str, text: str, callback_format: str) -> None:
        jobs = []
        try:
            for row in read_manifest(text):
                job = {"jobID": f"jid-{uuid.uuid4()}", "row": row, "behavior": self.behaviors.get(row["image"], set())}
                job["file"] = self._download(row["url"], job["behavior"])
                jobs.append(job)
            if not jobs:
                raise ValueError("Manifest has no entries")
        except Exception as e:      # noqa: BLE001 - as Merritt does: any problem fails the whole batch, silently for us
            self.batches[batch_id] = {"status": "FAILED", "why": str(e)}
            return
        self.batches[batch_id]["status"] = "REPORTING"
        for job in jobs:
            self._start(self._run_job, job, callback_format)

    @staticmethod
    def _download(url: str, behavior: set[Behavior]) -> bytes:
        if Behavior.UNREACHABLE in behavior:
            raise OSError("Could not retrieve url")
        data = httpx.get(require_local(url), trust_env=False, timeout=60).raise_for_status().content
        return data + b"damaged" if Behavior.CORRUPT in behavior else data

    def _run_job(self, job: dict, callback_format: str) -> None:
        row, behavior = job["row"], job["behavior"]
        state = {"jobID": job["jobID"], "localID": row["image"], "packageName": row["image"], "hashAlgorithm": "SHA-256",
                 "hashValue": row["sha256"], "objectCreator": row["creator"], "objectTitle": row["title"],
                 "submissionDate": self._date(), "retainTargetURL": "false"}
        checksum = hashlib.sha256(job["file"]).hexdigest()
        if checksum != row["sha256"]:
            state |= {"jobStatus": "FAILED", "jobStatusMessage":
                      f"[error] submission package checksum mismatch: {row['image']} - {checksum}"}
        else:
            stored = self.objects.setdefault(row["image"], {"ark": f"ark:/99999/fk4{secrets.token_hex(4)}", "versions": 0})
            state["primaryID"] = stored["ark"]
            if Behavior.EARLIER_NAME in behavior:
                state["localID"] += "; OLD-" + row["image"]
            if Behavior.FAIL in behavior:
                state |= {"jobStatus": "FAILED", "jobStatusMessage": "[error] processing transfer: simulated failure"}
            else:
                stored["versions"] += 1
                state["jobStatus"] = "COMPLETED"
                state["persistentURL"] = "http://n2t.net/" + stored["ark"]
                if Behavior.COMPLETION_DATE in behavior:
                    state["completionDate"] = self._date()
        if Behavior.LOST in behavior:
            return
        if Behavior.LATE in behavior:
            time.sleep(self.late_seconds)
        body = format_state("job", "jobState", state, callback_format)
        for _ in range(2 if Behavior.DUPLICATE in behavior else 1):
            self.send_callback(job["jobID"], body, row["image"])

    # ---- the callback ------------------------------------------------------------------------------------------
    def send_callback(self, job_id: str, body: bytes, image: str = "") -> int | None:
        """HandlerCallback.handle. Returns our endpoint's status, or None if it was never reached."""
        parts = urlsplit(self.callback_url)
        headers = {"Content-Type": "application/json"}      # whatever the format
        login, _, host = parts.netloc.rpartition("@")
        if login:
            user, password = login.split(":")[:2]           # as the Java does: a ":" in the password cuts it short
            headers["Authorization"] = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        url = f"{parts.scheme}://{host}{parts.path}/mc/{job_id}"
        status, tries = None, 0
        while status is None and tries < 4:
            tries += 1
            try:
                status = httpx.post(url, content=body, headers=headers, trust_env=False, timeout=300).status_code
            except httpx.TransportError:
                pass
        self.callbacks.append({"image": image, "tries": tries, "status": status})
        return status


def read_manifest(text: str) -> list[dict]:
    """The manifest's rows, checked as Checkm.java does. The columns are the ones our header names."""
    lines = text.splitlines()
    if not lines or not lines[0].startswith("#%checkm_0.7") or lines[-1].lower() != "#%eof":
        raise ValueError("Manifest integrity check fails")

    def decode(value: str) -> str:
        return value.strip().replace("%20", " ").replace("%7c", "|")

    rows = []
    for line in lines:
        if line and not line.startswith("#"):
            url, _, sha256, size, _, name, _, local_id, creator, title, *_ = line.split("|")
            rows.append({"url": url.strip(), "sha256": decode(sha256).lower(), "size": decode(size), "name": decode(name),
                         "image": decode(local_id), "creator": decode(creator), "title": decode(title)})
    return rows


def format_state(prefix: str, name: str, fields: dict[str, str], form: str) -> bytes:
    """Merritt's XMLFormatter, or its JSONFormatter, which turns that XML into JSON (and "1234" into a number)."""
    namespace = f"http://uc3.cdlib.org/ontology/mrt/ingest/{'job' if prefix == 'job' else 'batch'}"
    if form == "json":
        def typed(value: str):
            return {"true": True, "false": False}.get(value.lower(), int(value) if value.isdecimal() else value)
        return json.dumps({f"{prefix}:{name}": {f"xmlns:{prefix}": namespace} |
                           {f"{prefix}:{k}": typed(v) for k, v in fields.items()}}).encode()
    inner = "".join(f"\n  <{prefix}:{k}>{escape(v)}</{prefix}:{k}>" for k, v in fields.items())
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<{prefix}:{name} xmlns:{prefix}="{namespace}">{inner}\n'
            f"</{prefix}:{name}>").encode()
