"""Everything the exchange needs, on this machine: S3 and DynamoDB (moto), the fake Merritt, the callback endpoint, the
page and the archive worker. The demo and the tests both use it. All of it is in memory and gone when it stops."""
import logging
import time
from datetime import timedelta

import httpx
from moto.server import ThreadedMotoServer

from .callback import PATH, create_callback_app
from .fake_merritt import FakeMerritt
from .ledger import Ledger
from .local import BUCKET, CALLBACK_LOGIN, SUBMIT_LOGIN, Server, aws
from .page import create_page_app
from .worker import Worker


class Exchange:
    def __init__(self, ports: tuple[int, int, int, int] = (0, 0, 0, 0), late_seconds: float = 1.0, **worker_options):
        """`ports`: the page, the callback endpoint, the fake Merritt, and moto. 0 picks a free one."""
        logging.getLogger("werkzeug").setLevel(logging.ERROR)       # moto's line for every request
        self._moto = ThreadedMotoServer(ip_address="127.0.0.1", port=ports[3], verbose=False)
        self._moto.start()
        host, port = self._moto.get_host_and_port()
        endpoint = f"http://{host}:{port}"
        httpx.post(endpoint + "/moto-api/reset", trust_env=False).raise_for_status()
        self.s3 = aws("s3", endpoint)
        self.s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-west-2"})
        self.ledger = Ledger(aws("dynamodb", endpoint))
        self.ledger.create_tables()
        # Each server gets its own connections, as separate processes would.
        self.callback = Server(create_callback_app(Ledger(aws("dynamodb", endpoint)), CALLBACK_LOGIN), ports[1]).start()
        self.page = Server(create_page_app(Ledger(aws("dynamodb", endpoint))), ports[0]).start()
        self.callback_url = self.callback.url + PATH
        login = ":".join(CALLBACK_LOGIN)
        self.merritt = FakeMerritt(self.callback_url.replace("://", f"://{login}@"), SUBMIT_LOGIN, late_seconds)
        self.merritt_server = Server(self.merritt.app, ports[2]).start()
        options = {"overdue_after": timedelta(seconds=2), "retry_after": timedelta(0)} | worker_options
        self.worker = Worker(self.ledger, self.s3, self.merritt_server.url + "/object/update", SUBMIT_LOGIN, **options)

    def state(self, image: str) -> str:
        return self.ledger.get(image)["state"]

    def overdue(self, image: str) -> bool:
        return "overdueSince" in self.ledger.get(image)

    def settle(self) -> None:
        """One round of the worker, with the fake Merritt left to finish in between."""
        self.worker.submit_waiting()
        self.merritt.wait()
        self.worker.process_messages()

    def run_until(self, done, seconds: float = 20) -> None:
        """Run the worker's loop until `done()` is true."""
        end = time.monotonic() + seconds
        while not done():
            if time.monotonic() > end:
                raise TimeoutError("the exchange did not get there in time")
            self.worker.step()
            time.sleep(0.2)

    def stop(self) -> None:
        self.worker.http.close()
        for server in (self.merritt_server, self.callback, self.page):
            server.stop()
        self._moto.stop()
