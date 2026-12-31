# Prototype: sending images to Merritt from the new BMU

A proof of concept, from December 31, 2026. It tests one thing: the exchange between the new BMU and Merritt, the
California Digital Library's archive. It runs on your computer only, with made-up TIFFs and a fake Merritt, and is not
part of the BMU: nothing in `backend/` or `frontend/` uses it, and CI doesn't run its tests.

## Run it

```bash
./run.sh
```

It needs Python 3.11, and no Docker. It sends 13 made-up TIFFs through every case below, prints the ledger and stops, in
about 15 seconds. The first run also sets up `.venv`.

| Command | What it does |
|---|---|
| `./run.sh --keep` | The same, then keeps the ledger open at http://localhost:5780 |
| `./run.sh --tiffs FOLDER` | Sends your own TIFFs to the fake Merritt instead. Names may hold letters, digits, `.`, `_` and `-` |
| `./run.sh test` | The tests |

## How the exchange works

1. A ready-made TIFF is saved in the new BMU's S3 bucket (`new-bmu-prototype`, folder `ucjeps/archive/`), and recorded in
   the ledger with its SHA-256 checksum.
2. The new BMU's **archive worker** lists waiting TIFFs in a manifest, each with its checksum and a temporary (presigned)
   S3 URL, and POSTs it to Merritt.
3. Merritt answers with a batch ID only. Later it downloads every TIFF from its URL and makes one job per image.
4. As each job ends, Merritt POSTs one message to the new BMU's **callback endpoint**, which checks the login, saves the
   message as received, and answers 200. It does nothing else.
5. The archive worker reads the saved messages and updates the ledger: confirmed with its ARK, or failed.
6. The archive worker flags any image that isn't confirmed in time.

| File in `merritt_poc/` | What it is |
|---|---|
| `worker.py`, `ledger.py`, `messages.py` | The archive worker, the ledger (two DynamoDB tables), and the manifest and message formats |
| `callback.py` | The callback endpoint |
| `fake_merritt.py` | The fake Merritt |
| `page.py`, `demo.py`, `exchange.py`, `local.py` | The ledger page, the demo, and what starts it all on this machine |

## What it shows

| Case | What happens |
|---|---|
| Normal | Confirmed, with the ARK |
| The message is XML, or has no `completionDate` | Confirmed: both formats are read, and the date is our own |
| Merritt is down | The image waits, and is sent again after a delay that grows each time |
| Merritt's answer to a submission is lost or unclear | Not sent again by itself, because Merritt may have it. Its callback confirms it, or it becomes overdue |
| The job fails | Recorded as failed. The ARK in the message, if any, is not recorded as the image's |
| The TIFF is damaged on the way | Merritt's checksum test fails the job |
| The same callback twice, or a FAILED after a COMPLETED | Changes nothing |
| A late callback | Flagged as overdue, then confirmed when it arrives |
| No callback | Stays overdue until a person asks for it to be sent again |
| Merritt can't download one TIFF | See the first finding below |
| No login, an image we never sent, or an unreadable message | Refused. With a valid login the message is kept, for a person to look at |

**It doesn't show** that the real Merritt behaves like the fake, or anything about AWS, converting CR2 files,
CollectionSpace, or how fast real volumes go.

## What we learned from Merritt's source

These come from reading Merritt's public code, not from testing Merritt. The version it runs may differ.

1. **One bad download silences a whole manifest.** Merritt downloads every file before it makes any job. If one can't be
   downloaded, the batch fails and no callback is sent for any of its images. So the worker looks for each TIFF in S3
   first, manifests should stay small (50 here), and the overdue check is essential.
2. **To get JSON, ask for `notificationFormat=json`.** That form field sets the callback's format. `responseForm`, which the legacy
   archive scripts send, sets only the format of the answer to the submission. If the request and the collection's
   settings name no format, the batch step picks XML.
3. **`completionDate` is never sent.** The line that set it is commented out.
4. **The image's name is the only link between a callback and what we sent.** The answer to a submission has no job IDs,
   and the callback has no batch ID. An image sent more than once may come back with several names, joined with `;`.
5. **Sending an image again looks safe.** The same name gets the same ARK, with a new version.
6. **The callback's password can't contain a colon.** Merritt's code would cut it off there.
7. **An error from our endpoint loses the message.** Merritt tries four times, one right after the other, only if it
   can't connect. It doesn't try again after an error such as 500.

## How the fake was made, and how it may differ

It was written from [mrt-ingest](https://github.com/CDLUC3/mrt-ingest) (commit `ed1cb86`, December 15, 2026) and
[mrt-core2](https://github.com/CDLUC3/mrt-core2). `fake_merritt.py` names the Java class behind each behavior.

- It is much faster. The real one queues work, can be put on hold, and may take hours.
- Its ARKs, failure messages and the XML namespace of its answer to a submission are made up.
- It doesn't check the TIFF itself, the collection's settings, or who may write to the collection.
- The real one emails its own staff and the collection's contacts about some failures. The fake sends nothing.
- We assumed Merritt repeats our checksum in its callback, as its code suggests. The worker compares it if it's there.

## Before a test with the real Merritt

**Ask Merritt:**

1. Is there a staging system we can use, with a test collection and its own login?
2. Can that collection have its own callback URL with a login, separate from production's?
3. Which addresses do callbacks come from, so that our endpoint can accept only those?
4. Does your running version honor `notificationFormat=json`, and does it repeat our checksum in the callback?
5. If one file in a manifest can't be downloaded, does the whole batch fail without callbacks? How would we find out?
6. How long can a file wait before you download it? A presigned URL lasts seven days at most, and less when it's made
   with an AWS role's temporary credentials.
7. Can we look up an image's status and ARK by its name, or have old callbacks sent again?
8. Does sending the same `localID` again always keep the ARK?
9. What are the limits on manifest size and on submissions per day?

**On our side:**

- The prototype refuses any address that isn't this machine (`local.require_local`). A real test needs that changed on
  purpose, a callback endpoint Merritt can reach over HTTPS, and real logins in AWS Secrets Manager.
- A presigned URL works for anyone who has it until it expires, and Merritt's logs may contain it.
- Still to design: alarms, a screen for failed and overdue images, limits on calls to the endpoint, and loading the list
  of images already archived.
