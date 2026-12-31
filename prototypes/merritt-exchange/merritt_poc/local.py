"""What keeps the prototype on this machine: local addresses only, local S3 and DynamoDB, made-up logins."""
import socket
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import boto3
import uvicorn
from botocore.config import Config

BUCKET = "new-bmu-prototype"        # stands for the new BMU's own S3 bucket
TIFF_FOLDER = "ucjeps/archive/"     # the folder in it for TIFFs waiting for Merritt

# Made-up logins. The callback's has no ":" in it: Merritt's code splits the login at every ":".
SUBMIT_LOGIN = ("prototype-submitter", "made-up-submit-password")
CALLBACK_LOGIN = ("prototype-merritt", "made-up-callback-password")


def require_local(url: str) -> str:
    """Refuse any address that isn't this machine, so the prototype can't reach a real Merritt."""
    if urlsplit(url).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError(f"the prototype only talks to this machine, not {urlsplit(url).hostname}")
    return url


def now() -> datetime:
    return datetime.now(timezone.utc)


def aws(service: str, endpoint: str):
    """A boto3 client or resource for the local stand-in. The keys are explicit, so real AWS ones are never used."""
    make = boto3.resource if service == "dynamodb" else boto3.client
    return make(service, endpoint_url=require_local(endpoint), region_name="us-west-2", aws_access_key_id="local",
                aws_secret_access_key="local", config=Config(s3={"addressing_style": "path"}))


class Server:
    """A FastAPI app served on 127.0.0.1 from a thread. It can be stopped and started again on the same port."""

    def __init__(self, app, port: int = 0):
        self.app, self.port = app, port
        self._server = self._thread = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> "Server":
        sock = socket.socket()
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", self.port))
        self.port = sock.getsockname()[1]
        self._server = uvicorn.Server(uvicorn.Config(self.app, log_level="error", lifespan="off"))
        self._thread = threading.Thread(target=self._server.run, args=([sock],), daemon=True)
        self._thread.start()
        while not self._server.started:
            if not self._thread.is_alive():
                raise RuntimeError(f"no server on port {self.port}")
            time.sleep(0.01)
        return self

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True
            self._thread.join(10)
            self._server = None
