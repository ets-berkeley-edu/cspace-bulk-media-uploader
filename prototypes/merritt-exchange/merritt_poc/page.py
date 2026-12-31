"""The ledger as a table: a page for the browser, and text for the terminal. Read-only, and apart from the callback
endpoint, which is the only part Merritt would reach."""
from html import escape

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from .ledger import Ledger

IMAGE_COLUMNS = ["Image", "State", "ARK", "Tries", "Merritt job", "Note"]
MESSAGE_COLUMNS = ["Received", "Times", "About", "Format", "What the worker did"]


def image_rows(ledger: Ledger) -> list[list[str]]:
    return [[e["image"], e["state"] + (", OVERDUE" if "overdueSince" in e else ""), e.get("ark", ""),
             str(len(e["attempts"])), e.get("jobId", "")[:12] or (e["failedJobs"] or [""])[-1][:12], e["note"][:70]]
            for e in ledger.all()]


def message_rows(ledger: Ledger) -> list[list[str]]:
    return [[m["receivedAt"][11:19], str(m["timesReceived"]), m.get("image") or "(unknown)",
             "XML" if bytes(m["body"]).lstrip().startswith(b"<") else "JSON", m.get("result", "(waiting)")]
            for m in ledger.all_messages()]


def text_table(columns: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(r[i]) for r in [columns, *rows]) for i in range(len(columns))]
    lines = ["  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() for r in [columns, ["-" * w for w in widths], *rows]]
    return "\n".join(lines)


def _html_table(columns: list[str], rows: list[list[str]]) -> str:
    head = "".join(f'<th scope="col">{escape(c)}</th>' for c in columns)
    body = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def create_page_app(ledger: Ledger) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Archive ledger (prototype)</title>
<style>body {{ font: 15px system-ui; margin: 2rem; color: #1b1b1b; background: #fff }}
table {{ border-collapse: collapse; margin-bottom: 2rem }}
th, td {{ border-bottom: 1px solid #ccc; padding: .4rem .8rem; text-align: left }} th {{ background: #f2f2f2 }}</style>
</head><body><h1>Archive ledger (prototype)</h1><p>Made-up images and a fake Merritt, all on this machine. Reload for the
latest.</p><h2>Images</h2>{_html_table(IMAGE_COLUMNS, image_rows(ledger))}
<h2>Messages from Merritt</h2>{_html_table(MESSAGE_COLUMNS, message_rows(ledger))}</body></html>"""

    return app
