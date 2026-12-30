# bmut: the BMU's Selenium tests

Browser checks of the BMU on a local stack with the simulated CollectionSpace, written as the team writes them for
BOA (bea), Damien (mrsbaylock), Diablo (xena) and Serena (serenade): pytest, with a page object per screen in
`pages/` and the tests in `tests/`. They run only against the local test stack, never QA, AWS or production: they
sign in with the simulator's synthetic accounts and create jobs. The one exception is `readonly/`, a few checks that
never sign in and send only GET requests, for after a deploy (see Read-only checks after a deploy, below).

## Running it

```
./bmu test                      # starts the test stack afresh, runs every test (headless)
./bmu test -k sign_out --headed # one test, with the browser showing
./bmu test-down                 # stops the test stack
```

Needs Docker, Python 3.11 (or `BMUT_PYTHON` naming one) and Chrome. The first run makes `bmut/.venv`; Selenium Manager (part of Selenium) finds
the matching chromedriver. A run takes the stack's start-up (a few minutes the first time, while the images build)
plus the tests.

- **Its own stack.** `./bmu test` runs the Docker Compose project `bmu-test` on its own ports (the app 5573, the API
  8500, the simulator 8580, moto 9500, DynamoDB 8501), so it never touches the stack you use by hand
  (`./bmu up sim`). Every store is in memory and each run starts the stack afresh, so every run begins from the same
  data. It makes its own session and job keys each run, so it needs no `.env`.
- **Every moment is a run time** (`BMU_ALWAYS_RUN_TIME=true`), so a submitted job runs at once. The worker looks for
  jobs every quarter second there (`BMU_WORKER_POLL_SECONDS`), not every 2 seconds.
- **It's left running afterwards**, to look at what a failed test saw: http://localhost:5573 (`admin` / `admin`).
- **When a test fails,** its screenshot and the page's HTML are saved in `bmut/.run/failures/`, and the test's report
  says so.
- The suite refuses to run unless `./bmu test` started it (`BMUT_STACK=test`) on a localhost address.
- **CI runs it too**: the `bmut` job in `.github/workflows/ci.yml`, on every pull request and push to `main` that
  changes more than documentation, on GitHub's Linux runners (Docker and Chrome come with them; `BMUT_PYTHON` points
  `./bmu test` at setup-python's Python). When it fails, the run's artifacts hold `bmut-failures` (the screenshots
  and page HTML), and the log ends with each service's last 200 lines. It isn't a required check yet (testing
  checklist section 17). Still run `./bmu test` yourself before pushing a UI change: it's quicker than waiting for CI.

## Read-only checks after a deploy

```
./bmu test-readonly https://bmu.cspace.berkeley.edu       # production
./bmu test-readonly https://bmu-qa.cspace.berkeley.edu    # ucb-qa
./bmu test-readonly https://bmu.cspace.berkeley.edu --headed -k museums
```

`readonly/test_after_deploy.py` checks what anyone sees signed out: the sign-in page (heading, the note about the
password, labelled fields), the environment label and museums that `/api/env` gives, the browser tab's title, the
keyboard starting at the username, every page's address sending you to sign in first (and which ones it remembers
to return to), and no errors in the console. It needs no stack: `./bmu test-readonly` only makes `bmut/.venv` if
there isn't one. `./bmu test` runs them too, against the test stack, so CI keeps them working.

**They never sign in.** Signing in isn't read-only: it stores a session, and opening a draft or the queue saves check
results. Three things keep these tests read-only, whatever a test does (`readonly/conftest.py`):

- their page object refuses to type, click or choose files;
- every page gets a script, before its own, that refuses any request but GET (fetch, XMLHttpRequest, beacons, form
  submissions); the first test, `test_the_guard_refuses_everything_but_get`, proves it on a dead local address,
  never the deployment;
- after every test, Chrome's own network log must show only GET requests, none with credentials, the page must have
  refused nothing, and the browser must hold no cookie. Any of these fails the test.

The main suite's guard is unchanged: its tests still refuse anything but the test stack. `readonly/` has a `base_url`
of its own (`BMUT_READONLY_URL`, set by `./bmu test-readonly`). A new read-only check goes in `readonly/`, uses
`ReadOnlyPage` (or only waits and reads), and never signs in. `scripts/smoke_check.py` checks the same deployment
without a browser (deploy/README.md, Checking a deployment, read-only).

## How the tests are ordered

