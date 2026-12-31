# New CollectionSpace Bulk Media Uploader (prototype)

A prototype of the new Bulk Media Uploader (BMU) for UC Berkeley's CollectionSpace tenants, replacing the
legacy `uploadmedia` Django webapp in `cspace-webapps-common`. It follows the design document,
[New BMU (uploadmedia): High-Level Architecture](docs/design.md), and its UI mockup (`docs/mockup/`).

It implements the design for **PAHMA**. Not built yet: the other tenants, the TIFF quality checks, the audit-log
screen (the audit entries are written), the Restricted Media option and tuning for 1,000-document jobs. The AWS
deployment is built (`deploy/README.md`); what it leaves for later is listed there.

For museum staff, [BMU v2.0: what's changing](docs/bmu-v2-whats-changing.md) compares it with the legacy BMU.

For developers and ops: the [CollectionSpace hosting inventory](https://drive.google.com/file/d/1l4In1IwlmcXnb_7g05Sk5YJgMP3r6OQR/view) (PDF; UC Berkeley sign-in
required) lists what runs today on the hosts of the legacy webapps, the legacy BMU, Solr, the ETL and Glimmer.
[BMU settings and secrets: a guide for Ops](https://docs.google.com/document/d/119ynkoovQ4mkUWEiHBaRncgEivQKw5qkwXtlb-rPVgs/edit)
(Google Doc) says how to change the AWS environments' settings in SSM Parameter Store and the read-only account's
secret in Secrets Manager.

## What it does

- **Sign in** with your CollectionSpace account (HTTP Basic). The BMU reads your permissions
  (`accounts/0/accountperms`) and roles (`accounts/0/accountroles`).
- **Roles.** Every BMU user has one of two CollectionSpace roles, **BMU_Staff** or **BMU_Intern**
  (`ROLE_<tenant id>_BMU_STAFF`, `ROLE_<tenant id>_BMU_INTERN`; named per tenant in its YAML file). The roles carry
  no permissions in CollectionSpace: they only tell the BMU what the user may do. Staff do everything. An intern
  creates drafts and edits the drafts that are open to interns (a draft an intern created; a staff member's is
  staff only); an intern can't submit, can't take over a draft a staff member is editing, can't delete a draft that
  has already run, and sees the Job queue and Finished jobs without changing them. A user with both roles is
  staff. A user with neither can't sign in. A staff account must also be able to create and update Media records,
  create relations, and read Objects, Media, the Person and Organization authorities, vocabularies and the date
  parser (the tenant's `staff_permissions`); otherwise the sign-in is refused with what is missing and a line to
  contact the CollectionSpace administrator. Creating Objects and groups is not required to sign in.
- **Create a job and add files.** The browser uploads each file straight to S3 with a presigned POST (with Retry
  and Remove if an upload fails), reads its EXIF date and orientation, and shows a thumbnail. Accepted: JPEG, TIFF,
  PNG, PDF, WAV, MP3, AAC, MP4 and X3D; other files are skipped with a message. Filenames follow PAHMA's rule: the
  object number, optionally followed by `_` and anything else (`15-1234_a.jpg`, `1-2345_01_b.tif`); a name can be
  corrected in the editor.
- **Edit each document:** its handling (Link to existing object, Link to object (create if missing), Create new
  object + link, Media only (no object)), Restricted, identification number, date (parsed by CollectionSpace's own
  date parser), media types and languages (repeating), creator, contributor and rights holder (autocomplete of
  existing authority terms; values are refNames), description and copyright. The side panel applies changes to
  the selected documents or to all. Handling options can carry presets (PAHMA has none configured). Documents can
  be excluded from a job, or deleted if they created nothing in CollectionSpace. Large jobs are paged, sorted and
  filtered.
- **Groups:** "Create a group of this job's objects" creates one CollectionSpace Group, with the Group title you give it, and adds every linked Object to it.
  Its title is typed, or filled with **Use the job name** or **Use a timestamp** (`bmu-YYYY-MM-DD-HH-MM-SS`).
- **Checks while editing:** each document is checked against CollectionSpace when its file is added and whenever
  it changes, with the results on the row as "Must fix", "Warning" or information: the object found and not
  ambiguous (or not existing, for Create new object + link), permissions (including read permissions each check
  needs), duplicate identification numbers, file type, the date, and that each authority term, language and media
  type still exists (a renamed term is updated to its current name). Protected files (Objects the tenant's rules
  mark sensitive) get no stored thumbnail and a "don't publish" default; the Public portal column shows what the
  public will see.
- **Jobs that collide in the queue:** a job that runs first can change CollectionSpace so that a later job's
  document fails. Each job is also checked against the jobs ahead of it in the queue (a draft against every queued
  and running job), without asking CollectionSpace. "Must fix": a "Create new object + link" document whose Object an
  earlier job creates first; the message names that job and offers "Link to object (create if missing)". "Warning": a
  document with the same identification number as one in an earlier job (both Media records would be created). The
  other order, "Create new object + link" ahead of "Link to object (create if missing)", works and is allowed.
  **Changing the order:** before a staff member's move, Run now, Hold or run time takes effect, the BMU works out the new
  order; if it would make a document fail, it says which and asks ("Move anyway" or Cancel). If they go ahead, the
  job is marked "needs fixing" at once in "Checks now", for everyone looking at the queue; it still runs, and the
  worker fails that document before creating anything for it. **Reorder to avoid failures** (staff) puts the
  queue in an order where nothing fails, moving as few jobs as possible, after showing what will move. It changes
  places only: when a Run now, a run time or a hold decides the order, or no order works, it says so instead.
- **Drafts:** every change is saved as it's made. Anyone in the tenant can see a draft; staff can open any draft,
  and interns only one that is open to interns, one person at a time, with take-over. Drafts expire 30 days after they were last saved (7 if a document is a protected file).
- **Open to interns or staff only.** Each draft shows which it is. Staff switch it either way, with a checkbox on
  the Create / edit job page or a button on the draft's row; making a draft staff only ends an intern's editing of
  it. Each change is in the audit log ("Intern access changed").
- **Submit for review.** An intern who has finished a draft uses **Submit for review…**, the button at the bottom
  of the job where staff have Submit job (an intern has no Submit job button), or on the draft's row in Drafts. It
  is available only when
  no document needs fixing; a document that needs an Object creator doesn't stop it. The draft stays in Drafts,
  becomes staff only, and is marked "Needs review" with who sent it and when; such drafts are listed first. A staff
  member reviews it in the full preview or with Edit and submits it as any draft. The mark comes off when staff submit the job,
  or open it to interns again, which is how they send it back. The intern can't take it back. It never goes to the
  Job queue, which holds only jobs that will run, each with a staff member's sign-in. The audit log records "Sent
  for review".
- **Submit… from Drafts.** Staff can submit a draft from the list or its preview without opening it, when its checks
  found nothing to fix and nobody is editing it. The confirmation says how many documents it has, who created and
  last saved it, and that it runs with the submitter's sign-in; the audit entry names who prepared it.
- **Move to Drafts…** on a queued job takes it out of the queue like Edit (its saved sign-in is deleted), but
  leaves it in Drafts in nobody's editor.
- **Submit job** (only when nothing needs fixing) checks the whole job again with fresh permissions and adds it
  to the end of the job queue, with the submitter's password saved encrypted for at most 96 hours.
- **Job scheduling:** queued jobs start at the tenant's run times (by default every day at 7:00 PM Pacific), one
  job at a time per tenant, in queue order. Staff (see Roles) can change the run days and times, pause and
  resume the queue, reorder it, give a job Run now, its own run time or a hold, and cancel any run. Everyone sees
  when each job will run. A job whose saved sign-in expires while it waits moves back to
  Drafts.
- **The run:** a worker runs each document's steps in order: check the document in CollectionSpace again, create
  the Media record, find or create the Object, attach the file (`PUT media/{csid}/blob`, which creates the Blob),
  relate Media and Object both ways, and add the Object to the job's Group. Before the first document, and again
  just before each one, the worker checks that its terms, languages and media types still exist: a renamed term
  is used under its current name (with a notice); a document whose value no longer exists fails before anything
  is created for it. The same check, just before each document, covers everything else the editor checked: the
  account's permissions, the Object the handling needs (missing, already there for "Create new object + link", or
  matching several) and the staged file. A document that fails it has nothing created, so a change in
  CollectionSpace between submitting and running doesn't leave a Media record without its Object. Each step records its CSID; a step whose dependencies failed is skipped. A rerun runs only
  unfinished steps. Five failed requests in a row, or a refused sign-in, stop the job.
- **Finished jobs:** each job's outcome (Completed, Needs attention, Failed), documents by result and run history.
  View results shows every document's steps and CSIDs, and every failure in plain language (title, explanation,
  what to do, technical detail) from the failure catalog in `backend/bmu/failures.yaml`. **Fix and reschedule**
  (or **Reschedule**, when every failure only needs another run) moves the job to Drafts; a fix that isn't
  submitted within 30 days (7 if a document is a protected file) is reverted. Jobs that need attention or failed can be deleted from the BMU (never from
  CollectionSpace: the BMU only creates records). Completed jobs are removed 30 days after they finish.
- **Credentials:** the password is encrypted at rest (a session key while you're signed in, a separate job key
  while a job waits or runs) and deleted when the run ends, whatever the outcome.

## Layout

| Path | What |
| --- | --- |
| `backend/bmu/` | FastAPI app (`app.py`), worker (`worker.py`), row checks (`rows.py`), job scheduling (`schedule.py`), CollectionSpace client and payloads (`cspace/`), storage (DynamoDB, S3), credential encryption |
| `backend/bmu/tenants/pahma.yaml` | PAHMA configuration: handling options, filename rule, field lists, sensitivity rules, the two BMU roles and what staff must be permitted |
| `backend/bmu/failures.yaml` | The failure catalog: every failure code with its title, explanation and what to do |
| `backend/requirements-sim.in` | The simulated CollectionSpace for development and tests: the `fakecspace` package ([cspace-fakecspace](https://github.com/ets-berkeley-edu/cspace-fakecspace), shared with Serena), pinned; not CollectionSpace. Its image is `deploy/fakecspace.Dockerfile` |
| `backend/tests/` | pytest: unit tests and the full run path with moto (AWS) and the simulated CollectionSpace |
| `bmut/` | Selenium tests of the app in Chrome, on a test stack of their own (`./bmu test`); see [bmut/README.md](bmut/README.md) |
| `frontend/` | Vue 3 + TypeScript app (Vuetify, Pinia, vue-router, axios; Vite, Vitest), built like BOA: see Frontend, below |
| `scripts/check_cspace.py` | Checks the BMU's calls against a real CollectionSpace server |
| `scripts/find_csid.py` | Finds which BMU job created a CollectionSpace record |
| `docker-compose.yml` | Local stack: web, worker, Vue dev server, DynamoDB Local, moto (S3), simulated CollectionSpace |
| `bmu` | Starts, stops and opens the environments (below), and deploys to AWS (`./bmu aws`) |
| `deploy/` | The AWS deployment: production image (`Dockerfile`), Terraform (`terraform/`), per-account settings (`environments/`) and `aws.sh`; see [deploy/README.md](deploy/README.md) |

## Run it locally

Requires Docker.

```sh
cp .env.example .env
# put two random keys in .env (BMU_SESSION_KEY_B64 and BMU_JOB_KEY_B64):
python3 -c "import os,base64;print(base64.b64encode(os.urandom(32)).decode())"
docker compose up --build
```

Open http://localhost:5173. With the simulated CollectionSpace, sign in as:

| User | BMU role | What it shows |
| --- | --- | --- |
| `admin` / `admin` | Staff | Every permission |
| `limited` / `limited` | Staff | Can't create objects or groups |
| `intern` / `intern` | Intern | No CollectionSpace permissions at all: creates drafts and edits the drafts that are open to interns |
| `newstaff` / `newstaff` | Staff | Can only read, so the BMU refuses the sign-in and says what is missing |
| `reader` / `reader` | none | Has neither BMU role, so the BMU refuses the sign-in |

**Interns' checks use a read-only account.** An intern's own account can read nothing, so the lookups an intern's
draft needs are made with the simulator's `bmureader` account (it can't sign in to the BMU and isn't in the Demo
tools' list). The intern is told whether an object was found and whether a file is protected, never why, and
never a record's contents. Nothing is held against the intern's own account: an intern acts for the staff member
who will submit the job.

**Three kinds of result.** The BMU never presents a permission problem as a mistake in the job.

| Kind | Example | How it is shown | Who resolves it |
| --- | --- | --- | --- |
| Problem with the job | Wrong object number, a duplicate identification number | **Needs fixing** on the document (red) | Whoever edits the draft |
| Needs an Object creator | The document would create a new Object, and the signed-in user can't create Objects | Its own status on the document (purple), counted separately, and one line at the top of the job | A staff member who can create Objects, or a different handling |
| Problem with your account | A staff member can't create groups, and the job has a group | One message beside the group; nothing on the documents; only Submit is stopped | The CollectionSpace administrator |

- A user who can't create Objects can still choose "Create new object + link" (the list notes it), to prepare a
  job for a colleague.
- A job is submitted whole, by someone who can create its Objects. A user who can't create Objects can't submit a
  job with such documents, and there is no way to submit only the rest. They leave the draft for a colleague, change
  those documents' handling, have the Objects created in CollectionSpace, or delete those documents from the job
  and add them to a new draft.
- The checks chip in Drafts counts them ("nothing to fix · 3 need an Object creator"). Someone who can create
  Objects reads "3 new Objects" there instead.
- Try it as `limited` (can't create objects or groups) with a file named for an object that doesn't exist, such as
  `20-0990_1.jpg`, and the handling "Link to object (create if missing)".

Submitted jobs wait for the run time (7:00 PM Pacific). To have them start at once while you try things, set
`BMU_ALWAYS_RUN_TIME=true` in `.env` (or start with `BMU_ALWAYS_RUN_TIME=true docker compose up`); pause and hold
still apply. Without it, sign in as `admin` and use **Run now** in the Job queue.

Sample objects (list them with `curl localhost:8180/_fake/objects`):

| Object number | For testing |
| --- | --- |
| `15-1234`, `12-5678`, `15-1240`, `1-2345`, `3-1001`, `3-1002`, `16-4711` | Ordinary objects (a Media record with ID `15-1234` already exists) |
| `3-1003.1` | A part number with a dot, e.g. `3-1003.1_a.jpg` |
| `9-9999` | Two objects share this number |
| `3-1004` | Deleted in CollectionSpace, so searches don't find it |
| `12-2001` | Sensitive: culturally sensitive, Human Remains department |
| `12-2002` | Sensitive: culturally sensitive, another department (its display restriction doesn't count) |
| `12-2003` | Not sensitive: a display restriction at the "preference" level only |
| `12-2004` | Sensitive: from a US site, its usage is burial |
| `12-2005` | Not sensitive: its usage is burial, but it isn't from a US site |
| `12-2006` | Sensitive: from a US site, its name is charm stone |
| `12-2007` | Sensitive: from a US site, "human remains" in its description |

Documents linked to the sensitive ones become protected files automatically. The rules are the tests of PAHMA's
public portal ETL (`backend/bmu/tenants/pahma.yaml`, `sensitivity`, says where each one comes from); confirm the
Object field names they read on the QA tenant with `scripts/check_cspace.py --object <number> --show-object`.

The sample Persons are Madeleine W. Fang, Leslie Freund, Natasha Johnson, Michael T. Black, Linda Waterfield and
Zachary Williams; the sample Organizations are the Phoebe A. Hearst Museum of Anthropology and the University of
California at Berkeley Regents. A search finds the start of a name, as at PAHMA: type `les`, or `*freund` to search
anywhere in it. The languages are English, Spanish, French, German, Chinese, Japanese, Hawaiian
and Navajo (codes `eng`, `spa`, `fre`, `ger`, `chi`, `jpn`, `haw`, `nav`).

The simulator is the `fakecspace` package ([cspace-fakecspace](https://github.com/ets-berkeley-edu/cspace-fakecspace),
shared with Serena; its README lists every `/_fake` control), pinned in `backend/requirements-sim.in` and run from its
own image (`deploy/fakecspace.Dockerfile`), which seeds the BMU's samples above at every start. A change to the
simulator is a new release of the package, then a new pin here. Its state is at http://localhost:8180/_fake/state. A
reset empties it, so seed the samples again after one (Demo tools' reset does both):

```sh
curl -X POST localhost:8180/_fake/reset
curl -X POST localhost:8180/_fake/seed -H 'Content-Type: application/json' -d '{"set": "bmu"}'
```

### Demo tools (demo builds only)

The local stack shows a **Demo tools** pane under the sign-in bar. It collapses to one line (the triangle at its left),
and your browser remembers that. From it you can:

- slow the file transfers: the browser's uploads in Create / edit job (e.g. 1 MB/s), and in job runs, the file uploads
  to CollectionSpace and an added delay per create;
- make the simulated CollectionSpace fail at a step, with a status, a number of times, for matching documents;
- delete, "merge away" (404) or rename a sample Person or Organization, and remove or rename a language;
- reset the simulator, put browser uploads back to full speed, and delete every job in the tenant (except running
  ones) to start a demo afresh;
- **Sign in as:** one button for each of the simulator's users (staff, staff who can't create Objects, an intern,
  and the two accounts the BMU refuses). A click signs you in as that user, as if you had typed their sign-in, and
  loads the app afresh; a draft you had open is closed first. A refused account shows the usual message and leaves
  you signed in as you were. The box is left out against a real CollectionSpace, which has no such list of users;
- **Reset everything:** put the prototype back to how it starts. Every job, draft, uploaded file and audit entry in
  the BMU is deleted, the job schedule returns to its default, and the simulator and upload speeds are reset; you stay
  signed in. It is refused while a job is running, and it only works with the simulated CollectionSpace: against a
  real server the audit log is the record of what the BMU created there;
- see the simulator's sample objects, and copy the commands for the check scripts, the simulator and the tests.

It is off everywhere else, twice over. The pane is only in demo builds: `npm run dev` and `npm run build:demo` include
it, `npm run build` (production) leaves its code out of the bundle. Its server endpoints (`/api/_demo/...`) answer 404
unless the web app runs with `BMU_DEMO=true`, which `docker-compose.yml` sets for the local stack only. They need a
signed-in user. Nothing in them is part of the BMU's design: they drive the simulator's `/_fake` controls below, and
slow a browser upload by sending the presigned form through the web app, which passes it on to S3 at the set speed.
Use large sample files (50 MB or more) to watch a slowed upload: the first few MB fill network buffers at once.

### Changing things in the simulated CollectionSpace

To watch the job queue, or to cancel a run partway, slow the simulated CollectionSpace down so each create and
upload takes a while: `curl -X POST 'localhost:8180/_fake/slow?seconds=2'` (`seconds=0` turns it off). Add
`upload_mbps` to also receive files slowly, so the running job's upload bar ("Now: …, uploading the file" with
the share and MB sent) can be watched with large files: `curl -X POST 'localhost:8180/_fake/slow?seconds=1&upload_mbps=10'`.
To slow the uploads in Create / edit job instead (the browser sends those straight to S3), use Demo tools, or your
browser's network throttling (Chrome DevTools → Network).

To see how the BMU handles terms and languages that change after a document was filled in:

```sh
curl -X POST 'localhost:8180/_fake/delete-term?name=Natasha%20Johnson'              # soft-deleted (how=gone: not found)
curl -X POST 'localhost:8180/_fake/rename-term?name=Leslie%20Freund&to=Leslie%20F.%20Freund'
curl -X POST 'localhost:8180/_fake/delete-language?code=spa'                         # leaves the language list
curl -X POST 'localhost:8180/_fake/rename-language?code=spa&to=Espa%C3%B1ol'
```

A draft shows a deleted term as "Must fix" and takes a renamed one's current name. A queued job's preview says so
too; when the job runs, a document with a deleted value fails before anything is created (`value_missing`), and
one with a renamed term is sent with the current name (notice `term_renamed`).

To see how the BMU reports failures, make the simulated CollectionSpace fail on purpose. A rule is JSON; with
`"agent": "bmu-worker"` it applies only to job runs (not to the editor's checks), and it is used up after one
matching request unless you give `"times"` (0: until cleared):

```sh
fail() { curl -X POST localhost:8180/_fake/fail -H 'Content-Type: application/json' -d "$1"; echo; }
fail '{"step": "upload", "status": 413, "match": "1-2345", "agent": "bmu-worker"}'          # file too large
fail '{"step": "objectSearch", "effect": "none", "match": "15-1234", "agent": "bmu-worker"}' # object gone at run time
fail '{"step": "objectSearch", "effect": "many", "match": "15-1240", "agent": "bmu-worker"}' # several objects
fail '{"step": "media", "status": 400, "match": "12-5678", "agent": "bmu-worker"}'          # Media record rejected
fail '{"step": "relation", "status": 403, "times": 0, "agent": "bmu-worker"}'              # no permission for relations
fail '{"step": "media", "status": 401, "agent": "bmu-worker"}'                             # sign-in failed (job stops)
fail '{"step": "media", "status": 503, "times": 0, "agent": "bmu-worker"}'                 # outage: 5 in a row stop the job
fail '{"step": "mediaSearch", "effect": "many", "agent": "bmu-worker"}'                    # ID in use since submission (notice)
fail '{"step": "group", "status": 400, "agent": "bmu-worker"}'                             # the job's group can't be created
fail '{"step": "termRead", "status": 503, "match": "7475", "agent": "bmu-worker"}'         # a term can't be read at run time
curl localhost:8180/_fake/fail            # list the rules
curl -X DELETE localhost:8180/_fake/fail  # clear them
```

`match` is compared with the document's identification number, filename, object number and group title (for
`termRead`, the term's short identifier or display name). Steps: `media`, `upload`, `objectSearch`,
`objectCreate`, `relation`, `mediaSearch`, `group`, `termRead`. Leave out `agent` to make a rule apply to the
editor's checks as well. The package's README has the rest (`path` instead of a step, for any request).

To use the Lyrasis QA tenant instead, start `./bmu up qa` (see Several environments below), or set
`BMU_CSPACE_URL=https://pahma.qa.collectionspace.org` in `.env`, and sign in with a QA account. Records created there
stay (the BMU never deletes).

## Several environments: simulator, PAHMA QA, AWS, and the UI mockup

`./bmu` starts, stops and opens each environment. The two local ones can run at the same time: each is its own Docker
Compose project with its own ports, data, session cookie and label, shown on the sign-in page, in the header and in
the browser tab's title (orange when the CollectionSpace is a real server).

| Command | What | Address |
| --- | --- | --- |
| `./bmu up sim` | Local, simulated CollectionSpace, Demo tools on (sign in as `admin` / `admin`) | http://localhost:5173 |
| `./bmu test` | The Selenium tests (`bmut/`) on a fresh local stack of their own, with the simulator; left running afterwards (`./bmu test-down` stops it) | http://localhost:5573 |
| `./bmu up shared` | Local, like `sim`, but with the simulator shared with Serena (`./serena up shared`), so a file the BMU uploads can come out of Serena. Needs a clone of [cspace-fakecspace](https://github.com/ets-berkeley-edu/cspace-fakecspace) beside this one (or `FAKECSPACE_DIR`); starts its simulator if it isn't running (http://localhost:8680) | http://localhost:5673 |
| `./bmu up qa` | Local, against the PAHMA QA tenant, with your own QA account; `BMU_QA_TENANT=ucjeps ./bmu up qa` uses UCJEPS QA instead. **Jobs create real records, which stay.** Demo tools off | http://localhost:5273 |
| `./bmu aws deploy` | Deploys to AWS (default: Richard's personal account, against the PAHMA QA tenant; real records). See [deploy/README.md](deploy/README.md) | `https://….cloudfront.net` |
| `./bmu open aws` | The AWS deployment, at the address `./bmu aws deploy` saved (or `BMU_AWS_DEV_URL`) | — |
| `./bmu open mockup` | The UI mockup (`docs/mockup/bmu-mockup.html`) | — |
| `./bmu open home` | A start page linking all of them (`docs/start.html`) | — |

Also `./bmu status`, `./bmu logs sim|qa|shared [service]`, `./bmu down sim|qa|shared|all` and `./bmu urls`. The local
environments use the keys in `.env`; neither stores a password (`BMU_QA_TENANT` picks the QA museum, and `BMU_QA_CSPACE_URL` points
the QA one at another server). Switching museums: `./bmu down qa` first, since the local tables keep the jobs.
In `shared`, the BMU reaches PAHMA's store of the shared simulator as `http://pahma.fakecspace:8180` on the Docker
network `fakecspace-shared` (`docker-compose.shared.yml`), and its samples are seeded there. Demo tools never reset
that simulator, since a reset would empty Serena's records too: stop it (`docker compose -p fakecspace-shared down`)
and start `./bmu up shared` again for a fresh one. `./bmu down shared` leaves it running, for Serena.
Plain `docker compose up` still starts the simulator environment as before; the ports, label and cookie name are
variables in `docker-compose.yml` (`BMU_UI_PORT`, `BMU_API_PORT`, `BMU_S3_PORT`, `BMU_DYNAMODB_PORT`, `BMU_SIM_PORT`,
`BMU_ENV_LABEL`, `BMU_COOKIE_NAME`) with the simulator's values as defaults. The label in the app's header and on the
sign-in page ends with the build, so it's clear which code is running: `./bmu` sets `BMU_BUILD` to the clone's branch
and commit, with "+ local changes" when some aren't committed; in AWS it is the image's tag, which starts with the commit.

The UI mockup in `docs/mockup/` is kept in step with the prototype: the same layout and functionality, not the same
look (it is plain HTML and doesn't use Vuetify). A change to what a screen shows or does is made in both. This file is the only
copy: the hosted copy that used to be republished from it is no longer kept up to date (October 5, 2026).

## Development without Docker

```sh
cd backend && python3.11 -m venv .venv && . .venv/bin/activate \
  && pip install --require-hashes -r requirements-dev.txt && pip install --no-deps --no-build-isolation -e . && pytest -n auto
cd frontend && npm ci && npm run lint && npm test && npm run typecheck && npm run build
```

The backend installs exact versions, checked against their hashes, from `backend/requirements*.txt`; the frontend's
are in `frontend/package-lock.json`. The requirements files are generated from the `.in` files beside them
(`backend/requirements.in` for the app, `requirements-dev.in` for the tests) by `backend/pin-requirements.sh` and never
edited by hand: to add or upgrade a Python package, change the `.in` file (or pass `--upgrade-package <name>`), run the script with Python 3.11 and commit the result:

```sh
python3.11 -m venv /tmp/bmu-tools && . /tmp/bmu-tools/bin/activate
pip install --require-hashes -r backend/requirements-tools.txt
backend/pin-requirements.sh                       # or: --upgrade, --upgrade-package boto3
```

## Frontend

The frontend is built like UC Berkeley RTL's other applications: BOA (`github.com/ets-berkeley-edu/boac`), Damien
and Diablo. In common with them: Vuetify 3 with components registered by hand (`src/plugins/vuetify.ts`), icons from
`@mdi/js`, Pinia stores (`src/stores/`), vue-router (`src/router.ts`), axios for the BMU API in function modules
(`src/api/`), and one set of ESLint rules (`npm run lint`). The light theme's colours and Verdana are BOA's. Unlike
those apps, the BMU keeps its TypeScript type check and its Vitest unit tests.

Three rules are the BMU's own:

- **`X-BMU` is an axios default** (`src/lib/axios-utils.ts`), so no call to the API can leave out the header that
  guards it against cross-site requests. Use axios only for the BMU API; files go to S3 with their own request.
- **`v-html` is a lint error.** Text from CollectionSpace and from file names is only ever shown as text.
- **`npm audit` stays clean.** That is why two of BOA's lint packages are left out (see `eslint.config.js`), and why
  axios is one release ahead of BOA's.

**Pages.** Sign-in is `views/Login.vue`. The signed-in frame is `views/BaseView.vue`: the app bar with the user menu
(Dark or Light mode, Sign out), and the four tabs, each a page with its own address (`/job`, `/drafts`, `/queue`,
`/finished`; `src/router.ts`, guards in `src/auth.ts`). What the tabs share about the job being worked on is in
`src/stores/job-edit-session.ts`. Create / edit job stays alive behind the other tabs, so its uploads go on. The draft
open there is part of the address (`/job/<job id>`), so a reload, a bookmark or Back reopens it; `/job` alone is a
new, empty job. The store's `jobPath` is that address, and `views/EditJob.vue` keeps the address and the open draft
in agreement.

**Create / edit job** (`views/EditJob.vue`, `components/job/`): `JobEditor.vue`, one `DocumentRow.vue` per document,
`BulkPanel.vue`, and shared pieces in `components/util/` (`AuthorityInput`, `DateInput`, `RepeatingSelect`,
`Pagination`, `SortableColumnHeader`, `DocumentThumbnail`, `FailureAlert`). Three things there are deliberate,
because a page can hold 100 documents:

- Each row's checkboxes and its handling list are native elements, as in BOA's and Damien's tables; a Vuetify
  component for each would be drawn hundreds of times a page.
- A document's expanded fields are inside `v-lazy`, so they are drawn when scrolled into view. "Expand all" on 100
  rows would otherwise take seconds.
- `JobEditor` gives every row the same handler functions (`@edit="edit"`, and the row passes itself back), and the
  list of other file names as a function. A handler written inline per row makes every row redraw on any change.

**Drafts and Job queue** (`views/Drafts.vue`, `views/Queue.vue`): `DraftsList.vue`, `QueueList.vue` with
`QueueSchedule.vue` (the schedule banner, Schedule settings, Pause and Resume), `JobActions.vue` with
`DeleteJobConfirm.vue`, `JobDetails.vue` and `JobDocumentsTable.vue` (an expanded job), and `JobPreview.vue`, all in
`components/job/`.

**Finished jobs** (`views/Finished.vue`): `FinishedJobs.vue` (the list, and a job's results in the same page),
`JobResults.vue` (run history and every document's steps) and `FinishedJobActions.vue` (View results, Fix and
reschedule or Reschedule, Delete), in `components/job/`.

**Job lists and ids.** In each of the three lists a job is a `<tbody id="job-<id>">` holding its row, its
confirmation and its details; a confirmation (Delete, Take over, Edit, Cancel run, Submit, Submit for review, Move to Drafts) opens in a full-width row under
the job. Every control has an id, built from the job's id or the document's number rather than its position
(`job-<id>-edit-btn`, `job-<id>-status`, `result-<n>`, `run-<n>`), and state can be read from the page (a chip's
text, `aria-expanded`, `aria-busy`). The browser tests planned for later rely on both; don't rename an id without
need. A list says "Loading…" (`drafts-loading`, `queue-loading`, `finished-loading`, with `aria-busy`) until the
server's first answer, so it never reads as empty before it knows.

**Demo tools** (`components/demo/DemoPane.vue`, `src/lib/demo.ts`) are in demo builds only (`npm run dev`,
`npm run build:demo`); a production build leaves their code out, and the server answers 404 to them unless
`BMU_DEMO=true`.

**Styles.** Light or dark follows Damien: the system's setting until the user picks one in the menu, which is then
remembered in the browser (`prefersDarkMode`). Both are Vuetify themes in `src/plugins/vuetify.ts`. Use Vuetify's
utility classes and theme colours first; what several screens share is in `src/assets/styles/bmu-global.css`
(native checkboxes, selects and inputs, link buttons, the row toggle, job lists), and what one component needs is in
its own scoped style. There is no other stylesheet.

Two accessibility rules live in `bmu-global.css` and in the components: keyboard focus draws a solid outline on
buttons, tabs, list items and links (Vuetify's own mark is a faint tint), and nothing clickable is smaller than 24
pixels (WCAG 2.2, target size), so don't combine `size="x-small"` or `density="compact"` with a button.

## Checking against the real CollectionSpace

The CollectionSpace calls in `backend/bmu/cspace/client.py` were checked against the PAHMA QA tenant. To
recheck them (for example against another tenant), run the check script from a machine that can reach the
server. It is read-only unless you pass `--create`.

```sh
pip install --require-hashes -r backend/requirements.txt && pip install --no-deps --no-build-isolation ./backend
export CSPACE_URL=https://pahma.qa.collectionspace.org CSPACE_USER=... CSPACE_PASSWORD=...
python scripts/check_cspace.py --object <an existing object number> --term <3+ letters of a person's name>
python scripts/check_cspace.py --object <number> --show-object   # the Object's fields and the sensitivity verdict
python scripts/check_cspace.py --vocabularies                    # the Person and Organization vocabularies
python scripts/check_cspace.py --roles                           # your roles, your BMU role, and what a staff account lacks
python scripts/check_cspace.py --terms person:<short id> ...     # read terms as the BMU does (deleted, merged, renamed)
python scripts/check_cspace.py --create                          # also creates one test Media/Object pair (BMU-TEST-<time>)
```

## Security notes

- Passwords are never stored in plain text or logged. The session cookie is httpOnly and SameSite=Strict,
  and state-changing API calls also require an `X-BMU: 1` header.
- In AWS, set `BMU_CRYPTO_MODE=kms` with separate KMS keys for sessions and jobs
  (`BMU_KMS_SESSION_KEY_ID`, `BMU_KMS_JOB_KEY_ID`); the local mode uses keys from the environment. The
  Terraform code (`deploy/terraform/`) sets these, with key policies that let only the web app use the session key and
  only the worker decrypt with the job key.
- File uploads go directly from the browser to S3 with a write-only presigned POST for one key
  (`staging/<tenant>/<job>/<row>/<random>`), the file's size (at most 2 GB for now) and content type, for
  15 minutes; in AWS each museum's files use that museum's KMS key (`BMU_S3_KMS_KEY_IDS`, set by Terraform), and the bucket policy refuses any other. The worker checks each file's real type from its
  first bytes before streaming it to CollectionSpace. A staged file is deleted as soon as its upload to
  CollectionSpace succeeds; a protected file's staged upload is also removed 7 days after its job stopped. No
  presigned download URLs are given to anyone; thumbnails are served by the web app after checking the session.
- Sessions end after 30 minutes without activity (`BMU_SESSION_IDLE_MINUTES`) or 8 hours in all
  (`BMU_SESSION_HOURS`); the lists' background refreshes don't count as activity.
- Everything only staff may do (submitting, the schedule, the queue, finished jobs) reads the user's roles from
  CollectionSpace again each time, so removing the BMU_Staff role takes effect at once.
- **The read-only service account** is the one CollectionSpace sign-in the BMU keeps (design: Roles). Interns have
  no permissions in CollectionSpace, so they can't browse records or images there; the lookups their drafts need
  are made with one account per museum whose role, BMU_Reader, can read and nothing else.
  - Its user name and password are a secret in AWS Secrets Manager, one per museum (`BMU_READER_SECRET_IDS`). Only
    the web app's task role may read them. Terraform creates each secret empty; `./bmu aws reader-secret <museum>`
    sets it, so the password is never in the code, a settings file or Terraform's state. The web app keeps it in memory for 5 minutes
    (`BMU_READER_CACHE_SECONDS`) and never writes it to a table, a file or a log.
  - It is used only for an intern's checks, autocomplete, vocabularies and date previews. Staff always use their
    own sign-in, and every record is created with the submitting staff member's credentials.
  - An intern gets minimal answers: found or not, protected or not, and term names. Not why a file is protected,
    not an object's access notes, not the CSID, contents or images of a record the checks found. (The CSIDs of
    records a job's runs created are shown to everyone, interns too.)
  - Every lookup is counted against the intern who caused it and logged, and each intern is limited to 20,000 an
    hour (`BMU_READER_LOOKUPS_PER_HOUR`). That bounds how much an intern can look up, and the log records it, but it
    doesn't stop someone from testing thousands of object numbers an hour (design doc, Roles).
  - Change the password every 90 days, and whenever a staff member who could read the secret leaves
    ([deploy/README.md](deploy/README.md)).
  - Locally the account comes from `BMU_READER_USER` and `BMU_READER_PASSWORD` (the simulator's `bmureader`).
    Against PAHMA QA, `./bmu up qa` takes them from `BMU_QA_READER_USER` and `BMU_QA_READER_PASSWORD` in your
    shell; without them an intern's documents are checked with the intern's own sign-in.

## Audit log

The audit table records, with who and when: every run (each document's filename, object number, CSIDs and error
codes, in S3 under `audit/` for runs over 100 documents), submitted jobs, moves to Drafts, take-overs, jobs
becoming Completed, row and job deletions, expired and reverted drafts, expired Completed jobs, expired sign-ins,
removed protected uploads, and every schedule and queue change (schedule changed, queue paused or resumed, Run
now, run time set or cleared, job held or released, queue reordered, run cancelled). A finished run and its audit
entry are written together, and the run keeps the entry's key. Each record the BMU creates is also indexed by its
CSID, so you can find which job made it, even after the job is deleted:

```sh
cd backend && python ../scripts/find_csid.py <csid>
```

## License

Copyright ©2026 The Regents of the University of California. The BMU carries the same license as UC Berkeley RTL's
other applications, such as BOA: free to use, copy, modify and distribute for educational, research and not-for-profit
purposes; commercial use needs a license from UC Berkeley's Office of Technology Licensing. See `LICENSE`.
