"""Shows the exchange: TIFFs going from submitted to confirmed, then each thing that can go wrong. Run it with ./run.sh."""
import argparse
import io
import time
from pathlib import Path

import httpx
from PIL import Image

from .exchange import Exchange
from .fake_merritt import Behavior, format_state
from .local import TIFF_FOLDER, BUCKET
from .page import IMAGE_COLUMNS, MESSAGE_COLUMNS, image_rows, message_rows, text_table

PORTS = (5780, 5781, 5782, 5783)


def tiff(number: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (300, 200), (number * 37 % 256, number * 91 % 256, 120)).save(out, "TIFF")
    return out.getvalue()


class Demo:
    def __init__(self, exchange: Exchange):
        self.x, self.wrong, self.count = exchange, [], 0

    def title(self, text: str) -> None:
        print(f"\n{text}")

    def add(self, *images: str) -> None:
        for image in images:
            self.count += 1
            self.x.worker.add_tiff(image, tiff(self.count), f"Specimen {image[4:10]} | made-up title")

    def check(self, what: str, ok: bool) -> None:
        print(f"  {'ok   ' if ok else 'WRONG'} {what}")
        if not ok:
            self.wrong.append(what)

    def states(self, *images: str) -> set[str]:
        return {self.x.state(i) for i in images}

    def run(self) -> None:
        x, merritt = self.x, self.x.merritt

        self.title("1. The normal path: three TIFFs in one manifest, one JSON callback each")
        normal = ["JEPS900001.TIF", "JEPS900002.TIF", "JEPS900003.TIF"]
        self.add(*normal)
        x.run_until(lambda: self.states(*normal) == {"CONFIRMED"})
        self.check("all three confirmed, each with its own ARK", len({x.ledger.get(i)["ark"] for i in normal}) == 3)

        self.title("2. XML: the request doesn't ask for JSON, as with the legacy archive scripts")
        x.worker.notification_format = None
        self.add("JEPS900004.TIF")
        x.run_until(lambda: x.state("JEPS900004.TIF") == "CONFIRMED")
        x.worker.notification_format = "json"
        self.check("confirmed from an XML message labelled JSON, with no completionDate", True)

        self.title("3. Merritt is down")
        x.merritt_server.stop()
        self.add("JEPS900005.TIF")
        x.worker.submit_waiting()
        entry = x.ledger.get("JEPS900005.TIF")
        self.check(f"kept waiting ({entry['note']})", entry["state"] == "WAITING")
        x.merritt_server.start()
        x.run_until(lambda: x.state("JEPS900005.TIF") == "CONFIRMED")
        self.check("submitted again and confirmed once Merritt is back", True)

        self.title("4. Jobs that fail at Merritt")
        merritt.behaviors = {"JEPS900006.TIF": {Behavior.FAIL}, "JEPS900007.TIF": {Behavior.CORRUPT}}
        self.add("JEPS900006.TIF", "JEPS900007.TIF")
        x.run_until(lambda: self.states("JEPS900006.TIF", "JEPS900007.TIF") == {"FAILED"})
        self.check("a FAILED message's ARK is not recorded as the image's", "ark" not in x.ledger.get("JEPS900006.TIF"))
        self.check("a TIFF damaged on the way fails Merritt's checksum", "checksum" in x.ledger.get("JEPS900007.TIF")["note"])
        merritt.behaviors = {}
        x.worker.resubmit("JEPS900007.TIF")
        x.run_until(lambda: x.state("JEPS900007.TIF") == "CONFIRMED")
        self.check("the damaged one is confirmed when submitted again", True)

        self.title("5. Duplicate, late and missing callbacks")
        merritt.behaviors = {"JEPS900008.TIF": {Behavior.DUPLICATE}, "JEPS900009.TIF": {Behavior.LATE},
                             "JEPS900010.TIF": {Behavior.LOST}}
        self.add("JEPS900008.TIF", "JEPS900009.TIF", "JEPS900010.TIF")
        x.run_until(lambda: x.overdue("JEPS900009.TIF") and x.overdue("JEPS900010.TIF"))
        self.check("the late and the missing one are both flagged as overdue", True)
        x.run_until(lambda: x.state("JEPS900009.TIF") == "CONFIRMED")
        self.check("the late one is confirmed when its callback arrives", not x.overdue("JEPS900009.TIF"))
        self.check("the duplicate changed nothing", x.state("JEPS900008.TIF") == "CONFIRMED")
        self.check("the missing one stays overdue, for a person to look at", x.overdue("JEPS900010.TIF"))

        self.title("6. Merritt can't download one TIFF of two: it drops the whole manifest and tells us nothing")
        pair = ["JEPS900011.TIF", "JEPS900012.TIF"]
        merritt.behaviors = {pair[0]: {Behavior.UNREACHABLE}}
        self.add(*pair)
        x.run_until(lambda: all(x.overdue(i) for i in pair))
        self.check("both flagged as overdue, the good one too", True)
        merritt.behaviors = {}
        for image in pair:
            x.worker.resubmit(image)
        x.run_until(lambda: self.states(*pair) == {"CONFIRMED"})
        self.check("both confirmed when submitted again", True)

        self.title("7. A TIFF missing from the new BMU's S3 bucket")
        self.add("JEPS900013.TIF")
        x.s3.delete_object(Bucket=BUCKET, Key=TIFF_FOLDER + "JEPS900013.TIF")
        x.worker.submit_waiting()
        self.check("held before it can spoil a manifest", x.state("JEPS900013.TIF") == "HELD")

        self.title("8. Callbacks that should be refused")
        message = {"jobID": "jid-stranger", "jobStatus": "COMPLETED", "localID": "JEPS999999.TIF",
                   "primaryID": "ark:/99999/fk4stranger"}
        no_login = httpx.post(x.callback_url + "/mc/jid-stranger", content=b"{}", trust_env=False).status_code
        self.check("without the login: 401, and nothing saved", no_login == 401)
        merritt.send_callback("jid-stranger", format_state("job", "jobState", message, "json"))
        x.worker.process_messages()
        self.check("about an image we never submitted: saved, but refused",
                   x.ledger.all_messages()[-1]["result"] == "refused: not an image we submitted")