- **Each test has its own browser**, so a sign-in or a dark-mode choice ends with the test. A file that works
  through drafts as people would keeps one browser per user for all its tests instead (`admin`, `intern`, `limited`;
  `conftest.signed_in_browser`): a second sign-in as the same user is a session of its own, and finds a draft the
  first has open held by it. A failed test saves a screenshot of each browser it used.
- **The files run in `conftest.py`'s `FILE_ORDER`**: what only looks first (the read-only checks, sign-in, then the tabs), then what changes
  the stack's data (the job flow, then roles, three kinds of result, Submit for review, Drafts and Job queue, Create /
  edit job, drafts and their addresses, the rest of roles, Finished jobs, jobs that collide in the queue, and last Demo
  tools, which deletes every job). Each file's tests run in file order, never in parallel or shuffled. A new file goes
  where its changes belong.
- **A test that builds on an earlier one** says so with `@pytest.mark.after("test_name")`: if that test didn't pass,
  it's skipped rather than failing for the same reason.

## Waiting

Every wait goes through `Page` (`wait_for`, `wait_for_text`, `wait_until`…), which looks again every 0.05 seconds
(`POLL`). Don't use Selenium's `WebDriverWait` directly: it sleeps half a second between looks, and that was four
fifths of the suite's 7 minutes until December 2026. Things to know when writing a test:

- A check that opens the page again each time it looks takes `every=POLL_RELOADING` (half a second), so the page has
  time to load.
- The app puts the focus on a page's heading half a second after it opens, and the tests are now faster than that.
  `Page.type` types again if the focus took its keys; an authority field drops unpicked text when it loses the focus,
  so use `EditorPage.find_term` for those.
- A look that Chrome drops because the page is being replaced ("aborted by navigation") is made again. A click that
  meets it isn't, since the click may be what changed the page. Any other browser error fails the test at once.

## Where the tests come from

`docs/testing-checklist.md` says what to check by hand; each test's docstring names the section and step it automates.

