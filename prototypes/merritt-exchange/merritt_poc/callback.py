"""The callback endpoint: the only part Merritt has to reach. It checks the login, saves the message and answers.

It understands nothing about the message and never changes an image: the archive worker does that later (worker.py).
In AWS it would need permission only to add to the messages table.
"""
import base64
import binascii
import re
import secrets

from fastapi import FastAPI, Request, Response
from starlette.concurrency import run_in_threadpool

from .ledger import Ledger

PATH = "/archive/merritt/callback"      # the callback URL in Merritt's settings; Merritt adds /mc/<its job ID>
MAX_BYTES = 64 * 1024                   # a real message is about 1 KB
JOB_ID = re.compile(r"[A-Za-z0-9-]{1,100}")


def _login_ok(header: str, login: tuple[str, str]) -> bool:
    scheme, _, value = header.partition(" ")
    try:
        given = base64.b64decode(value, validate=True) if scheme.lower() == "basic" else b""
    except (binascii.Error, ValueError):
        given = b""
    return secrets.compare_digest(given, ":".join(login).encode())


def create_callback_app(ledger: Ledger, login: tuple[str, str]) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.post(PATH + "/mc/{job_id}")
    async def callback(job_id: str, request: Request) -> Response:
        if not _login_ok(request.headers.get("authorization", ""), login):
            return Response(status_code=401, headers={"WWW-Authenticate": "Basic"})
        if not JOB_ID.fullmatch(job_id):
            return Response(status_code=404)
        body = b""
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_BYTES:
                return Response(status_code=413)
        # Saved before the 200. If saving fails Merritt gets a 500 and does not send the message again, so the
        # overdue check is what finds the image.
        await run_in_threadpool(ledger.save_message, job_id, body, request.headers.get("content-type", "")[:200])
        return Response(status_code=200)

    return app