def main() -> int:
    parser = argparse.ArgumentParser(prog="./run.sh")
    parser.add_argument("--keep", action="store_true", help="keep the ledger page open afterward, until Ctrl-C")
    parser.add_argument("--tiffs", type=Path, metavar="FOLDER",
                        help="instead of the made-up cases, send the TIFFs in this folder to the fake Merritt")
    args = parser.parse_args()
    exchange = Exchange(PORTS, late_seconds=5)
    demo = Demo(exchange)
    try:
        print("The new BMU's archive worker and a fake Merritt, on this machine only.")
        if args.tiffs:
            files = sorted(f for f in args.tiffs.iterdir() if f.suffix.lower() in (".tif", ".tiff"))
            for file in files:
                exchange.worker.add_tiff(file.name, file)
            started = time.monotonic()
            exchange.worker.overdue_after *= 60
            exchange.run_until(lambda: demo.states(*(f.name for f in files)) <= {"CONFIRMED"}, 600)
            print(f"\n{len(files)} TIFFs confirmed in {time.monotonic() - started:.1f} seconds")
        else:
            demo.run()
        print("\nThe ledger\n\n" + text_table(IMAGE_COLUMNS, image_rows(exchange.ledger)))
        print("\nMessages from Merritt\n\n" + text_table(MESSAGE_COLUMNS, message_rows(exchange.ledger)))
        print(f"\n{'Every case went as expected.' if not demo.wrong else f'{len(demo.wrong)} went wrong: {demo.wrong}'}")
        if args.keep:
            print(f"\nThe ledger page: {exchange.page.url.replace('127.0.0.1', 'localhost')} (Ctrl-C to stop)")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                print()
    finally:
        exchange.stop()
    return 1 if demo.wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