| Tests | What |
| --- | --- |
| `readonly/test_after_deploy.py` | Read-only checks after a deploy (above), signed out and with GET requests only: the page's guard, the sign-in page, the environment label and museums from `/api/env`, the tab's title, the keyboard at the username, every page's address asking to sign in first, no console errors |
| `tests/test_sign_in.py` | Sign-in and sign-out (section 2): returning to the page asked for, a wrong password, empty fields (no request sent), the environment label, accounts refused at sign-in with what they lack (`newstaff`, `reader`, and the read-only account `bmureader`; sections 2i, 2k), signing out, a session that ended |
| `tests/test_tabs.py` | Tabs as pages (section 2): a reload keeps the tab, Back goes through the tabs, the browser tab's title, Page not found, dark mode |
| `tests/test_job_flow.py` | One job from start to finish (sections 2, 2a, 2b): naming a job gives the address its id, two files upload and are found in CollectionSpace, a reload keeps the draft, Drafts and back, Submit lands on Job queue, and the run ends Completed in Finished jobs |
| `tests/test_roles.py` | Roles (sections 2i, 2j, 2k), as `admin` and `intern`: the Intern chip and the Job queue's controls, "Staff only" and "Open to interns" drafts, what an intern can't edit and why, Open to interns from Drafts and from the editor, Submit… from Drafts (and off when a document needs fixing), an intern's checks through the read-only account (a missing Object, a protected file and an access note, without the reasons staff see) |
| `tests/test_three_kinds_of_result.py` | Three kinds of result (section 2l), as `limited`, `admin` and `intern`: "Needs an Object creator" in the document, the job's purple line and the bar, Submit job off until the document is deleted, the Drafts chip for each user, `admin` submitting it to Completed, the group problem that stops only Submit |
| `tests/test_submit_for_review.py` | Submit for review (section 2m), as `intern` and `admin`: off while a document needs fixing, then sent from the editor and from Drafts; the "Needs review" mark, first in Drafts and staff only; the mark kept through a staff edit, cleared by Open to interns, and gone after Submit… and Move to Drafts |
| `tests/test_drafts_and_queue.py` | Drafts and Job queue (sections 2c, 2i, 2j): a draft's line, details and full preview, Expand and Collapse all, sorting, Take over… from a second session, deleting a draft; with the queue paused, two queued jobs, Run now, Hold, Set run time, the arrows, what an intern sees, Move to Drafts…, Edit on a queued job, and no Preview button on the rows (2n) |
| `tests/test_editor.py` | Create / edit job (sections 2a, 2b), as `admin` and a second `admin` session: editing each kind of field, kept after a reload; handling, Restricted and Exclude with the status chip and Public portal column; deleting a document; "Change selected documents"; sorting by each column, paging, page size and "Show documents with problems"; a group, through to its run; a failed browser upload and Retry; the locked banner and Take over |
| `tests/test_focus_and_scroll.py` | Focus without a jump back to the heading (section 36), as `admin`, on a draft of 24 documents: scrolling just after the editor opens is kept, and the heading still gets the focus; a new page opens at the top; each tab puts the focus on its heading; a document's Delete, pressed at the bottom of the window, brings its confirmation into sight, and Cancel goes back to Delete without moving the page |
| `tests/test_drafts_and_addresses.py` | Drafts and their addresses (sections 2, 2b, 2j, 12), as `admin`, a second `admin` session, `limited` and `intern`: New job no longer holds the draft, and Back reopens it; a deleted draft's old address; Delete selected's "Deleting…" rows and button (Chrome slows the requests down); a change refused after a take-over, the other session keeping its value; sign-out letting another user edit without Take over; an intern's change refused, with the reason, once staff make the draft staff only |
| `tests/test_roles_more.py` | Roles, the rest (sections 2i, 2k, 12), as `admin`, `intern` and `limited`: Demo tools' Sign in as box, its users (not the read-only account), a refused account leaving you as you were, and a user who is let in; an intern's Creator search, Language list and date preview through the read-only account; staff submitting an intern's draft, run under `admin`; an intern's Delete off in a fix; the bulk Group list without the groups permission |
| `tests/test_finished_jobs.py` | Finished jobs (section 2d) and Replace file (2a), as `admin` and `intern`: jobs that need attention, fail and complete (failures set in Demo tools); the list, its sorting and Expand all; a job's details and results, with "Show technical details"; Fix and reschedule or Reschedule; "Removed" on a completed job; Fix and Delete off for an intern; deleting from the list and from the results; Fix and reschedule with a replacement file, to Completed |
| `tests/test_queue_collisions.py` | Jobs that collide in the queue (section 2g), as `admin` and `intern`: a second "Create new object" for the same object refused at Submit, "create if missing" submitting; a move, Run now or Hold that would fail asks first; "Move anyway" flags the job in both browsers; Reorder to avoid failures; "Run now anyway", and the run: B Completed, A Needs attention with "Object already exists" |
| `tests/test_demo_tools.py` | Demo tools (sections 2e, 2h), as `admin`; runs last, since it deletes every job: the pane collapsing and remembering it; a failure counted down by a run and cleared; a deleted person and a renamed language listed in the pane, and the person in a draft's checks; Delete all jobs… and Reset simulated CollectionSpace; Reset everything…, refused while a slowed-down job runs, Cancel changing nothing, then empty lists and the default schedule, still signed in; a new job after it, to Completed |

The files are named for the simulator's sample Objects (the fakecspace package's BMU set, `seeds.py`: `BMU_OBJECTS`
and `BMU_SENSITIVE_OBJECTS`; the simulator's image seeds it at every start), or for object numbers it doesn't have (20-0777, 20-0990 and up) where a test needs a missing
Object, and the image is a 20-pixel JPEG from the frontend's fixtures (`files.py`). A test that needs a run to fail
sets the failure in Demo tools ("Make CollectionSpace fail", `DemoPage.add_failure`), naming one file so only that
document fails; for a failed browser upload, which Demo tools can only slow down, the test has Chrome block the
stack's S3 address instead. Every moment is a run time on the
test stack, so a test that needs jobs to wait in the Job queue pauses the queue first and resumes it afterwards
(`QueuePage.pause`).

Chrome's password manager is off in the tests' browsers: after signing in as `intern` / `intern`, a password on
Chrome's list of leaked ones, its "Change your password" bubble took every key and click the test sent.

## Packages

Pinned with hashes in `requirements.txt`; change `requirements.in` and run, with Python 3.11 and the pip-tools in
`backend/requirements-tools.txt`:
`pip-compile --generate-hashes --allow-unsafe --strip-extras -o requirements.txt requirements.in`. Dependabot
(`.github/dependabot.yml`) proposes updates every Monday. The suite needs nothing beyond pytest and Selenium.
