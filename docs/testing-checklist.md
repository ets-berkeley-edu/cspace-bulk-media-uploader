# BMU testing to do (checks by hand)

These are things Claude couldn't test, to be checked by hand. The list was started on October 3, 2026, after parts 1 and 2 of the Vuetify conversion were merged (PRs #36 and #37), and a section was added for each later piece of work. Tick an item when it's done, and note anything odd under it.

This list moved into the repository on October 5, 2026, from "BMU Testing To Do" in Richard's personal Claude account. That copy is no longer kept up to date. Change this file through pull requests, like `docs/design.md`. When a pull request needs checks by hand, add a section here in the same pull request.

Each section was written for its own branch. Later work has changed some screens, so where a step no longer matches `main`, the step says what replaced it. The automated test counts quoted in sections 1 and 2a are the counts at that time. Today, expect every test to pass.

Steps marked *Automated* are checked by the Selenium tests in `bmut/` (named after the mark), which CI runs on every pull request that changes code (`bmut/README.md`): they needn't be done by hand while those tests pass. *Partly automated* says what the tests don't check, and only that part is left to do by hand. A pull request that adds a bmut test marks the steps it covers, as its docstring names them. Marked on October 30, 2026, for the 46 tests then in `bmut/`. Section 19's 22 tests marked theirs on October 29.

Already done on October 3: a quick look at `./bmu up sim`, and browser uploads continuing while on other tabs.

## 1. Backend suite (5 minutes)

Not run for parts 1 or 2. The only backend change was the license line in `backend/pyproject.toml`.

- [ ] On `main`, run the full backend suite: `cd backend && pytest -q -n auto`. Expect every test to pass (328 on October 3).

## 2. The new frame, in `./bmu up sim` (15 minutes)

Start with `./bmu up sim`, open http://localhost:5173.

**Sign-in**

- [ ] *Automated:* `test_sign_in_returns_to_the_page_asked_for`. Signed out, open http://localhost:5173/queue directly. Expect the sign-in page; after signing in, expect the Job queue tab, not Create / edit job.
- [ ] *Automated:* `test_a_wrong_password`. Sign in with a wrong password. Expect the reason in red under the fields, the password field emptied, and the username kept.
- [ ] *Automated:* `test_empty_fields_ask_without_a_request`. Click Sign in with both fields empty. Expect "Enter your CollectionSpace username and password." and no request to the server.
- [ ] *Automated:* `test_the_environment_label`. The environment label ("Local · simulated CollectionSpace"), followed by the branch and commit the stack was built from ("· main @ 1a2b3c4"), shows above the sign-in card and in the app bar.

**Tabs as pages**

- [ ] *Automated:* `test_a_reload_keeps_the_tab`. On each of the four tabs, reload the browser. Expect to stay on the same tab.
- [ ] *Automated:* `test_back_goes_back_through_the_tabs`. Click through several tabs, then use the browser's Back button. Expect to go back through the tabs.
- [ ] *Automated:* `test_the_browser_tabs_title_names_the_page`. The browser tab's title names the page, for example "Drafts | BMU · Local · simulated CollectionSpace".
- [ ] *Automated:* `test_page_not_found`. Open http://localhost:5173/nonsense. Expect "Page not found" with a button back to Create / edit job.

**The job being worked on, across tabs**

- [ ] *Partly automated:* `test_the_draft_in_drafts_and_back`; the same expanded row and selection by hand. Start a job and add a few files. Go to Drafts and back. Expect the editor exactly as you left it (same rows, same expanded row, same selection).
- [ ] With a large file uploading (Demo tools: slow the browser upload), go to Job queue, wait, come back. Expect the upload to have continued or finished.
- [ ] *Automated:* `test_a_drafts_line_details_and_preview`. From Drafts, click Edit (or Continue editing) on a draft. Expect Create / edit job to open with that draft.
- [ ] From Drafts, open the preview of a different draft while one is open in the editor: expand that draft and click "Open full preview". (Rows had a Preview button until October 5, 2026; see 2n.) Expect the preview inside the Drafts tab; go to Create / edit job and expect your open draft untouched.
- [ ] *Partly automated:* `test_submit_and_the_run`; closing the message with its × by hand. Submit a job. Expect to land on Job queue with the blue message saying when it runs. Close the message with its ×.
- [ ] *Automated:* `test_new_job_releases_the_draft_and_back_reopens_it`. Click New job while a draft is open. Expect an empty editor; in Drafts, the earlier draft is no longer shown as being edited by you.

**Sign out and session end**

- [ ] *Automated:* `test_sign_out_releases_the_draft` (signing in again as `limited`). Open a draft, then use the menu under your username to Sign out. Sign in as a different user: expect to be able to edit that draft without "Take over".
- [ ] *Automated:* `test_a_session_that_ended_returns_to_the_tab`. Let a session time out (or delete the `bmu_session` cookie in the browser's developer tools), then click something. Expect the sign-in page with the reason shown in a yellow box; after signing in, expect to return to the tab you were on.

**Dark mode**

- [ ] *Partly automated:* `test_dark_mode_and_back`; the whole page going dark, and the choice surviving a sign-out by hand. In the menu under your username, choose Dark mode. Expect the whole page to go dark, the menu item to read "Light mode", and the choice to survive a reload and a sign-out.
- [ ] Look at each tab in dark mode for anything unreadable. The old tab contents are greyer than the frame until they are converted; that is expected. Unreadable text or white boxes are not.
- [ ] Clear the choice (developer tools: remove `prefersDarkMode` from Local Storage) and reload. Expect the page to follow the Mac's light or dark setting.

**View-only account (replaced by the roles work)**

- Since roles part 1 (2i), a user without create and update on Media records is refused at sign-in: there is no "View only" mode. Test it with the `newstaff` user in 2i.

**Demo tools**

- [ ] The Demo tools pane opens, collapses and remembers its state; one control works (for example, slow the browser upload). It moved inside the new frame unchanged, but was never run against the real simulator.

**Keyboard and screen reader (optional, 5 minutes)**

- [ ] From a fresh page load, press Tab once. Expect a "Skip to main content" link to appear at the top left.
- [ ] Open the user menu with the keyboard (Tab to it, Enter), move with the arrow keys, close with Escape.

## 2a. Create / edit job after part 3 (20 minutes)

Once `feature/vuetify-editor` is merged (or on that branch), in `./bmu up sim`. This screen was rebuilt; Claude saw it only in screenshots against a stand-in API.

- [ ] Backend suite still 328 passed (no backend file changed).
- [ ] *Partly automated:* `test_name_a_job_and_add_files`; dropping files, and thumbnails and progress by hand. Drop files on the drop area, and pick files with "browse". Rows appear, thumbnails load, uploads show progress and finish.
- [ ] *Automated:* `test_edit_each_kind_of_field_and_reload`. Expand a row, edit each kind of field: file name, object number (and "Use parsed value"), date, media type (and "Add an additional type"), creator (type three letters, pick from the list with mouse and with arrow keys), description, language. Reload the page: the edits are kept.
- [ ] *Automated:* `test_handling_restricted_and_exclude`. Change a row's handling, Restricted and Exclude. The status chip and the Public portal column follow.
- [ ] *Automated:* `test_delete_a_document`, `test_a_document_that_needs_an_object_creator`. Delete one document with its trash can: the confirmation appears under the row; Cancel and Delete both work.
- [ ] *Automated:* `test_change_selected_documents`. Select rows, then in "Change selected documents": Apply to selected, Apply to all (with its confirmation), Exclude, Include and Delete selected. (Apply to all has no confirmation now: it applies at once. Delete selected asks first.)
- [ ] *Automated:* `test_sort_page_and_show_problems`. Sort by each column; change page and page size; "Show documents with problems".
- [ ] With 30 or more documents, click the header chevron to expand all, then scroll. Expect each document's fields to be there as it comes into view, with no visible jump or blank gap.
- [ ] *Automated:* `test_a_group`. Turn on "Create a group", give a title, submit; the group box and a row's Group checkbox behave as before.
- [ ] *Automated:* `test_a_failed_upload_and_retry`, `test_fix_and_reschedule_with_a_replacement_file`. A failed upload (Demo tools): Replace file and Retry work from the row. (Replace file follows a run whose upload Demo tools failed; for Retry the test stops the browser reaching S3, since Demo tools only slow browser uploads.)
- [ ] *Automated:* `test_locked_banner_and_take_over`, `test_take_over_a_draft`. Open a draft someone else is editing: the locked banner and "Take over" work.
- [ ] Save draft and Submit job; with a must-fix document, Submit is refused and says why.
- [ ] Dark mode: every part of the screen is readable, including expanded rows and the delete confirmation.
- [ ] If you have a large draft (several hundred documents), page through it at 100 per page. Changing page measured about 0.4 s, twice what it was; say if it feels slow.

## 2b. Reload and deleting (5 minutes)

On branch `fix/editor-reload-and-deleting` (or `main` once it is merged), in `./bmu up sim`. On October 3 Richard ran 21 checks of Create / edit job by hand; 20 passed, and these two changes followed.

- [ ] *Automated:* `test_edit_each_kind_of_field_and_reload`, `test_name_a_job_and_add_files`. Open a draft, edit a field, reload the browser. Expect the same draft open, with the edit, and the address ending in `/job/` and the job's id.
- [ ] *Automated:* `test_name_a_job_and_add_files`. Start a new job by typing a name. Expect the address to gain the job's id. Reload: the job is still open.
- [ ] *Automated:* `test_the_draft_in_drafts_and_back`. With a draft open, go to Drafts and back by the Create / edit job tab. Expect the draft still open.
- [ ] *Automated:* `test_new_job_releases_the_draft_and_back_reopens_it`. Click New job, then the browser's Back button. Expect the earlier draft to reopen.
- [ ] *Automated:* `test_a_deleted_drafts_old_address`. Delete a draft from Drafts, then paste its old address. Expect a message that the job isn't there, and a new, empty job.
- [ ] *Partly automated:* `test_delete_selected_while_it_works` (Chrome slows the requests down so the test sees them); how long it takes by hand. Select 3 documents and Delete selected. Expect the three rows to read "Deleting…" and dim, and the button to read "Deleting…", until they disappear. Note roughly how long it takes.

## 2c. Drafts and Job queue after part 4 (20 minutes)

On branch `feature/vuetify-lists` (or `main` once it is merged). Run `./bmu down sim` and `./bmu up sim` first: this part changed the backend, and the web image is only rebuilt on `up`. Claude saw these pages only in screenshots against a stand-in API.

**Drafts**

- [ ] *Partly automated:* `test_a_drafts_line_details_and_preview`; last saved, and the documents under an expanded draft by hand. The list shows each draft's checks, last saved, who is editing and expiry. Expand a draft: its facts and its documents appear; "Open full preview" opens the preview.
- [ ] *Partly automated:* `test_expand_all_collapse_all_and_sort`; sorting by the other columns (the test sorts by one) by hand. Sort by each column heading. Expand all and Collapse all.
- [ ] *Automated:* `test_delete_a_draft`. Delete a draft: the confirmation opens in a full-width row under the draft, the draft's buttons are off meanwhile, Cancel closes it, Delete draft removes the draft.
- [ ] *Automated:* `test_take_over_a_draft`. As a second user, a draft someone else is editing shows Take over…; the warning opens under the draft; Take over and edit opens it.
- [ ] *Partly automated:* `test_a_drafts_line_details_and_preview`; the Show filter, paging and sorting by hand. Open a draft's full preview (expand the draft, then "Open full preview"; the row's Preview button was removed on October 5, 2026, see 2n): Back to Drafts, Check again, the Show filter, paging and sorting work; Edit opens Create / edit job.

**Job queue**

- [ ] *Partly automated:* `test_submitted_jobs_wait_in_a_paused_queue`; the banner's schedule and next run time (the test's queue is paused) by hand. Submit two or three jobs. The banner shows the schedule and the next run time; each job shows Runs at.
- [ ] *Partly automated:* `test_submitted_jobs_wait_in_a_paused_queue`; Schedule settings, and Resume queue by hand. As staff (`admin`; this said "a scheduler" before roles part 1 replaced BMU\_Scheduler with BMU\_Staff): Schedule settings (change days and times, Save; try run days more than 3 days apart and expect the server's message in the panel), Pause queue with a reason, Resume queue.
- [ ] *Partly automated:* `test_run_now_hold_and_set_run_time`; Set run time's Save and Clear by hand. Run now and Undo Run now, Hold and Release, Set run time (Save, Clear, Cancel) on a queued job.
- [ ] *Partly automated:* `test_reorder_with_the_arrows`; dragging, and the sorted view by hand. Reorder with the arrows and by dragging. Sort by a column: the "Sorted view" note appears and moving is off until the sort is cleared.
- [ ] *Automated:* `test_edit_a_queued_job`. Edit on a queued job: the warning opens under the job; Edit anyway moves it to Drafts and opens it.
- [ ] While a job runs: the spinner, the done / failed / to go line, the bar and "Now: file, step" update; Cancel run asks first, then the job stops after the document in progress.
- [ ] Open a running job's full preview (expand it, then "Open full preview"): each document's run state updates.
- [ ] *Partly automated:* `test_an_intern_in_the_job_queue`, `test_staff_and_interns_in_the_header_and_the_job_queue`; that an intern can't cancel a run by hand. As `intern` (this said "a user without the scheduler role" before roles part 1): no schedule buttons and no arrows. Since roles part 1, any staff member can cancel any run; an intern can't cancel one (see 2i).

**Deleting many documents (the backend change)**

- [ ] In a draft with 20 or more uploaded documents, select them all and Delete selected. Note the time; before this change 3 documents took about 2 seconds.
- [ ] Afterwards the remaining documents, the count at the bottom and the thumbnails are right. (The "Row deleted" audit entries are covered by the backend tests; the prototype has no audit screen.)

**Dark mode**

- [ ] Both pages, an expanded job, an open confirmation, the schedule panel and a preview are readable.

## 2d. Finished jobs after part 5 (10 minutes)

On branch `feature/vuetify-finished` (or `main` once it is merged), in `./bmu up sim`. Claude saw this page only in screenshots against a stand-in API. Use Demo tools to make a job need attention and one fail.

- [ ] *Automated:* `test_the_list`. The list shows each job's outcome chip, documents by result, when it finished and who ran it. Sort by each column; Expand all and Collapse all.
- [ ] *Automated:* `test_a_jobs_details_and_results`. Expand a job: its run line and its most important documents appear, with what happened; "View all N documents' results" opens the results.
- [ ] *Partly automated:* `test_a_jobs_details_and_results`; paging (the test's job has two documents) and the run history's order (it has one run) by hand. View results: run history newest first, each document's steps with CSIDs, failures with "Show technical details"; the Show filter, sorting and paging work; "Back to finished jobs" returns to the list.
- [ ] *Partly automated:* `test_fix_labels_and_a_completed_job`, `test_fix_and_reschedule_with_a_replacement_file`; Reschedule opening the job by hand (the test opens Fix and reschedule). A job whose failures only need another run reads Reschedule; one that needs a change reads Fix and reschedule. Either opens the job in Create / edit job.
- [ ] *Automated:* `test_delete_from_the_list`. Delete a job from the list: the confirmation opens in a row under the job and says what stays in CollectionSpace; Cancel closes it; Delete job removes the job and shows the blue message.
- [ ] *Automated:* `test_delete_from_the_results`. Delete from inside a job's results: the confirmation takes the place of the buttons; after deleting you are back at the list.
- [ ] *Automated:* `test_fix_labels_and_a_completed_job`. A completed job shows "Removed" and a date, and no Fix or Delete.
- [ ] *Automated:* `test_an_intern_cant_fix_or_delete`. As `intern` (this said "a view-only user" before roles part 1): Fix and Delete are off, with the reason on hover.
- [ ] Dark mode: the list, an expanded job, the results and an open confirmation are readable.

## 2e. Demo tools after part 6 (10 minutes)

On branch `feature/vuetify-demo-tools` (or `main` once it is merged), in `./bmu up sim`. The pane was rebuilt; Claude saw it only in screenshots against a stand-in API, and never used its controls against the real demo endpoints.

- [ ] *Automated:* `test_the_pane_opens_collapses_and_remembers`. The pane opens and collapses with its triangle; collapsed, it shows the one-line summary; the state survives a reload.
- [ ] Slow down file transfers: set Browser uploads to 1 MB/s and add a large file; the upload is visibly slow. Set it back to Full speed.
- [ ] *Automated:* `test_a_failure_is_counted_down_and_cleared`. Make CollectionSpace fail: add a failure for the upload step, run a job, and see the document fail; the failure's "left" count goes down; Clear failures removes it.
- [ ] *Partly automated:* `test_changed_terms_are_listed_and_checked`, which sees the deleted person at Submit (the editor and Drafts reuse a term's lookup for 10 minutes); how a draft shows the renamed language by hand. Change terms: delete a person, rename a language; the change is listed in the pane and shows in a draft's checks.
- [ ] *Automated:* `test_reset_the_simulated_collectionspace`, `test_delete_all_jobs_asks_first`. Reset: Reset simulated CollectionSpace; Delete all jobs… asks first, Cancel closes it, Delete all jobs empties the lists and the message appears.
- [ ] "Sample objects" and "Check scripts and other commands" open; Copy puts a command on the clipboard.
- [ ] Dark mode: the pane is readable, and native lists and checkboxes across the app (the editor's rows, Show filters, page size) are dark, not white.
- [ ] `./bmu up qa` (Demo off): the pane says demo tools are off and still lists the commands.

## 2f. After the Vuetify review (10 minutes)

On branch `fix/vuetify-leftovers` (or `main` once it is merged), in `./bmu up sim`. Vuetify was upgraded (3.11.7 to 3.13.2), so the first item is a general look.

- [ ] Click through sign-in, the editor (with an expanded row), Drafts, Job queue, Finished jobs and a job's results, in light and dark mode. Nothing should look different from before except the items below.
- [ ] Keyboard: press Tab through a page. Each button, tab and link shows a solid outline when it has the focus; a mouse click doesn't show one. Open the user menu and an expansion panel ("Sensitivity and publishing") with the keyboard: their focus outline is visible too (Claude did not look at these two).
- [ ] Job queue as staff (`admin`): the move arrows are easy to click (28 pixels); Set run time's Save, Clear and Cancel are the same size as other buttons.
- [ ] A failed upload in the editor (Demo tools): Retry and Remove are normal-sized buttons and the row isn't noticeably taller.
- [ ] Loading: in the browser's developer tools set the network to "Slow 4G", then open Drafts, Job queue and Finished jobs. Each says "Loading…" first, never "No drafts" or "No jobs".
- [ ] Stop the web container (`docker compose -p bmu-sim stop web`), reload Drafts: an error shows, with no "No drafts" under it. Start it again.

## 2g. Jobs that collide in the queue (15 minutes)

On branch `feature/demo-reset` (it contains `feature/queue-collisions`), or `main` once both are merged. Run `./bmu down sim` and `./bmu up sim` first: this is a backend change. Claude ran it only in the tests and one screenshot. Use an object number that doesn't exist, such as 11-2345.

**At Submit**

- [ ] *Automated:* `test_a_second_create_is_refused_at_submit`. Job A: one file, "Create new object + link", object 11-2345; submit. Job B the same: expect "Must fix" naming Job A and offering "Link to object (create if missing)", and Submit refused.
- [ ] *Automated:* `test_a_second_create_is_refused_at_submit`. Change Job B's document to "Link to object (create if missing)": the Must fix goes, a warning about the same identification number stays, Submit works.
- [ ] *Automated:* `test_create_after_create_if_missing_and_two_create_if_missing`. Job A "Link to object (create if missing)" queued first, then Job B "Create new object + link": B is refused at Submit.
- [ ] *Automated:* `test_create_after_create_if_missing_and_two_create_if_missing`. Two jobs that both use "Link to object (create if missing)": both submit.

**Changing the order** (A "Create new object" first, B "create if missing" second, both queued)

- [ ] *Automated:* `test_a_move_that_would_fail_asks_first`. Move B above A with the arrow. Expect a question under B naming A's document, with "Move anyway" and Cancel; Cancel leaves the order alone.
- [ ] *Automated:* `test_a_move_that_would_fail_asks_first`. Move again and choose "Move anyway". Expect A's "Checks now" to read "1 needs fixing" at once, and a box above the list naming the document.
- [ ] *Partly automated:* `test_a_move_that_would_fail_asks_first`; drag and drop by hand. Same question for Run now on B, and for Hold on A; drag and drop asks too.
- [ ] *Automated, as it is now:* `test_a_move_that_would_fail_asks_first`, with `intern` (roles part 1 made `limited` staff, who have the Reorder button). In a second browser signed in as `limited`, with the Job queue open: after the move it shows the box and the flag within a few seconds, without a reload, and no Reorder button.

**Reorder to avoid failures**

- [ ] *Partly automated:* `test_reorder_to_avoid_failures`; other jobs keeping their places by hand. Click "Reorder to avoid failures…": it says what it will move; Cancel does nothing; Reorder puts A first, the box and the flag go, and other jobs keep their places.
- [ ] *Automated:* `test_run_now_anyway_and_the_run`. Give B Run now ("Run now anyway"). Expect the box to say a reorder can't fix it and to name the Run now; B's Run now is not undone.
- [ ] *Partly automated:* `test_run_now_anyway_and_the_run`; that nothing was created for A's document by hand. Leave the order broken and let both run. Expect B Completed, and A Needs attention with that document Failed ("Object already exists") and nothing created for it.

## 2h. Demo tools: Reset everything (5 minutes)

On branch `feature/demo-reset` (or `main` once it is merged), after `./bmu down sim` and `./bmu up sim`. Claude ran it only in the tests.

- [ ] *Automated:* `test_reset_everything_asks_first`, `test_reset_everything`. With a draft, a queued job and a finished job, change the schedule, then Demo tools, Reset everything…, confirm. Expect empty Drafts, Job queue and Finished jobs, the schedule back to every day at 7:00 PM, and to be still signed in.
- [ ] *Automated:* `test_reset_everything_asks_first`. Cancel in the confirmation changes nothing.
- [ ] *Automated:* `test_reset_everything_is_refused_while_a_job_runs`. While a job is running (slow the run down first), Reset everything is refused with a message naming the job.
- [ ] *Automated:* `test_a_new_job_after_a_reset`. After a reset, make and run a new job: it works as on a fresh start.
- [ ] `./bmu up qa`: the pane has no Reset everything button (Demo tools are off there).

## 2i. Roles, part 1: staff and interns (15 minutes)

Branch `feature/roles-and-sign-in`. The backend changed, so restart first: `./bmu down sim`, then `./bmu up sim`. The simulator's users are listed in the README (Running it locally); each one's password is `<simulator-password>` (see the README).

- [ ] *Automated:* `test_sign_in_as_lists_the_users_and_keeps_you_on_a_refusal`. Demo tools has a "Sign in as" box. It says who you are and your role, and has one button for each simulator user. Use it for the switches below instead of signing out and in. Its buttons for `reader` and `newstaff` show the refusal message and leave you signed in as you were.
- [ ] *Automated:* `test_sign_in_as_a_user_who_is_let_in`. Clicking a "Sign in as" button for a user who is let in reloads the app as that user, on Create / edit job.
- [ ] *Automated:* `test_accounts_without_the_role_or_the_permissions_are_refused`. Sign in as `reader`: refused, with a message that the account has neither BMU role and to contact the CollectionSpace administrator.
- [ ] *Automated:* `test_accounts_without_the_role_or_the_permissions_are_refused`. Sign in as `newstaff`: refused, with a message naming what the account can't do (create and update Media records, create relations).
- [ ] *Automated:* `test_staff_and_interns_in_the_header_and_the_job_queue`. Sign in as `admin`: works as before. No "Intern" chip in the header. The Job queue has every control (reorder, Run now, Set run time, Hold, Schedule settings, Pause queue).
- [ ] *Automated:* `test_a_staff_draft_is_staff_only`. As `admin`, create a draft, add a file and close it (New job). In Drafts it reads "Staff only" under its name.
- [ ] *Automated:* `test_an_interns_draft`, `test_staff_and_interns_in_the_header_and_the_job_queue`. Sign in as `intern` (a private window keeps `admin` signed in): the header shows "Intern". New job works; add a file. In Drafts the intern's draft reads "Open to interns", and its Edit and Delete work.
- [ ] *Automated:* `test_a_staff_draft_is_off_for_an_intern`. As `intern`, in Drafts: Edit and Delete on `admin`'s draft are off, and the tooltip says "This draft is for staff only."
- [ ] *Automated, as it is now:* `test_an_interns_draft` (an intern has Submit for review in place of Submit job, 2m; the documents are found, 2k). As `intern`, in the editor: Submit job is off, and its tooltip says only staff can submit. Expected for now: the documents show "needs fixing" because the intern's account can read nothing (the service account comes in part 3).
- [ ] *Automated:* `test_an_intern_in_the_job_queue`. As `intern`, in the Job queue (submit a job as `admin` first): no reorder arrows or run controls, the line "Only staff can change the schedule or the order of the queue", and Edit and Delete off with "Only staff can do this."
- [ ] *Automated:* `test_an_intern_cant_fix_or_delete`. As `intern`, in Finished jobs: Fix and reschedule and Delete are off.
- [ ] *Automated:* `test_staff_submit_an_interns_draft`. As `admin`, open the intern's draft and submit it: it runs under `admin`.
- [ ] *Automated:* the tests that sign in as `limited` (`test_three_kinds_of_result.py`, `test_drafts_and_addresses.py`, `test_roles_more.py`). As `limited` (staff who can't create Objects): signs in; behaves as before.

## 2j. Roles, part 2: intern access, Submit from Drafts, Move to Drafts (15 minutes)

Branch `feature/intern-access`. Restart first: `./bmu down sim`, then `./bmu up sim`. Use the Demo tools "Sign in as" box to switch users.

- [ ] *Automated:* `test_submit_from_drafts`. As `admin`, in Drafts: a draft with nothing to fix has Submit… on. Click it: the confirmation names the document count, who created and last saved the draft, and says it runs with your sign-in. Cancel changes nothing.
- [ ] *Automated:* `test_submit_from_drafts`, `test_staff_who_can_create_objects_submit_it`. Confirm the submit: you land in the Job queue with the usual "was submitted" message, and the job runs as `admin`.
- [ ] *Automated:* `test_submit_from_drafts_is_off_when_a_document_needs_fixing`. A draft with a document that needs fixing has Submit… off, and the tooltip says to open the draft with Edit.
- [ ] *Automated:* `test_open_to_interns_from_drafts`. As `admin`, "Open to interns" on a draft's row: the line under its name changes, and a message says so. "Make staff only" changes it back.
- [ ] *Automated:* `test_open_to_interns_in_the_editor`. As `admin`, open a draft: the "Open to interns" checkbox under the job name does the same.
- [ ] *Automated:* `test_an_interns_change_after_the_draft_is_made_staff_only`. As `intern`, open a draft that is open to interns. In a private window as `admin`, make it staff only. Back as the intern, the next change is refused, the page becomes read-only, and the message says the draft is for staff only now.
- "Hand over to staff…" is gone: Submit for review replaced it on October 5, 2026. Test that in 2m instead. The two steps that were here no longer apply.
- [ ] *Automated:* `test_move_to_drafts`. As `admin`, in the Job queue: "Move to Drafts…" on a queued job asks first, then the job is in Drafts with nobody editing it.
- [ ] *Automated:* `test_an_intern_in_the_job_queue`. As `intern`, in the Job queue: "Move to Drafts…" is off, with "Only staff can do this."
- [ ] Still expected: an intern's documents show "needs fixing" (part 3).

## 2k. Roles, part 3: the read-only account for interns' checks (15 minutes)

Branch `feature/reader-account`. Restart first: `./bmu down sim`, then `./bmu up sim`. Use the Demo tools "Sign in as" box to switch users.

- [ ] *Automated:* `test_an_interns_draft`. As `intern`, create a job and add a file named `15-1234_1.jpg`. Expect no "can't read Object records" or "can't read Media records" message. Still expected until part 4: "can't update Media" or "can't create relations".
- [ ] *Automated:* `test_an_interns_checks_use_the_read_only_account`. As `intern`, add `20-0777_1.jpg`. Expect "No object 20-0777 in CollectionSpace": a real finding, made for the intern.
- [ ] *Automated:* `test_an_interns_checks_use_the_read_only_account`. As `intern`, add `12-2001_1.jpg`. Expect a protected file whose reason reads "marked sensitive in CollectionSpace", with no mention of "culturally", and no thumbnail.
- [ ] *Automated:* `test_an_interns_checks_use_the_read_only_account`. As `intern`, add `12-2004_1.jpg` (an object from a US site whose usage is burial). Expect the same reason, with no mention of the site or burial: the read-only account reads the place hierarchy too.
- [ ] *Automated:* `test_staff_see_the_full_reasons`. Sign in as `admin` and preview the same draft: the full reasons are there.
- [ ] *Automated:* `test_an_interns_lookups`. As `intern`: the Creator field's search finds terms, the Language list fills, and a date such as `1920s` gets its preview.
- [ ] `./bmu logs sim web` shows lines like "reader: intern made 3 lookups (checking job …)".
- [ ] *Automated:* `test_accounts_without_the_role_or_the_permissions_are_refused`, `test_sign_in_as_lists_the_users_and_keeps_you_on_a_refusal`. The sign-in page refuses `bmureader` / `<simulator-password>`, and "Sign in as" doesn't list it.

## 2l. Roles, part 4: three kinds of result (20 minutes)

Branch `feature/three-kinds-of-result`. Restart first: `./bmu down sim`, then `./bmu up sim`. Use the Demo tools "Sign in as" box to switch users. `limited` is staff who can't create objects or groups.

- [ ] *Automated:* `test_a_document_that_needs_an_object_creator`. As `limited`, create a job with `20-0990_1.jpg` and `15-1234_1.jpg`. Set the first to "Link to object (create if missing)". Expect its Status to read "Needs an Object creator" in purple, not "Needs fixing", and one purple line at the top of the job.
- [ ] *Automated:* `test_a_document_that_needs_an_object_creator`. The bar under the table reads "nothing to fix · 1 needs an Object creator". Submit job is off, and its tooltip says why.
- [ ] *Automated:* `test_a_document_that_needs_an_object_creator`. The handling list offers "Create new object + link (needs an Object creator)", and it can be chosen.
- [ ] *Automated:* `test_a_document_that_needs_an_object_creator`. There is no "Submit without…" button: a job is submitted whole. The purple line says to leave the draft for a colleague, change the handling, or delete the document from this job.
- [ ] *Automated:* `test_a_document_that_needs_an_object_creator`. Delete that document from the job: Submit job comes on.
- [ ] *Automated:* `test_staff_who_can_create_objects_submit_it`. Make such a draft again, save it and sign in as `admin`: Submit… from the Drafts list works, the job runs and is Completed, and object 20-0990 exists in the simulator.
- [ ] In the Show list, "With problems" does not count the document; "Need an Object creator" does.
- [ ] *Automated:* `test_in_drafts_it_waits_for_someone_who_can_create_objects`. As `limited`, save such a draft. In Drafts its checks chip is purple: "nothing to fix · 1 needs an Object creator", and Submit… is off with the reason. As `admin` the same chip reads "nothing to fix · 1 new Object", and Submit… is on.
- [ ] *Automated:* `test_a_group_the_account_cant_create`. As `limited`, a job with `15-1234_1.jpg` and "Create a group" ticked with a title: one orange message beside the group says to contact the CollectionSpace administrator. The document does not read "Needs fixing". Submit job is off.
- [ ] *Automated:* `test_a_group_the_account_cant_create`. Untick Group on the document: the message goes and Submit job is on.
- [ ] *Automated:* `test_an_interns_draft`, `test_an_interns_document_that_needs_an_object_creator`. As `intern`, add `15-1234_1.jpg`: no "Must fix" about Media or relations. Add `20-0991_1.jpg` set to "Link to object (create if missing)": "Needs an Object creator", with "The staff member who submits the job must be able to create Objects."
- [ ] *Automated:* `test_an_interns_checks_use_the_read_only_account`. As `intern`, add `20-0777_1.jpg` left on "Link to existing object": "Needs fixing" with "No object 20-0777", a real problem.
- [ ] Check the purple in dark mode too, if you use it: say if it is hard to read.

## 2m. Submit for review (10 minutes)

Branch `feature/submit-for-review`, built on part 4. Restart first: `./bmu down sim`, then `./bmu up sim`. Use the Demo tools "Sign in as" box to switch users.

- [ ] *Automated:* `test_submit_for_review_waits_for_what_needs_fixing`. As `intern`, create a job with `15-1234_1.jpg` and `20-0777_1.jpg`. At the bottom of the job, where staff have Submit job, the button reads "Submit for review…". It is off, and its tooltip says to fix or exclude the documents that need fixing. There is no Submit job button, and nothing under the job name.
- [ ] *Automated:* `test_exclude_then_submit_for_review`. Tick Exclude on `20-0777_1.jpg`: "Submit for review…" comes on. Click it: it asks first, in the same bar. Confirm.
- [ ] *Automated:* `test_exclude_then_submit_for_review`. The editor starts a new job, with a message that the draft was sent for review. In Drafts the job is first in the list, with a blue "Needs review · sent by intern, <time>" mark, and reads "Staff only". Its Edit and Delete are off for the intern.
- [ ] *Automated:* `test_submit_for_review_from_drafts`. As `intern`, a second job with `20-0993_1.jpg` set to "Link to object (create if missing)" (purple, needs an Object creator): "Submit for review…" is on.
- [ ] *Automated:* `test_submit_for_review_from_drafts`. As `intern`, in Drafts: "Submit for review…" on a draft's row does the same, and is off with the reason when a document needs fixing.
- [ ] *Automated:* `test_staff_review_the_draft`. As `admin`, the bottom button still reads Submit job.
- [ ] *Automated:* `test_staff_review_the_draft`. As `admin`, open the first job with Edit: a blue line says who sent it and when. Change something and close it: the mark is still there.
- [ ] *Automated:* `test_open_to_interns_sends_it_back`. As `admin`, "Open to interns" on that row: the mark goes, and the intern can edit it again.
- [ ] *Automated:* `test_submit_a_reviewed_draft_and_move_it_back`. Send it for review again as `intern`, then as `admin` use "Submit…" on its row. It goes to the Job queue. Move it back to Drafts: no "Needs review" mark.
- [ ] The audit log has "Sent for review" entries.

## 2n. No Preview button on the rows (5 minutes)

Branch `feature/no-preview-button`, built on Submit for review. Frontend only: reload the page.

- [ ] *Automated:* `test_no_preview_button_on_the_rows`. Drafts and the Job queue: no Preview button on any row.
- [ ] *Automated:* `test_no_preview_button_on_the_rows`. Expand a job: "Open full preview" is the first line, above the job's facts. It opens the full preview; "Back to Drafts" (or "Back to the job queue") returns.
- [ ] *Partly automated:* `test_no_preview_button_on_the_rows`; the buttons other than Edit by hand. In the full preview, the job's buttons are as before (Edit, Submit…, and so on).
- [ ] *Automated:* `test_delete_from_the_results`, `test_a_group`. Finished jobs still has "View results".

## 3. The same, against PAHMA QA (10 minutes)

`./bmu up qa`, http://localhost:5273, with your own QA account. Real records are created.
- [ ] New with the roles work: your QA account needs the BMU_Staff role, or the BMU refuses the sign-in. First run `python scripts/check_cspace.py --roles` with that account: it shows the BMU role and, for each resource in the tenant's `staff_permissions`, what the account has. If `vocabularies` or `structureddates` reads "not listed", tell Claude before going further, because staff could not sign in.

- [ ] The environment label is the warning colour (orange) on the sign-in page and in the app bar.
- [ ] Sign in, add one small file linked to an existing object, submit, let it run. Expect the same results as before the conversion.

## 4. AWS (after the next `./bmu aws deploy`)

Carried over from before the Vuetify conversion. The separate web and worker role policies and two new S3 permissions have never run in AWS. Watch `./bmu aws logs web` and `./bmu aws logs worker` for `AccessDenied` throughout.

The ticks below were made on October 5, 2026, from the record of the October 4 to 5 deploy to the personal-dev environment. That deploy covered sign-in, an intern's upload and a thumbnail. It also found that the web app's own S3 writes were refused, and those were fixed (see `docs/design.md`, roles part 3). Every step left unticked hasn't been run yet.

- [x] Sign in.
- [ ] Upload files, including a TIFF (the web app makes its thumbnail, so its role reads the staged file).
- [ ] Submit a job and let it run to the end.
- [ ] Edit a queued job (it moves back to Drafts).
- [ ] Delete a document from a draft, and delete a job.
- [ ] Cancel a running job.
- [ ] New with part 2: reload the browser on `/queue` and on `/drafts`. Expect the page, not an error: the web app serves the app for those addresses, and this is the first time CloudFront and the load balancer are asked for them.
- [ ] `./bmu aws destroy` when finished, if you don't want it left running.
- [ ] Before deploying the roles work: on PAHMA QA, run `python scripts/check_cspace.py --roles` as a staff account. It lists each resource the tenant's `staff_permissions` names, with what the account has. Confirm `vocabularies` and `structureddates` are not shown as "not listed"; if either is, tell Claude, because staff could not sign in.
- [ ] Before deploying: the BMU_Staff and BMU_Intern roles exist in each CollectionSpace and every BMU user has one.

- [x] New with roles part 3 (67 resources on a first deploy; one new secret and one policy change on a later one). Before deploying, in `deploy/terraform/app`: `terraform init -backend=false && terraform validate`, then `terraform test`. Claude could not run either. (Both passed, 9 tests, and a fresh deploy created 67 resources.)
- [ ] `./bmu aws plan` shows the new secret `bmu-dev/cspace-reader`, the `ReaderSecret` statement in the web role's policy and `BMU_READER_SECRET_ID` in both task definitions, and nothing unexpected.
- [ ] After the deploy: `./bmu aws status` reads "Read-only account for interns' checks: NOT SET".
- [x] `./bmu aws reader-secret`: enter the QA reader account's user name and password. Expect "Saved." Then `./bmu aws status` reads "set, last changed <today>". This command has never run against real AWS; if `put-secret-value` complains about `file:///dev/stdin`, tell Claude.
- [ ] Sign in as an intern account and add a file: its object is looked up. `./bmu aws logs web` shows "reader: <user> made N lookups" and no `AccessDenied`.

## 5. Pinned backend dependencies (15 minutes, plus the next deploy)

Branch `feature/pin-backend-deps`. The backend now installs exact versions with hashes from `backend/requirements*.txt`. Claude ran the backend suite on Python 3.11 installed only from the pins (395 passed), checked that every pinned package has hashed wheels for Linux ARM64 (the Fargate image) and macOS, and checked that `pin-requirements.sh` reproduces the files exactly. Claude could not build either Docker image: its workspace can't reach Docker Hub or Amazon ECR Public.

- [ ] CI on the pull request: `backend`, `frontend` and the new `dependencies` job pass. Then add `dependencies` to the required checks in the `main` ruleset.
- [ ] `./bmu down all`, then `./bmu up sim`: the images build (watch for "Hashes are required" or "THESE PACKAGES DO NOT MATCH THE HASHES"), sign in, add a file and run a small job.
- [ ] Build a second time after changing only a file in `backend/bmu/`: the `pip install --require-hashes -r requirements.txt` step says CACHED.
- [ ] Next `./bmu aws deploy`: the ARM64 image builds, and the web and worker tasks start (`./bmu aws status`, `./bmu aws logs web`).
- [ ] After merging: run "Dependency audit" once by hand (Actions, Dependency audit, Run workflow). Expect both jobs to pass.
- [ ] The first Dependabot pip PR (a Monday after merging): it should change only `backend/requirements*.txt`, keeping the hashes and the header's options, and not `pyproject.toml`. If it changes `pyproject.toml`, drops hashes or fails to update the files, tell Claude: the fallback is to switch Dependabot off for pip and run `backend/pin-requirements.sh --upgrade` monthly.
- [ ] Dependabot's first Docker PRs offer only patch updates (no Python 3.12+ or Node 24).

## 6. Deploy guards (10 minutes, with the next deploy)

Branch `feature/deploy-guards`. `./bmu aws` now refuses to change a deployed environment's CollectionSpace server or tenant, and the first use of an environment on a computer asks first when the account already holds Terraform state for that name. Claude tested both against stand-ins for `aws` and `terraform` (`backend/tests/test_aws_script.py`), not against AWS, and could not run `terraform test` (2 new runs). CI runs it.

- [x] CI on the pull request: `backend` (the new script tests) and `terraform` (11 runs) pass.
- [x] `./bmu aws plan`: the only changes are the two new outputs, `cspace_url` and `tenant`. Then `./bmu aws deploy` records them.
- [x] In `deploy/environments/personal-dev.local.conf`, add a line `CSPACE_URL=https://example.org` and run `./bmu aws plan`. Expect "'personal-dev' was deployed for https://pahma.qa.collectionspace.org (tenant pahma), but its settings now say https://example.org …" and no plan. Remove the line; `./bmu aws plan` works again.
- [x] The takeover question: copy the `ACCOUNT_ID=` line of `personal-dev.local.conf` somewhere, delete it from the file, and run `./bmu aws status`. Expect the account question, then "This account already has a BMU environment named 'dev' …". Answer `n`: expect "Stopped; nothing was changed." and no `ACCOUNT_ID` line in the file. Run it again and answer `y` twice: the status shows, and the `ACCOUNT_ID` line is back with the same number.

All four done by Richard on October 7, 2026, with the personal-dev environment (PAHMA QA is its recorded server).

## 7. The simulated CollectionSpace in AWS (45 minutes, mostly waiting)

Run this after section 10 (moved there on October 7: the deployment now lists museums). Since PR D, `sim.conf` copied from `personal-dev.conf` has a `CSPACE_TENANTS` line, which the simulator ignores (its museums are PAHMA alone), and `./bmu aws status --env sim` lists "pahma: the simulated CollectionSpace, in the environment" with its read-only account under it. Skip "Before deploying": personal-dev is deployed fresh in section 10.

Branch `feature/simulated-cspace`. Claude ran the backend suite and `deploy/aws.sh` against stand-ins for `aws`, `terraform`, `docker` and `curl` (`backend/tests/test_aws_script.py`). Claude could not run Terraform, build either image or reach AWS. The simulator needs its own environment, because personal-dev's server is PAHMA QA and can't change: these steps use a second environment in the same account, `sim`, and destroy it at the end.

**Before deploying**

- [ ] CI on the pull request: `backend`, `frontend`, `dependencies` and `terraform` (17 runs) pass. Locally, the `TF_DATA_DIR` checks in `deploy/README.md` ("Checking the Terraform code") pass too.
- [ ] personal-dev is unchanged: `./bmu aws plan` shows only `BMU_CSPACE_SIMULATED = "false"` added to both task definitions and the two new outputs (`simulated_cspace`, `fakecspace_image_uri`). Then `./bmu aws deploy`: its production image builds without `backend/fakecspace` and the services start.

**A simulator environment**

- [ ] Create `deploy/environments/sim.conf` by copying `personal-dev.conf` (don't commit it), and `deploy/environments/sim.local.conf` with `BMU_ENV_NAME=sim`, `SIMULATED_CSPACE=true` and `ALWAYS_RUN_TIME=true`.
- [ ] `./bmu aws deploy --env sim`: answer the account question; there's no "is it yours?" question (no `sim` state yet). Two images build (`deploy/Dockerfile`, then `deploy/fakecspace.Dockerfile`), tagged `-dirty` because `sim.conf` isn't committed; the plan creates the `fakecspace` service, the namespace `bmu-sim.internal`, its security group and log group; after the apply, "The read-only account for interns' checks is the simulator's bmureader." and "It uses the simulated CollectionSpace".
- [ ] `./bmu aws status --env sim`: `web`, `worker` and `fakecspace` each "running 1 of 1"; "pahma: the simulated CollectionSpace"; its read-only account "set".
- [ ] Open the address. The label reads "AWS · sim · simulated CollectionSpace", followed by the image's tag, without the warning colour of a real CollectionSpace. Sign in as `admin` / `admin`.
- [ ] Add two files, submit, and let the job run (it starts at once with `ALWAYS_RUN_TIME`). Finished jobs shows it completed, with CSIDs. Watch `./bmu aws logs web --env sim`, `logs worker` and `logs fakecspace` for errors and `AccessDenied`.
- [ ] Sign in as `intern` / `intern` and open a draft: the languages list loads (the reader account works).
- [ ] `./bmu aws reader-secret --env sim` is refused ("uses the simulated CollectionSpace").
- [ ] `./bmu aws pause --env sim`, then `resume --env sim`: all three services stop and start. The finished job's records are gone from the simulator (expected); the job is still listed.
- [ ] `./bmu aws destroy --env sim`: everything goes, including the `bmu-sim-fakecspace` repository and the namespace. If it stops at the VPC or the namespace, run it again a few minutes later. Then delete `sim.conf` and `sim.local.conf`.

## 8. One deployment for several museums: the backend (15 minutes)

Branch `feature/multi-museum-backend` (PR B of the multi-museum work; design: One deployment for several museums). The backend now takes the museum from the session or the job everywhere, keeps a configuration, a CollectionSpace connection and a read-only account per museum, and runs one worker thread per museum. Claude ran the full backend suite on Python 3.11, with new cross-museum tests (`backend/tests/test_museums.py`) that use a second, test-only museum. Only PAHMA has a configuration, so two museums can't be tried by hand yet: the sign-in page's museum list comes with PR C. Here, check that one museum works exactly as before.

- [ ] CI on the pull request: all four jobs pass.
- [ ] `./bmu down all`, then `./bmu up sim` (the images are rebuilt). Sign in as `admin` / `admin`: there's no museum to choose, and the header shows PAHMA.
- [ ] Add two files, check the thumbnails appear, submit, and let the job run. Finished jobs shows it completed.
- [ ] Sign in as `intern` / `intern` and open a draft open to interns: the languages list loads (the read-only account works).
- [ ] `./bmu logs sim worker`: it says "worker … started for tenant pahma", from the thread `worker-pahma`.
- [ ] `./bmu up qa` (optional): sign in with your PAHMA QA account as before.

## 9. One deployment for several museums: the sign-in page (10 minutes)

Branch `feature/museum-sign-in` (PR C of the multi-museum work). The sign-in page lists the museums when the BMU serves more than one, asks for one before anything is sent, signs in there, and remembers the choice in the browser; with one museum nothing changes on the page. The UI mockup's sign-in has the same Museum list. Claude ran the frontend lint, type check, all Vitest tests (three new ones for the museum list) and the production build. Only PAHMA has a configuration, so the list can't appear in `./bmu up sim` yet: the tests cover it with two museums.

- [ ] CI on the pull request passes.
- [ ] `./bmu down all`, then `./bmu up sim`. The sign-in page looks as before (no Museum list); sign in as `admin` / `admin`; the app bar shows PAHMA.
- [ ] Open the UI mockup (`./bmu open mockup`): the sign-in card starts with a Museum list of the mockup's museums, above the username. Choose one and sign in: the mockup shows that museum. The dashed "Mockup only" box no longer has a Tenant list.

## 10. One deployment for several museums: the deployment (90 minutes, mostly waiting)

Branch `feature/museum-deploy` (PR D of the multi-museum work; design: One deployment for several museums). The settings list the museums (`CSPACE_TENANTS`); Terraform gives each museum its own staging key and read-only account's secret, with S3 Bucket Keys off; `./bmu aws` checks the museums against the deployed ones, sets a museum's read-only account (`reader-secret <museum>`) and shows each museum in `status`; the worker has 1 vCPU. Claude ran the backend suite (with `deploy/aws.sh` against stand-ins for `aws`, `terraform`, `docker` and `curl`) and `fmt` on the Terraform code (with OpenTofu, since Terraform couldn't be downloaded). Claude could not run `terraform validate` or `terraform test`, build an image or reach AWS. personal-dev was destroyed after PR B, so this is a first deploy. Only PAHMA has a configuration: a second museum is tried with a temporary copy of it, `pahma2`, on the same PAHMA QA server.

**Before deploying**

- [ ] Locally, the `TF_DATA_DIR` checks in `deploy/README.md` ("Checking the Terraform code") pass, `terraform test` with 21 runs. Then CI on the pull request: `backend`, `frontend`, `dependencies` and `terraform` pass.
- [ ] If `deploy/environments/personal-dev.local.conf` sets `TENANT` or `CSPACE_URL`, replace them with one `CSPACE_TENANTS` line; otherwise `./bmu aws` stops with "not both".
- [ ] `aws sso login --profile bmu-personal`.

**personal-dev, one museum**

- [ ] `./bmu aws deploy`. The plan creates `aws_kms_key.staging["pahma"]` with the alias `alias/bmu-dev-staging-pahma`, the secret `bmu-dev/cspace-reader/pahma`, the worker's task definition with `cpu = 1024`, and `BMU_TENANTS`, `BMU_S3_KMS_KEY_IDS` and `BMU_READER_SECRET_IDS` in both task definitions. After the apply: "Careful: jobs run here create real records in each museum's CollectionSpace", then "pahma: https://pahma.qa.collectionspace.org".
- [ ] `./bmu aws status`: under "Museums", "pahma: https://pahma.qa.collectionspace.org" and "read-only account: NOT SET (./bmu aws reader-secret pahma)".
- [ ] `./bmu aws reader-secret` (no museum needed with one): it names pahma and its server; enter the QA reader account. `status` then reads "set, last changed <today>".
- [ ] Open the address and sign in with your PAHMA QA account: no Museum list; the header shows PAHMA.
- [ ] Add two files (thumbnails appear), submit, and let the job run at PAHMA's run time, or set `ALWAYS_RUN_TIME=true` in the `.local.conf` and deploy first. Finished jobs shows it completed. Watch `./bmu aws logs web` and `logs worker` for `AccessDenied` or `KMS` errors: those would mean a key or bucket policy refuses what the app does.
- [ ] Each file uses its museum's key, without a Bucket Key. While a draft has files: `aws s3api list-objects-v2 --profile bmu-personal --bucket <the staging bucket> --prefix staging/pahma/ --query 'Contents[].Key'` (`terraform output staging_bucket` after `./bmu aws init`, or the S3 console), then `aws s3api head-object --profile bmu-personal --bucket <bucket> --key <one key>`: `SSEKMSKeyId` is the key behind `alias/bmu-dev-staging-pahma` (`aws kms describe-key --profile bmu-personal --key-id alias/bmu-dev-staging-pahma --query KeyMetadata.Arn`) and there is no `"BucketKeyEnabled": true`.
- [ ] Optional: CloudTrail, Event history, Event source `kms.amazonaws.com`: each upload has a `GenerateDataKey` whose encryption context `aws:s3:arn` names the file.
- [ ] Sign in as an intern and open a draft open to interns: the languages list loads.

**A second museum (temporary)**

Since October 8 (Richard's decision): the second museum is UCJEPS, once section 11's local checks pass, and it stays in personal-dev; the removal test uses a throwaway `pahma2` instead.
- Adding, the reader secret, signing in and the key check: skip the `sed` step, list `ucjeps=https://ucjeps.qa.collectionspace.org` in `CSPACE_TENANTS`, read `ucjeps` wherever these steps say `pahma2`, and sign in to UCJEPS with your UCJEPS QA account. The image is clean, not `-dirty`.
- The server-change step: change UCJEPS's address, as written for `pahma2`, then put it back.
- The removal steps: run the `sed` step to make `pahma2`, add `pahma2=https://pahma.qa.collectionspace.org` to `CSPACE_TENANTS` (three museums), deploy, give it a draft, then follow the removal steps for `pahma2`. UCJEPS and PAHMA stay.

- [ ] Make the temporary museum (don't commit it): `sed -e 's/^key: pahma$/key: pahma2/' -e 's/^name: PAHMA$/name: PAHMA copy/' backend/bmu/tenants/pahma.yaml > backend/bmu/tenants/pahma2.yaml`. In `personal-dev.local.conf`: `CSPACE_TENANTS="pahma=https://pahma.qa.collectionspace.org pahma2=https://pahma.qa.collectionspace.org"`.
- [ ] `./bmu aws plan`: "Adding the museum pahma2 (https://pahma.qa.collectionspace.org)". The plan adds pahma2's key, alias and secret, and changes the bucket policy, the roles' policies and both task definitions. Nothing of pahma's is replaced.
- [ ] `./bmu aws deploy` (the image tag ends in `-dirty`). The sign-in page now starts with a Museum list: PAHMA and PAHMA copy.
- [ ] `./bmu aws reader-secret` is refused ("one of: pahma pahma2"); `./bmu aws reader-secret pahma2` sets pahma2's (the same QA reader account). `status` lists both museums, each "set".
- [ ] Sign in to PAHMA copy with your QA account. The header shows PAHMA copy, and PAHMA's jobs aren't listed. Add a file: `list-objects-v2 --prefix staging/pahma2/` shows it, and `head-object` shows pahma2's key (`alias/bmu-dev-staging-pahma2`).
- [ ] Server change refused: set pahma2 to `https://example.org` in `CSPACE_TENANTS`; `./bmu aws plan` stops with "'personal-dev' was deployed with pahma2 on https://pahma.qa.collectionspace.org, but its settings now say https://example.org". Put it back.
- [ ] Removal refused with unfinished jobs: keep the draft from above, take pahma2 out of `CSPACE_TENANTS`, and run `./bmu aws plan`: "pahma2 is no longer in the settings, but it has 1 unfinished job(s)". Nothing changes.
- [ ] Put pahma2 back, sign in to PAHMA copy, delete the draft. Take pahma2 out again: `./bmu aws plan` explains the removal and says "(./bmu aws deploy asks before removing it.)"; the plan destroys pahma2's key, alias and secret.
- [ ] `./bmu aws deploy`: type something else at "Type the museum's name (pahma2)": "Stopped; nothing was changed". Run it again and type `pahma2`. After the apply the sign-in page has no Museum list. In the KMS console, pahma2's key is "Pending deletion" (7 days).
- [ ] Delete `backend/bmu/tenants/pahma2.yaml`, and deploy once more so the image is clean (its tag no longer ends in `-dirty`).

**Then**

- [ ] Section 7 (the simulated CollectionSpace), as amended above.
- [ ] `./bmu aws pause` when you're done.

## 11. UCJEPS (60 minutes)

Branch `feature/ucjeps-tenant`. UCJEPS's configuration (`backend/bmu/tenants/ucjeps.yaml`) comes from the legacy BMU and UCJEPS's UI profile; parts of it can only be confirmed on UCJEPS QA (`https://ucjeps.qa.collectionspace.org`). Claude ran the backend suite (with `tests/test_ucjeps.py`) and the frontend type check and lint; Claude could not reach UCJEPS QA. These checks create real records on UCJEPS QA.

**Before starting, on UCJEPS QA**

- [ ] Create them first (none existed on October 8): the roles BMU_Staff, BMU_Intern and BMU_Reader (BMU_Reader with read permission only: Objects, Media, the Person and Organization authorities, vocabularies and the date parser; see deploy/README.md), BMU_Staff on your account, an intern account with BMU_Intern, and a read-only account with only BMU_Reader.

**The configuration against UCJEPS QA** (`scripts/check_cspace.py`). First, in the shell you'll use, so the password isn't shown, saved in a file or kept in the shell's history: `export CSPACE_URL=https://ucjeps.qa.collectionspace.org CSPACE_USER=<you>; read -rs -p "Password: " CSPACE_PASSWORD; export CSPACE_PASSWORD`. Run `unset CSPACE_PASSWORD` when done.

- [ ] `python scripts/check_cspace.py --tenant ucjeps --roles`: your BMU role is staff, with nothing missing.
- [ ] `... --tenant ucjeps --vocabularies`: the Person vocabulary `person`, and the Organization vocabularies `organization` and `institution`, exist.
- [ ] `... --tenant ucjeps --terms "urn:cspace:ucjeps.cspace.berkeley.edu:orgauthorities:name(institution):item:name(UniversityandJepsonHerbariaImageCollection1445039176532)'University and Jepson Herbaria Image Collection'"`: the Slide contributor exists.
- [ ] `... --tenant ucjeps --object <a specimen number, e.g. UC1107670> --show-object`: the Object record has `postToPublic` in `collectionobjects_ucjeps` (the sensitivity rule reads it).
- [ ] Optional, creates records: `... --tenant ucjeps --object <number> --create`: the Media record is created and linked, with Post to public = yes in UCJEPS's UI.

**Locally against UCJEPS QA**

- [ ] `./bmu down qa`, then `BMU_QA_TENANT=ucjeps BMU_ALWAYS_RUN_TIME=true ./bmu up qa`. The label reads "Local · UCJEPS QA" and the branch and commit; sign in with your UCJEPS QA account; the header shows UCJEPS.
- [ ] Add files named after real specimens (`UC1107670.jpg`, `UC1107670_detail.jpg`): the object number is `UC1107670` for both. A name with a space shows "Fix filename".
- [ ] Handling offers Link to existing object, Create new object + link, Media only (no object) and Slide (no object). Slide fills the type Slide (Photograph), the copyright statement and the contributor University and Jepson Herbaria Image Collection, all marked as presets. The media type list is UCJEPS's (digital image, illustration, scanned photograph, slide (photograph) among them).
- [ ] Mark one document Restricted, then submit and let the job run. In UCJEPS's UI, the Media records have Post to public = yes, except the restricted one (no); each is linked to its specimen (Link) or has none (Slide); nothing is reported as an error.
- [ ] A document linked to a specimen with Post to public = no becomes a protected file (if QA has one): "specimen not posted to public", Restricted by default.
- [ ] As the intern: a draft open to interns checks its documents; the languages list loads.
- [ ] `./bmu down qa` when done (the next `./bmu up qa` without `BMU_QA_TENANT` is PAHMA again).

**Then** section 10's second museum in AWS, with UCJEPS.

## 12. Review fixes of 29 October 2026 (45 minutes)

Branch `fix/review-2026-10-29`. Claude ran both full suites (backend with the new `tests/test_lost_answers.py`, `tests/test_review_fixes_auth.py` and `tests/test_review_fixes_input.py`; frontend with lint, type check and tests). These checks need a browser, the simulated CollectionSpace (`./bmu up sim`, Demo tools on) or AWS.

**Lost answers and stopping (simulated CollectionSpace)**

- [ ] Demo tools, Slow (a few seconds per create). Submit a job of 3 documents, and while the first one's file is uploading run `./bmu down sim` then `./bmu up sim` (the worker gets SIGTERM). Within about 2 minutes the job is Failed, "worker stopped", with "SIGTERM" in the technical detail, not after the 5-minute heartbeat check. Reschedule: it completes, and Demo tools' CollectionSpace view shows one Media record and one Blob per document.
- [ ] A document whose step is shown as "sent, not confirmed" or "may have been saved" has no Delete button and can't be deleted with Delete selected.

**Roles and editing**

- [ ] *Automated:* `test_after_a_take_over_the_first_sessions_change_is_refused`. Two browsers, the same draft: take it over in the second, then change a field in the first. The first shows that it's no longer editing; the field isn't changed for the second.
- [ ] Add files, and while they upload click New job (or open another draft). Back in the first draft, the documents whose uploads were stopped show Retry, none says "Upload failed" from the server, and Retry sends each file once.
- [ ] *Automated:* `test_an_intern_cant_delete_a_fix`. As `intern`, in a fix open to interns with one document: Delete is refused ("only staff can delete it"), and the job stays.
- [ ] *Automated:* `test_without_the_groups_permission_the_bulk_group_list_leaves_out`. As `limited` (no groups permission), with the job's group on: the bulk panel's Group list offers "No (leave out)"; "Yes" can't be chosen.

**Sign-in**

- [ ] Ten wrong passwords for one username, then the right one: "Too many failed sign-ins". Another username still signs in. After 15 minutes the first signs in again.

**In AWS (after `./bmu aws deploy`)**

- [ ] Deploy while a job runs: the worker log shows "stopping after the steps in progress", the job ends as worker stopped within 2 minutes, and `./bmu aws logs worker` has no AccessDenied.
- [ ] Sign in and use the editor for a few minutes as staff: no AccessDenied in `./bmu aws logs web` (the row writes are now DynamoDB transactions, and failed sign-ins are counted in the sessions table).

## 13. Review fixes, infrastructure (30 October 2026; 30 minutes in AWS)

Branch `fix/review-infra-2026-10-30`. Claude ran `terraform fmt`, `validate` and `test` (Terraform 1.16.5) and the backend suite; nothing was applied to AWS.

- [ ] `./bmu down all`, then `./bmu up sim`: the app opens at http://localhost:5173 and uploads work (the ports are now published on 127.0.0.1 only). From another computer on the same network, `http://<your Mac's address>:8000/api/health` doesn't answer.
- [ ] `./bmu aws plan`: the changes are the staging keys' policies, the load balancer's security group rule (unchanged port 80), and nothing is replaced.
- [ ] `./bmu aws deploy`: sign in, upload a JPEG and a TIFF (its thumbnail appears), submit, let the job run: no AccessDenied in `./bmu aws logs web` or `./bmu aws logs worker` (the staging keys now allow only the two roles, through S3).
- [ ] With your administrator sign-in, `aws s3 cp s3://<staging bucket>/staging/pahma/<a staged key> -` is refused (AccessDenied from KMS).
- [ ] Optional, with `WAF_ENABLED=true`: deploy, then 25 wrong sign-ins from one address within 5 minutes: after about 20 the page gets a 403 from CloudFront. It lifts within minutes.
- [ ] Optional, once there is a domain: set `ORIGIN_DOMAIN` and `ORIGIN_CERTIFICATE_ARN` (deploy/README.md, HTTPS to the load balancer), deploy, and check the app still opens.

## 14. The design document's review fixes (30 October 2026; 15 minutes)

Branch `docs/review-design-2026-10-30`. Claude ran the backend suite with `tests/test_review_fixes_design.py`. Section 7 of the review is mostly wording in `docs/design.md`; these are the checks for the code that came with it.

- [ ] Chunked uploads through the hosted CollectionSpace (review 7.14). With the QA sign-in in the shell as in section 11, `python scripts/check_cspace.py --tenant pahma --object <a test object number> --create`: "attach file (PUT media/{csid}/blob, chunked like the worker)" succeeds, and the Media record's blobCsid and Thumbnail are read back. If it fails where the earlier check passed, the worker's uploads fail on QA the same way: tell Claude.
- [x] PAHMA's rules follow its public portal ETL. With the QA sign-in in the shell as in section 11, `python scripts/check_cspace.py --tenant pahma --object <an object from a US site> --show-object`: "first field collection place and its broader places" lists the places root first, with United States, the same as the public portal's place hierarchy for that object; "sensitivity by the tenant's rules" names the US-site rule only if the object is a burial object, charm stone or the like. Run it again signed in as the read-only account (BMU_Reader): the places are listed too. If either fails with a refusal, the role can't read `placeauthorities` or `relations`: `scripts/check_cspace_roles.py --tenant pahma` then reports them missing for BMU_Reader (deploy/README.md says to add them). Until they're added, a document linked to a burial object or the like is protected in case, with a warning.
  (Passed, 17 December 2026, on PAHMA QA and PAHMA production, with an object from an Arizona site: the places were
  listed root first through United States, Arizona and Southern Arizona, as on the public portal, and no rule applied.
  At first BMU_Reader could read `relations` but not `placeauthorities` on either server; it was added to the role on
  both. Then `check_cspace_roles.py` found nothing missing and no write for BMU_Reader, and signed in as the
  BMU_Reader account itself the check listed the same places, with no write on any resource. MON-93.)
- [ ] As `intern`, open the Drafts list where a staff-only draft has thumbnails: its expanded row and its preview show placeholders, not the images. Open the draft to interns: the images appear.
- [ ] Optional: in a fix, retry a failed upload, then let the fix expire (or set its `draftExpiresAt` in the past and wait for the sweep): the restored document shows "Upload failed" with Retry.

## 15. A 409, and the security headers (30 October 2026; 15 minutes)

Branch `fix/review-409-headers`. Claude ran the backend suite with `tests/test_review_fixes_409_headers.py`, and loaded the built app in Chromium under the new Content Security Policy (sign-in and every tab, no violations); it couldn't try uploads there.

- [ ] `./bmu up sim`, sign in, add a JPEG and a TIFF, submit and run a job: no "Refused to…" or "Content Security Policy" messages in the browser's console (the local dev server doesn't send the policy, so do this in AWS, below, too).
- [ ] In AWS after `./bmu aws deploy`: the response headers of the page (browser dev tools, Network) include `content-security-policy` with `connect-src 'self' https://…s3…amazonaws.com`, and uploads, thumbnails and a run work with no console errors.
- [ ] Demo tools, fail rule on `media` with status 409 for one file: that document fails with "CollectionSpace refused a request as a conflict", and the job's other documents still run.

## 16. The Selenium tests, bmut (29 October 2026; 15 minutes)

Branch `test/selenium-additional`. The first automated browser checks (`bmut/`, run by `./bmu test`; `bmut/README.md`), on a test stack of their own. They automate parts of sections 2, 2a, 2b and 2i; those steps can be ticked by a passing run instead of by hand.

Claude ran `./bmu test` with `./bmu up sim` running alongside: 15 passed, and the sim stack kept running. The suite found one bug, fixed on the branch: after a session ended, signing in again opened Create / edit job instead of the page you were on (section 2, Sign out and session end, step 2). Claude ran the frontend's lint, typecheck and Vitest (265 tests, one new) in Docker; Node isn't installed on the Mac.

- [ ] Section 2's session-end step by hand: delete the `bmu_session` cookie on Drafts, click Finished jobs, sign in again. Expect Finished jobs, not Create / edit job.

- [ ] With `./bmu up sim` running, run `./bmu test`. Expect every test to pass, and the sim stack at http://localhost:5173 untouched (still signed in, its drafts still there).
- [ ] `./bmu test -k sign_out --headed`: Chrome opens and you can watch the one test.
- [ ] Make a test fail on purpose (change an expected text in `bmut/tests/test_tabs.py`), run it: the report names a screenshot and the page's HTML in `bmut/.run/failures/`. Put the text back.
- [ ] `./bmu test-down` stops the test stack; `./bmu status` still shows sim running.

## 17. The Selenium tests in CI (29 October 2026; 10 minutes, then a few weeks)

Branch `ci/bmut`. Claude checked the workflow with actionlint and ran `./bmu test` on the Mac as CI will (`BMUT_PYTHON`), but couldn't run the CI job itself: it runs once the branch is pushed. On the way, about one run in five failed a sign-in on a fresh stack: a page moves the focus itself half a second after it loads (`putFocusNextTick`), and keys the test typed after that went into the wrong field. The tests now wait for that focus and check what they typed; three runs on fresh stacks and eight cold starts of the failing step then passed.

- [ ] On the pull request, the `bmut` job runs and passes. Note how long it took (the stack's build and start-up are most of it).
- [ ] A pull request that changes only a `.md` file shows `bmut` as skipped.
- [ ] Break a test on a scratch branch (change an expected text in `bmut/tests/test_tabs.py`), push it: the job fails, the log ends with each service's last lines in folded groups, and the run's artifacts hold `bmut-failures` with the screenshot. Delete the branch.
- [ ] After a few weeks of pull requests with no flaky `bmut` failure, make `bmut` a required check (Settings → Branches → the rule for `main`), and say so in `bmut/README.md`, the `ci.yml` comment and this item.

## 18. The Selenium tests: roles and the list tabs (29 October 2026; 15 minutes)

Branch `test/bmut-roles-and-lists`. Tests only: no change to the app. 31 more checks in `bmut/` (`bmut/README.md` lists them), automating most of sections 2c, 2i, 2j, 2k, 2l and 2m; those steps can be ticked by a passing run. Each file signs in once per user (`admin`, `limited`, `intern`), in a browser of its own, and works through its drafts as those people would; the queue tests pause the queue so their jobs wait in it.

Claude ran `./bmu test` on fresh stacks until three runs in a row passed: 46 tests, 3 to 3½ minutes of tests per run after the stack's start-up. Two things were found and fixed in the tests on the way. Every test as `intern` failed at first: Chrome's password manager knows `intern` / `intern` as a leaked password, and its "Change your password" bubble took the keys and clicks the test sent; the tests' browsers now run without the password manager. And one run in six failed the existing `test_name_a_job_and_add_files`: after a reload it read the job name before the page had filled it in; it now waits for it.

Still by hand, because the tests don't cover them: 2c's schedule settings, dragging, the "Sorted view" note, a running job's progress and Cancel run, deleting 20 documents at once, and dark mode; 2i's Demo tools "Sign in as" box; 2j step 6 (an intern losing access while editing); 2k's thumbnail, the Creator search, Language list and date preview as an intern, the `reader:` log lines and `bmureader` at sign-in; 2l's Show list counts and step 7, and the purple in dark mode; 2m's audit log.

Two things the tests showed, neither changed here:

- Take over: the first person's editor turns read-only at their next change (a refused save), not on its own; the test makes a change. Section 2c's step reads as if it happened at once. Say whether it should.
- An intern's "Submit for review…" tooltip in the editor reads "Fix or exclude the documents marked Needs fixing first" for one document too; the same button on a Drafts row counts them ("the document", "the 2 documents").

- [ ] On the pull request, the `bmut` job passes. Note how much longer it took than on earlier pull requests.
- [ ] `./bmu test -k roles --headed`: watch the intern's and admin's browsers work side by side.

## 19. The Selenium tests: the editor, Finished jobs and jobs that collide (29 October 2026; 15 minutes)

Branch `test/bmut-editor-finished-collisions`. Tests only: no change to the app. 22 more checks in `bmut/` (`bmut/README.md` lists them), automating most of what was left of sections 2a and 2b, and of 2d, 2g and 2n; those steps are marked above. Three new files, `test_editor.py`, `test_finished_jobs.py` and `test_queue_collisions.py`, and one test added to `test_drafts_and_queue.py`. The runs that fail on purpose get their failures from Demo tools ("Make CollectionSpace fail"), each naming one file; a failed browser upload, which Demo tools can only slow down, comes from Chrome blocking the stack's S3 address.

Claude ran `./bmu test` three times in a row, each on a fresh stack: 68 tests passed each time, about 5 minutes of tests per run after the stack's start-up (46 before). The new tests passed first time apart from their own expectations, which the runs corrected (what a job reads when one document fails, and "1 done · 1 partial").

Still by hand, because the tests don't cover them: 2a's 30-document expand-all scroll, Save draft, dark mode and the large-draft paging speed; 2d's paging in the results, the run history's order over several runs, Reschedule opening the job, and dark mode; 2g's drag and drop, other jobs keeping their places after Reorder, and that nothing was created for the document that failed; 2n's preview buttons other than Edit.

Three things the tests showed, none changed here:

- In the read-only preview of a draft someone else is editing (the locked banner), Submit job is on: the job name and the documents are off, Submit isn't. Say whether it should be off too.
- "Change selected documents": Apply to all applies at once. Section 2a's step expects a confirmation; there is none now (Delete selected still asks).
- A job in which one document fails and the others are done reads "Needs attention", whichever step failed; "Failed" is only for a run that stopped as a whole, such as CollectionSpace refusing the sign-in. Section 2d's "make a job need attention and one fail" needs a failure of that kind (Demo tools: `media` with 401).

- [ ] On the pull request, the `bmut` job passes. Note how long it took.
- [ ] `./bmu test -k test_queue_collisions --headed`: watch the intern's Job queue flag job A after admin's "Move anyway", without a reload.

## 20. The shared simulator, the fakecspace package (30 October 2026; 15 minutes, on a network with IPv4 to PyPI)

Branch `feature/fakecspace-package`. The simulated CollectionSpace is now the `fakecspace` package (0.2.0, from PyPI), in
place of `backend/fakecspace`, in its own image for every local stack as in AWS. It starts empty and its image seeds the
BMU's samples; PAHMA's tenant ID there is 14. The backend tests and the Selenium tests cover the app; these checks are
of the stacks and the Demo tools. Rebuild first: `./bmu down sim`, then `./bmu up sim` (the build downloads the package,
so not on the T-Mobile hotspot, which gives no IPv4).

- [ ] **1. It starts seeded.** `./bmu logs sim fakecspace` shows Uvicorn on port 8180, and Demo tools' sample objects
  list the 18 Objects (12-2001 to 12-2007 sensitive or nearly, 3-1004 deleted). `curl localhost:8180/_fake/state` shows one
  Media record, 15-1234.
- [ ] **2. Sign in** as `admin` (staff), `intern` (intern) and `reader` (refused), with Sign in as and by typing.
- [ ] **3. A job runs.** Submit a job with `15-1240_1.jpg` and `1-2345_a.jpg`: Completed, with the Media records,
  Blobs and Relations in `/_fake/state`.
- [ ] **4. Make CollectionSpace fail.** In Demo tools, add `upload` with 413, Times 1, "in job runs", mentioning
  `1-2345`: the list shows "upload → 413 if “1-2345”, 1 of 1 left". Run a job with that file: its document fails with
  "File too large", and the editor's checks were unaffected. Add one "everywhere", then Clear failures.
- [ ] **5. Resets seed the samples again.** Reset the simulator, then Reset everything: each time the sample objects are
  the 14 again and a job with `15-1240_1.jpg` finds its Object.
- [ ] **6. The commands.** The commands box's simulator lines (copy them) add a rule, reset and seed, run as shown.
- [ ] **7. AWS, with the simulator** (`SIMULATED_CSPACE=true`, an environment you can redeploy): `./bmu aws deploy`
  builds the simulator's image from the package and the service starts. There are no Demo tools there, so: a job with
  `15-1240_1.jpg` finds its Object (the samples were seeded), and an intern's checks work (the `bmureader` secret).
- [ ] On the pull request, the `bmut` job passes: the Selenium tests run against the package's simulator.

## 21. Shared mode, with Serena (30 October 2026; 20 minutes)

Branch `feature/shared-simulator`. `./bmu up shared` uses the simulator shared with Serena (cspace-fakecspace's
`compose.shared.yml`, merged in its PR #6: a clone of its `main` beside this one, `git pull` first) in place of one
of its own. Serena's side is its testing checklist section 53. Start with `docker compose -p fakecspace-shared down`.

- [ ] **1. It starts the simulator.** `./bmu up shared` says "Starting the shared simulator from ../cspace-fakecspace",
  then the BMU is up at http://localhost:5673 with the label "Local · simulator shared with Serena" and the branch and commit. `./bmu status`
  lists `shared`.
- [ ] **2. Seeded.** Demo tools' sample objects list the 18 Objects. `./bmu up shared` again says the simulator is
  already running, and the objects are still 14 (not 28).
- [ ] **3. A job runs.** A job with `15-1240_1.jpg`: Completed, and `curl -s localhost:8680/_fake/media` lists its
  Media record with a Blob.
- [ ] **4. No reset.** Demo tools have no "Reset simulated CollectionSpace", and say why under the Reset box. Reset
  everything's question says the simulator isn't reset; after it, the job is gone but its Media record is still in
  `localhost:8680/_fake/media`.
- [ ] **5. Through Serena.** `./serena up shared` (cspace-media-server) says the simulator is already running. In
  Serena's admin app, Manual refresh for PAHMA, "Make one from the simulator": the BMU's record is listed. Apply, then
  the image comes out of Serena.
- [ ] **6. Down.** `./bmu down shared` says the shared simulator is still running; `./bmu up sim` still works beside it.

## 22. CI's sign-in to ECR Public (31 October 2026; 15 minutes, signed in to the personal account)

Branch `feature/ecr-public-sign-in`. The `bmut` job signs in to ECR Public before pulling base images
(deploy/README.md, "CI's sign-in to ECR Public").

- [ ] **1. Create the role.** `aws sso login --profile bmu-personal`, then `./bmu aws ci-role`: the plan creates the
  role `bmu-ci-ecr-public-pull`, its policy and (unless the account has one) GitHub's OIDC provider, and nothing else.
  Type `yes`. It prints a `gh variable set ECR_PUBLIC_ROLE_ARN ...` command.
- [ ] **2. Set the variable.** Run that command; `gh variable list` shows `ECR_PUBLIC_ROLE_ARN`.
- [ ] **3. CI signs in.** Re-run the pull request's `bmut` job: "Sign in to AWS for ECR Public" and "Sign in to ECR
  Public" pass, and the images build.
- [ ] **4. Nothing more.** In the IAM console, the role's trust names only this repository, and its one policy has
  only `ecr-public:GetAuthorizationToken` and `sts:GetServiceBearerToken`.
- [ ] **5. Again changes nothing.** `./bmu aws ci-role` a second time: "No changes".

## 23. Stage 2 in UC Berkeley's account: an existing VPC, the load balancer front door and the deployer policy (8 November 2026)

Branches `feature/vpc-devqa-deployer-policy` and `feature/stage2-alb-front-door`. `ucb-qa` deploys into Operations'
dev/QA VPC (deploy/README.md, "Deploying into an existing VPC") with `FRONT_DOOR=alb` ("Stage 2: UC Berkeley's
account"), as `rtl-BmuQaDeployer` (deploy/iam/README.md). Steps 1 and 2 in the personal account (15 minutes); the
rest in UC Berkeley's account once Operations has created the role (about an hour, plus waiting for Operations' two
DNS records). Every command from `cd ~/dev/src/rtl/cspace-bulk-media-uploader`, on a clean checkout of `main`
(`REQUIRE_CLEAN=true`).

Already checked (8 November 2026, with Serena's stage 2 profile): vpc-devqa's S3 gateway endpoint is `available`, the
app subnets' route table is among its route tables, and its policy is AWS's default (allow everything). So the tasks'
own writes reach the staging bucket through it, as the upload rule (BQ31) needs.

- [x] **1. The personal environment keeps CloudFront.** `aws sso login --profile bmu-personal`, then
  `./bmu aws plan`. Expected: the CloudFront distribution, function and VPC origin and the prefix list rule are
  listed as "has moved to …[0]", and nothing is destroyed or replaced (the load balancer's security group keeps its
  description). Anything to be destroyed or replaced: stop and note it. (Passed, before November 9, 2026.)
- [x] **2. The parts.** `python3 deploy/iam/split-policy.py`. Expected: three parts, each at most 6,144 characters,
  written to `deploy/iam/out/` (`git status` doesn't list them), and no `cloudfront` in any. These are the files
  Operations attaches. (Passed, before November 9, 2026.)
- [x] **3. The settings.** `ucb-qa.local.conf` as in `ucb-qa.conf`'s comments: the VPC, its private and
  public subnets, `CREATE_GATEWAY_ENDPOINTS=false`, `DOMAIN_NAME` from Operations and `ALLOWED_CIDRS` (campus and
  VPN). `git status` lists no change. (9 November 2026: made from Serena's `ucb-stage2.local.conf`, the same account,
  VPC and subnets, with `ALLOWED_CIDRS` from its `ADMIN_CIDRS`, four ranges. With `ACCOUNT_ID` already set there, step
  4 doesn't ask to confirm the account: it checks the signed-in account against it.)
- [x] **4. The certificate.** Sign in to IAM Identity Center through the session that `bmu-qa-deploy`'s
  `source_profile` uses (`aws sso login --sso-session <name>`; `aws sso login --profile bmu-qa-deploy` fails, because
  that profile takes the role from another profile rather than signing in itself), and check the role:
  `aws sts get-caller-identity --profile bmu-qa-deploy` ends in `assumed-role/rtl-BmuQaDeployer/…`. Then
  `./bmu aws deploy --env ucb-qa`. Expected: it creates the image repository and the certificate, prints the
  validation record (`CNAME _….bmu-qa.… _….acm-validations.aws.`) and stops, with nothing built. Send the record to
  Operations (the Ops ask). Once they've added it, `aws acm list-certificates --profile bmu-qa-deploy --region
  us-west-2` shows the certificate `ISSUED` (minutes to an hour). (9 November 2026: created the state bucket, the
  repository, its lifecycle policy and the certificate, 3 resources, no `AccessDenied`; printed the record and
  stopped. `ISSUED` within minutes of Operations adding it. The profile needs `duration_seconds` between 900 and
  3600: AWS refuses a shorter session.)
- [x] **5. Plan and deploy.** `./bmu aws deploy --env ucb-qa` again. Expected, in the plan: no `aws_cloudfront_*`
  resources and no `aws_vpc`, `aws_subnet`, `aws_internet_gateway` or `aws_route_table`; the load balancer
  `internal = false` in the public subnets; one listener, HTTPS on 443 (no port 80); one security group rule per
  allowed range, on 443; the web ACL (`scope = "REGIONAL"`), its association and its log group
  `aws-waf-logs-bmu-qa`; the bucket policy's `UploadsOnlyFromTheAllowedAddressesOrTheVpc`. After `yes` it
  finishes and prints the load balancer's DNS name. On `AccessDenied`, note the action and resource here, stop, and
  fix the policy (a pull request, then the changed part to Operations). (9 November 2026: 58 to add, 0 to change,
  0 to destroy; everything above as expected, the VPC and subnets only read; the listener uses
  `ELBSecurityPolicy-TLS13-1-2-2021-06`. "Apply complete! Resources: 58 added", no `AccessDenied`, so the deployer
  policy needed no change. The deploy's own health check answered `000`, as expected before the name's record.)
- [x] **6. The name's record.** Operations points `DOMAIN_NAME` at the load balancer's DNS name (a CNAME). Then
  `./bmu aws reader-secret pahma --env ucb-qa` (PAHMA QA's read-only account). (9 November 2026: the record was in
  within the hour; the reader secret set.) Before the record exists, the app can be checked through the load
  balancer under the real name, with a valid certificate:
  `curl --connect-to <DOMAIN_NAME>:443:<load balancer's DNS name>:443 https://<DOMAIN_NAME>/api/health`.
- [x] **7. Access from campus and the VPN.** From campus, and from home on the VPN: `https://<DOMAIN_NAME>` opens
  the sign-in page; the certificate is valid for the name; `curl -sS -D - -o /dev/null https://<DOMAIN_NAME>/api/health`
  answers `200` and shows `strict-transport-security`, `content-security-policy` and `x-frame-options: DENY`
  (`curl -sI` sends `HEAD`, which `/api/health` answers with `405`, though with the same headers).
  `http://<DOMAIN_NAME>` doesn't connect (no port 80). (9 November 2026, on the VPN: all as expected; port 80 timed
  out after 10 seconds.)
- [x] **8. Access from off campus.** Off the VPN (a phone's hotspot): `https://<DOMAIN_NAME>` times out (the
  security group drops it; no 403 page as with CloudFront). (9 November 2026: timed out.)
- [x] **9. The app, as Serena's #197 taught.** Sign in with a PAHMA QA staff account, add a file to a job (the
  browser's upload to S3 works from campus), check its thumbnail appears (the tasks' own write, through the
  endpoint), submit and run it (real records on PAHMA QA); sign in as an intern and open a draft (the languages list
  loads). Watch `./bmu aws logs web --env ucb-qa` and `worker` for `AccessDenied`. To hide the requests every open
  page repeats: `./bmu aws logs web --env ucb-qa 2>&1 | grep --line-buffered -vE '"GET /api/(jobs|schedule|health)[^"]*" 200 '`.
  (9 November 2026: two jobs of 5 and 4 documents, JPEG and TIFF, uploaded, thumbnails stored, submitted and run:
  9 Media records with their files, their Relations and one new Object, every CollectionSpace call `200` or `201`.
  An intern made a 7-document draft, its checks and the languages list worked through the read-only account, and
  sent it for review. No `AccessDenied` or traceback in either log. A thumbnail asked for in the second after a
  document's upload or run answers `404` until it exists; the page shows it at the next refresh.)
- [ ] **10. Uploads refused from off campus.** With a job open from campus, note a presigned upload (the browser's
  network panel, the POST to the staging bucket); the same upload from off campus (or, simpler: the BMU used from off
  campus can't load at all, step 8) is refused by S3 with `AccessDenied`. Optional: it shows that the bucket rule,
  not only the load balancer, keeps uploads to the allowed ranges. (9 November 2026: not done; step 8 passed.)
- [x] **11. The WAF's logs.** In CloudWatch Logs, `aws-waf-logs-bmu-qa` has entries for steps 7 to 9; an entry's
  `httpRequest` shows the path, the query string `REDACTED` and no `cookie` value. In the WAF console, the web ACL's
  sampled requests show the managed rule sets' matches as `COUNT`. After a week of logs, decide on
  `WAF_MANAGED_RULES=block` (BQ28). (9 November 2026, read with `aws logs tail aws-waf-logs-bmu-qa --since 4h`:
  2,801 entries, all `ALLOW`; every query string and every cookie header `REDACTED`. The only managed rule matched
  was the common rule set's `SizeRestrictions_BODY`, 8 times, as `COUNT`: thumbnails and saves over 8 KB, which
  `waf.tf` keeps at count whatever `WAF_MANAGED_RULES` says.)
- [x] **12. Nothing else in the VPC.** In the VPC console, filtered by the tag `project=bmu`: only the BMU's security
  groups. Its route tables are unchanged. (9 November 2026, with `aws ec2 describe-security-groups`,
  `describe-vpc-endpoints` and `describe-route-tables` filtered by the tag: the security groups `bmu-qa-alb`,
  `bmu-qa-web` and `bmu-qa-worker`, and no endpoints or route tables.)
- [ ] **13. Destroy** (only if that's the plan before acceptance). `./bmu aws destroy --env ucb-qa`: it finishes,
  and the VPC console no longer lists anything tagged `project=bmu`. A later deploy reuses the validation record but
  has a new load balancer: Operations repoints the name (BQ32). (9 November 2026: not done; `ucb-qa` stays up for
  acceptance.)

Found on the way (9 November 2026): status badges need a description on hover and focus (#141), and the review and
checks badges in Drafts and the Job queue are too long for the row.

## 24. The deployer rehearsal (8 November 2026; about 2 hours, in the personal account)

Branches `feature/deployer-rehearsal` and `feature/stage2-alb-front-door`. The BMU deployed into a VPC like Operations',
as a role with only the deployer policy, with stage 2's front door (deploy/README.md, "Rehearsing the deploy in your
own account"), so that missing permissions are found before Operations attaches it. Every command from
`cd ~/dev/src/rtl/cspace-bulk-media-uploader`. Note here every `AccessDenied`: the action, the resource, and the fix
to `deploy/iam/bmu-deployer-policy.json`.

- [x] **0. The rehearsal's name (BQ23).** A name under the Route 53 zone Serena's rehearsal used, in the personal
  account (check the zone still exists: `aws route53 list-hosted-zones --profile bmu-personal`). Put it in
  `personal-rehearsal.local.conf` as `DOMAIN_NAME=…` (never in the committed `.conf`).
- [x] **1. What Operations provides.** `aws sso login --profile bmu-personal`, then
  `./bmu aws rehearsal-vpc --env personal-rehearsal`. The first time it asks to confirm the account (yes). Expected:
  Terraform's plan lists a VPC, four subnets, an internet gateway, an Elastic IP, a NAT gateway, two route tables and
  four associations, the role `rehearsal-devqar-deployer`, and three policies `rehearsal-devqar-deployer-1` to `-3` with
  their attachments; nothing named `bmu-`. Type `yes`. It saves `VPC_ID`, `APP_SUBNET_IDS` and `LB_SUBNET_IDS`, then
  prints a `[profile bmu-rehearsal-deploy]` section.
- [x] **2. The deployer's profile.** Add that section to `~/.aws/config`. Check:
  `aws sts get-caller-identity --profile bmu-rehearsal-deploy` shows an `assumed-role/rehearsal-devqar-deployer/…` ARN.
- [x] **3. The certificate, as the deployer.** `./bmu aws deploy --env personal-rehearsal`. Expected: the image
  repository and the certificate are created, the validation record is printed, and it stops. Add the record in
  Route 53 by hand, as Operations will (a CNAME, the name and value printed). Wait for `ISSUED`.
- [x] **4. Deploy as the deployer.** `./bmu aws deploy --env personal-rehearsal` again. Expected: the image is built
  and pushed, Terraform plans the BMU with no CloudFront, no VPC or subnets of its own, two gateway endpoints
  (`CREATE_GATEWAY_ENDPOINTS=true`), the internet-facing load balancer, the WAF and the simulator, and after `yes`
  (5 to 10 minutes) it prints the load balancer's DNS name. Add the name's record in Route 53 (a CNAME to it). Note
  any `AccessDenied` (then step 5). In particular: the certificate's tags, the web ACL and its association
  (`SetWebAcl`), the WAF's logging (log delivery, the resource policy), and the gateway endpoints on the VPC's route
  table.
- [x] **5. If something was denied.** Add the permission to the policy, run
  `./bmu aws rehearsal-vpc --env personal-rehearsal` (as administrator; the plan changes only the policies), then step 4
  again; Terraform continues where it stopped. `python3 deploy/iam/split-policy.py --check` still fits in three parts.
- [x] **6. The app, as Serena's #197 taught.** From this computer: `https://<DOMAIN_NAME>` opens; sign in as
  `admin`, make a job with a file (its thumbnail appears: the tasks' write through the endpoint), submit it (it runs
  at once: `ALWAYS_RUN_TIME=true`), see it finish; sign in as `intern` and open a draft (the languages list loads).
  Meanwhile `./bmu aws logs web --env personal-rehearsal` and `worker` show no `AccessDenied` (the app's own roles,
  not the deployer's). From a phone off your network, the name times out.
- [x] **7. Day-to-day commands as the deployer.** `./bmu aws status` (it shows the front door), `pause`, `resume`,
  `allow-my-ip` and `logs fakecspace`, each with `--env personal-rehearsal`: none is denied.
- [x] **8. Destroy as the deployer.** `./bmu aws destroy --env personal-rehearsal`: it finishes, with no
  `AccessDenied` (the certificate is deleted with the registry). Delete the name's record in Route 53; keep the
  validation record if the rehearsal may run again (it stays valid for the same name).
- [x] **9. Remove the rehearsal.** `aws sso login --profile bmu-personal` if needed, then
  `./bmu aws rehearsal-vpc --env personal-rehearsal destroy`; type `yes`. `personal-rehearsal.local.conf` no longer
  has `VPC_ID`, `APP_SUBNET_IDS` or `LB_SUBNET_IDS`; the `[profile bmu-rehearsal-deploy]` section can be removed from
  `~/.aws/config`.
- [x] **10. The result.** If the policy changed, commit it (with these notes) before the ask goes to Operations.

Result (8 November 2026, personal-rehearsal, from `main` after PR 128): **no `AccessDenied` anywhere, so the deployer
policy needs no change** (step 5 was not needed). `rehearsal-vpc` added 21 resources, none named `bmu-`, and the
deployer's profile showed the assumed role. The first deploy as the deployer added 5 (the two image repositories, a
lifecycle policy, and the certificate with its tags); the certificate was `ISSUED` about a minute after the validation
record was added. The second added 66, among them the web ACL, its association and logging (with the log resource
policy), both gateway endpoints, the internet-facing load balancer with its HTTPS listener (TLS 1.3 policy), and the
simulator with its service discovery; the load balancer's security group allowed only this computer's address. In the
app, admin and intern signed in, the languages list loaded, every thumbnail was written through the endpoint, the job
ran to Completed, and a phone off the network timed out. The web and worker logs had no `AccessDenied`. `status`,
`pause`, `resume`, `allow-my-ip`, `logs fakecspace`, `destroy` and `rehearsal-vpc … destroy` all finished, and the
local conf lost its network IDs. One file of the first job was marked "Upload failed" although it was in S3: an app
race on `uploaded` (409), not a permission; fixed in PR 131 and checked in section 25. Two slips, for next
time: the name's record was first created with a placeholder as its value (a runnable command must never hold one),
and macOS then kept the bad answer cached until `dscacheutil -flushcache`.

## 25. Uploads that finish together, on real DynamoDB (8 November 2026; 10 minutes, on an AWS environment)

Branch `fix/uploaded-transaction-conflict`. Found in section 24: three files added at once, and one
`POST …/rows/<n>/uploaded` answered 409 while the others answered 200, so the page marked a file that was in S3
"Upload failed" (Retry then worked). Real DynamoDB cancels a transaction whose items another write is changing at
that moment (`TransactionConflict`): each `uploaded` saves its row in a transaction that checks the job item, and the
editor's `/check` saves the rows' checks meanwhile. moto never does this, so the tests simulate it
(`backend/tests/test_upload_races.py`); only an AWS environment shows the real thing.

- [x] **1. Many files at once.** On an AWS environment (DynamoDB, not the local one), sign in as `admin`, make a job and
  add 10 to 20 small JPEGs in one go. Expected: every document ends "Uploaded", none "Upload failed".
- [x] **2. The log.** `./bmu aws logs web --env <env>`: no `uploaded` answered 409. Lines
  `put_row: job … row …: transaction conflict (…), trying again` may appear (the cancellation reasons, for the
  record); a `transaction cancelled (…)` line means a save gave up: note its reasons here.
- [x] **3. Twice more**, with a different number of files, since the race depends on timing.

Result (8 November 2026, personal-rehearsal, image `c80d900`, after PR 131): four jobs of 25, 13, 22 and 24 files.
Every document ended "Uploaded", and all 84 `uploaded` requests answered 200, none 409. Three saves met a conflict
and went through on the retry, each logged as `transaction conflict (None,TransactionConflict), trying again`: the
reasons follow the transaction's order, so the row's own put was fine (`None`) and the check on the job item met
another transaction on that item (`TransactionConflict`). Two came during the uploads (row 17 of the first job, row
11 of the second). The third came during the fourth job's first `/check`, before any upload: the check's own row
saves also check the job item, so they can conflict with each other too, and the retry covers them. There was no `transaction cancelled` line. The cause found in section 24 is confirmed, and the retry
works.

## 26. No Route 53 in the deployer policy (8 November 2026; nothing to do until the next rehearsal or UC Berkeley deploy)

Branch `fix/deployer-policy-no-route53`. The deployer policy no longer has any Route 53 or Cloud Map permission; the
rehearsal's role gets them inline from `deploy/iam/bmu-simulator-dns-policy.json`, for the simulator only. CI checks
both (`backend/tests/test_deploy.py`, `deploy/terraform/rehearsal/tests`). What only a real run shows:

- [ ] **1. The parts.** `python3 deploy/iam/split-policy.py`. Expected: three parts, each at most 6,144 characters;
  `grep -lE '"(route53|servicediscovery):[A-Z]' deploy/iam/out/*.json` lists none (the region Deny's `route53:*`
  exemption doesn't match).
- [ ] **2. The next rehearsal** (section 24): `./bmu aws rehearsal-vpc --env personal-rehearsal` shows the role's
  inline policy `rehearsal-<env>-simulator-dns`, and the deploy, with the simulator, ends with no `AccessDenied`.
- [ ] **3. The UC Berkeley deploy** (section 23, steps 4 and 5): no `AccessDenied` on `route53:` or
  `servicediscovery:` (it creates neither: there is no simulator there).

## 27. Thumbnails kept per session (9 November 2026; 15 minutes, on your local stack, then on ucb-qa)

Branch `fix/thumbnail-cache-per-session`. The browser keeps a thumbnail only under the signed-in session's key (`k` in
the thumbnail's address), and signing out clears the browser's cache of the BMU. CI checks the server's answers
(`test_the_browser_keeps_a_thumbnail_only_under_its_sessions_key`) and the address (`thumbs.test.ts`); only a real
browser shows what it does with them. Restart first: `./bmu down sim`, then `./bmu up sim`, and open
http://localhost:5173 in Chrome, with the developer tools open on the Network panel.

- [x] **1. The address and the answer.** Sign in as `admin`, make a job with two JPEG files and run it (Run now), then
  open Finished jobs and expand it. Expected: each thumbnail's request is `…/thumbnail?v=…&k=<16 characters>`, and its
  answer has `cache-control: private, max-age=300`. Collapse and expand the job again: the requests show
  "(memory cache)" or "(disk cache)".
- [x] **2. Sign-out.** Choose Sign out. Expected: the `POST /api/logout` answer has `clear-site-data: "cache"`.
- [x] **3. The next user.** Within 5 minutes, sign in as `intern` (the job is staff only) and expand the same job in
  Finished jobs. Expected: grey tiles, not the images; the requests carry a different `k` and answer `404`
  (`./bmu logs sim web` shows them). Since section 28, the intern's page doesn't ask for these thumbnails at all: grey tiles, and
  no thumbnail requests.
- [x] **4. Back as staff.** Sign out, sign in as `admin` again: the thumbnails show, with a new `k`.
  (Steps 1 to 4: passed, 9 November 2026.)
- [x] **5. On ucb-qa,** after `./bmu aws deploy --env ucb-qa`: repeat steps 1 to 3 with a PAHMA QA staff account and an
  intern's, as on November 9 (section 23). Expected: the intern sees no thumbnails of the staff-only jobs.
  (9 November 2026, image `afa14f8`: the intern saw grey tiles; every thumbnail request carried the session's `k` and
  answered `404`. `POST /api/logout` answers with `clear-site-data: "cache"`.)

## 28. No repeated requests for thumbnails that are refused (9 November 2026; 10 minutes, on your local stack)

Branch `fix/thumbnail-requests`. Found on ucb-qa on November 9 (section 27, step 5): an intern who expanded two
staff-only jobs in Finished jobs rightly got grey tiles, but the page asked for the same thumbnails again at every
refresh (every 4 seconds), each answered `404`, filling the web log. Now a thumbnail that failed is asked for again only
when its document changes (a new `v`) or its file reaches CollectionSpace, and an intern's page doesn't ask for
thumbnails the server always refuses an intern: those of a staff-only job, and those of documents already in
CollectionSpace. Staff see what they saw before. CI checks each case in `thumbs.test.ts`; only a real browser shows the
requests it makes.

Start clean: in a terminal,

```bash
cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu down sim && ./bmu up sim
```

then open http://localhost:5173 in Chrome, with the developer tools open on the Network panel and its filter set to
`thumbnail`. In a second terminal, follow the web app's log, showing only thumbnail requests:

```bash
cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu logs sim web | grep --line-buffered thumbnail
```

- [x] **1. Staff, as before.** Sign in as `admin`, make a job with two JPEG files and one TIFF, and leave it staff only.
  Open Drafts and expand the job. Expected: the three thumbnails show; the TIFF's may take a refresh or two (5 seconds
  each) while it is made, and appears once it is stored. Choose Run now and wait for the job to finish. Open Finished
  jobs and expand it. Expected: the three thumbnails show, now CollectionSpace's derivatives, each requested once.
  (9 November 2026: passed. Steps 1 to 4 were run in Claude's built-in browser, its network log and the web log
  standing in for Chrome's Network panel. Each thumbnail was requested once in Drafts and once in Finished jobs. After
  the run the TIFF shows a "TIF" tile, not an image: the simulated CollectionSpace serves the TIFF itself as its
  derivative, which a browser can't show, where real CollectionSpace makes a JPEG. It wasn't requested again.)
- [x] **2. An intern, staff-only job.** Sign out and sign in as `intern`. Open Finished jobs, expand the job, and wait 20
  seconds (five refreshes). Expected: grey tiles; the Network panel shows no thumbnail requests, and the log in the
  second terminal shows no new lines.
  (9 November 2026: passed: grey tiles; no thumbnail requests in 24 seconds, and no new lines in the log.)
- [x] **3. An intern, a draft open to interns.** As `intern`, make a draft with one JPEG file, then open Drafts and
  expand it. Expected: its thumbnail shows, requested from the web app (a staged file, which the server gives an intern
  of a draft open to interns; the editor shows the one made in the browser instead).
  (9 November 2026: passed: one request, answered `200`, and the thumbnail shows.)
- [x] **4. An intern, after a run.** Sign out, sign in as `admin`, open the intern's draft, and choose Submit job, then
  Run now from Job queue. Once it has finished, sign out and sign in as `intern` again, open Finished jobs and expand
  that job (open to interns, its file now in CollectionSpace). Expected: a grey tile, no thumbnail request in the
  Network panel and no new line in the log, for as long as the page stays open.
  (9 November 2026: passed: a grey tile; no thumbnail request in 25 seconds, and no new line in the log.)
- [ ] **5. A failed thumbnail isn't asked for again.** Tick Disable cache in the Network panel. As `admin`, expand the
  first job in Finished jobs. In the Network panel, right-click one thumbnail request and choose Block request URL,
  then collapse and expand the job. Expected: that tile is grey and its request shows as blocked once; wait 20 seconds:
  it isn't requested again. Remove the block (Network request blocking panel) and untick Disable cache.

## 29. The sign-in hint names what signs in (9 November 2026; 2 minutes, on ucb-qa's profile)

Branch `fix/aws-sign-in-hint`. When `./bmu aws` finds no sign-in it names the command to run. It used to name
`aws sso login --profile <the environment's profile>`, which fails for a profile that takes a role from another
(`source_profile`), such as `bmu-qa-deploy` ("Missing the following required SSO configuration values"). It now
follows `source_profile` and names that profile's SSO session (`--sso-session`), or the profile itself when it has
SSO settings of its own. CI checks the cases against a sample configuration
(`test_the_sign_in_hint_names_what_signs_in`); this checks it against your own `~/.aws/config`.

- [x] **1. Signed out.** Sign out of IAM Identity Center, then ask for ucb-qa's status:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && aws sso logout && ./bmu aws status --env ucb-qa
  ```

  Expected: "Not signed in to AWS for 'ucb-qa'. Run: aws sso login --sso-session <your session's name>", not
  `--profile bmu-qa-deploy`. (Before section 30's fix, cached role credentials could hide a sign-out for up to an
  hour.)
  (12 November 2026: passed: it named `aws sso login --sso-session berkeley`. The first try, with the role's
  credentials still cached, ended in a Terraform init error instead of the hint; after `rm -rf ~/.aws/cli/cache` it
  gave the hint. That gap is section 30.)
- [x] **2. The named command works.** Run the command it named, then `./bmu aws status --env ucb-qa` again. Expected:
  the environment's status, with no sign-in message.
  (12 November 2026: passed: it signed in, and the status showed ucb-qa with web 1 of 1 and worker 1 of 1, image
  `8fd4737`.)
- [x] **3. A personal profile.** `aws sso logout`, then `./bmu aws status` (personal-dev). Expected: it names
  `bmu-personal`'s session (`aws sso login --sso-session …`, or `--profile bmu-personal` if that profile has its own
  SSO settings), and that command signs you in.
  (12 November 2026: passed: it named `aws sso login --sso-session bmu-personal`, which signed in; personal-dev showed
  "Not deployed".)

## 30. Signed out, with the role's credentials still cached (12 November 2026; 3 minutes, on ucb-qa's profile)

Branch `fix/aws-sso-token-check`. The AWS CLI keeps the credentials of a role it took (`source_profile`, as
`bmu-qa-deploy` does) in `~/.aws/cli/cache` for up to an hour, and `aws sso logout` leaves them. `./bmu aws` used to
take a passing `aws sts get-caller-identity` as signed in, and Terraform, which doesn't read that cache, then failed
in `terraform init` ("failed to read cached SSO token file"). It now also checks for the SSO token Terraform starts
from (`~/.aws/sso/cache`): there and not expired, or renewable with its refresh token. CI checks the cases with a fake
`aws` (`test_cached_role_credentials_without_an_sso_token_are_not_signed_in`); this checks it with the real one.

- [ ] **1. Signed out, credentials cached.** Sign in, use the profile once so the CLI caches the role's credentials,
  sign out, and ask for ucb-qa's status within the hour:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && aws sts get-caller-identity --profile bmu-qa-deploy >/dev/null && aws sso logout && ./bmu aws status --env ucb-qa
  ```

  Expected: "Not signed in to AWS for 'ucb-qa'. Run: aws sso login --sso-session <your session's name>", and no
  Terraform error. (Section 29's step 1 no longer needs the cached credentials to expire.)
- [ ] **2. Signed in.** Run the command it named, then `./bmu aws status --env ucb-qa`. Expected: the environment's
  status, with no sign-in message.

## 31. Settings in SSM Parameter Store (13 November 2026; about 40 minutes, in the personal account)

Branch `feature/settings-ssm`, the deploy pipeline's second pull request (design: Deploys, BP4). An environment with
`SETTINGS=ssm` keeps its settings in SSM Parameter Store in its own account instead of in the files on one computer,
so that whoever deploys it, and later the pipeline's build, reads the same values. The account's administrator puts
them there with `./bmu aws settings push`; the deployer only reads them, and its policy gains exactly that
(`SettingsRead`, and `ssm:DescribeParameters`). CI checks the commands with a stand-in `aws`
(`backend/tests/test_aws_script.py`); this checks them, and the deployer policy, with the real one.

It uses `personal-rehearsal`, whose deployer role has only the deployer policy, as Operations attaches it. Nothing is
deployed: the steps make the rehearsal's VPC and deployer role, which `./bmu aws status` needs, then delete them. Its
NAT gateway costs a few cents an hour while it exists, so do it in one sitting.

**Before you start.** In your BMU clone, on this branch (`git switch feature/settings-ssm && git pull`), with
`deploy/environments/personal-rehearsal.local.conf` from section 24 (it holds `ACCOUNT_ID` and `DOMAIN_NAME`; check
with `ls deploy/environments/personal-rehearsal.local.conf`). Every command runs from the clone's top folder. Two
profiles: `bmu-personal`, the account's administrator, and `bmu-rehearsal-deploy`, the deployer. `./bmu aws` picks
the right one for each command (`ADMIN_PROFILE` and `AWS_PROFILE` in `personal-rehearsal.conf`).

**Terraform's output.** Steps 1 and 9 run Terraform, so their commands pipe it through `tfsummary` (the team's tool,
`_team/tools/tfsummary` in rtl-team-notes, on your `PATH`). `tfsummary` shortens the plan to one line per resource
and masks account numbers, addresses and secrets. Terraform's "Enter a value:" prompt still shows, so you review
the plan and type `yes` as usual. `tee` saves the summary to a file in `/tmp` named for the step, which you can hand
to Claude to read instead of pasting it. `tfsummary` also keeps the whole output, masked, in `~/.cache/tfsummary/` and
prints that file's name at the end. `set -o pipefail` keeps the command's own exit status through the pipe.

Sign in once:

```bash
aws sso login --profile bmu-personal
```

- [x] **1. The deployer role, with the new policy.** As the administrator, make the rehearsal's VPC and deployer
  role:

  ```bash
  set -o pipefail; ./bmu aws rehearsal-vpc --env personal-rehearsal 2>&1 | tfsummary | tee /tmp/bmu-checklist-31-step1.txt
  ```

  Expected: the summary of Terraform's plan lists the VPC, its subnets and NAT gateway, the role
  `rehearsal-devqar-deployer` and its three policies, as in section 24, step 1. Type `yes`. It saves `VPC_ID`,
  `APP_SUBNET_IDS` and `LB_SUBNET_IDS` in the `.local.conf`, and says "The deployer's profile bmu-rehearsal-deploy is
  in ~/.aws/config." (from section 24). The last line is `tfsummary`'s, naming the full log. The summary is in
  `/tmp/bmu-checklist-31-step1.txt`. (If it prints a `[profile bmu-rehearsal-deploy]` section instead, its role ARN
  is masked there: `aws configure get role_arn --profile bmu-rehearsal-deploy` shows what `~/.aws/config` has, and the
  role is `rehearsal-devqar-deployer` in this account.) Check that the policy that was made includes the new
  statement:

  ```bash
  python3 deploy/iam/split-policy.py --check
  ```

  Expected: three parts, the third ending in `KeyAlias, SettingsRead`.
- [x] **2. Switched on, with nothing in SSM yet.** Add the setting to the `.local.conf`, then ask for the status, as
  the deployer:

  ```bash
  echo 'SETTINGS=ssm' >> deploy/environments/personal-rehearsal.local.conf
  ```

  ```bash
  ./bmu aws status --env personal-rehearsal
  ```

  Expected: "'personal-rehearsal' keeps its settings in SSM (SETTINGS=ssm), and account <your account> has none
  under /bmu-devqar/settings/." and, on the next line, "The account's administrator puts them there from
  deploy/environments/personal-rehearsal.conf and deploy/environments/personal-rehearsal.local.conf: ./bmu aws
  settings push --env personal-rehearsal". No `AccessDenied`: the deployer may list the parameters.
- [x] **3. Put them there, as the administrator.**

  ```bash
  ./bmu aws settings push --env personal-rehearsal
  ```

  Expected: "From deploy/environments/personal-rehearsal.conf and deploy/environments/personal-rehearsal.local.conf to
  SSM, account <your account>, /bmu-devqar/settings/:", then one `+` line per setting, among them `ACCOUNT_ID`,
  `ALLOWED_CIDRS`, `SIMULATED_CSPACE=true`, `ENV_LABEL=AWS · personal-rehearsal · simulated CollectionSpace`,
  `FRONT_DOOR=alb`, `DOMAIN_NAME`, `VPC_ID`, `APP_SUBNET_IDS`, `LB_SUBNET_IDS` and `REHEARSAL=true`; none for
  `AWS_PROFILE`, `ADMIN_PROFILE`, `SETTINGS` or `REQUIRE_CLEAN`. Then "Write these to SSM? The next deploy uses them.
  [y/N]". Type `y`. Expected: "Done. ./bmu aws plan --env personal-rehearsal shows what they change." Run the same
  command again. Expected: "SSM already has these settings for 'personal-rehearsal' (account <your account>,
  /bmu-devqar/settings/)." and no question.
- [x] **4. What SSM holds.** As the administrator, list the parameters' names and types (not their values):

  ```bash
  aws ssm get-parameters-by-path --path /bmu-devqar/settings --profile bmu-personal --query 'Parameters[].[Name,Type]' --output text
  ```

  Expected: one line per setting from step 3, each `String` (not `SecureString`: none is a secret).
- [x] **5. The deployer reads them.**

  ```bash
  ./bmu aws status --env personal-rehearsal
  ```

  Expected: "Settings: SSM Parameter Store, /bmu-devqar/settings/ (./bmu aws settings show)", then "Not deployed
  (./bmu aws deploy).", with no `AccessDenied` and no "differ" note.
- [x] **6. The deployer can't write them.** First through `./bmu aws`:

  ```bash
  ./bmu aws allow-my-ip --env personal-rehearsal
  ```

  Expected: "'personal-rehearsal' keeps its settings in SSM. To allow <this computer's address>/32, set
  ALLOWED_CIDRS="…" in deploy/environments/personal-rehearsal.local.conf; the account's administrator then runs
  ./bmu aws settings push --env personal-rehearsal, and the next deploy applies it." (If this computer's address is
  already allowed, it says "<address>/32 is already allowed." instead.) Nothing changes. Then try to write a setting
  directly as the deployer, which the policy must refuse:

  ```bash
  aws ssm put-parameter --profile bmu-rehearsal-deploy --name /bmu-devqar/settings/ENV_LABEL --type String --value test --overwrite
  ```

  Expected: "An error occurred (AccessDeniedException) when calling the PutParameter operation: User: …
  rehearsal-devqar-deployer/… is not authorized to perform: ssm:PutParameter …".
- [x] **7. When the files here disagree.** Give the files another label, then look:

  ```bash
  echo 'ENV_LABEL="AWS · rehearsal · files"' >> deploy/environments/personal-rehearsal.local.conf
  ```

  ```bash
  ./bmu aws settings show --env personal-rehearsal
  ```

  Expected: every setting from step 3, and "ENV_LABEL=AWS · personal-rehearsal · simulated CollectionSpace   (the
  files here: AWS · rehearsal · files)". Then `./bmu aws status --env personal-rehearsal` starts with "Note: the
  files on this computer differ from SSM in ENV_LABEL; SSM's are used (./bmu aws settings show)." Take the line out
  again:

  ```bash
  sed -i '' '/^ENV_LABEL=/d' deploy/environments/personal-rehearsal.local.conf
  ```

- [x] **8. Delete refuses while something is deployed.** The rehearsal's VPC still is:

  ```bash
  ./bmu aws settings delete --env personal-rehearsal
  ```

  Expected: "'personal-rehearsal' is still deployed (bmu/devqar/rehearsal.tfstate): destroy it first (./bmu aws
  destroy, then rehearsal-vpc destroy for a rehearsal)." Nothing is deleted. (Since the deploy pipeline, the message
  also names `pipeline destroy`: "… destroy it first (./bmu aws destroy, pipeline destroy, then rehearsal-vpc destroy
  for a rehearsal).")
- [x] **9. Clean up.** Delete the VPC and the deployer role (Terraform asks; type `yes`). With `SETTINGS=ssm` it also
  removes `VPC_ID`, `APP_SUBNET_IDS` and `LB_SUBNET_IDS` from SSM:

  ```bash
  set -o pipefail; ./bmu aws rehearsal-vpc destroy --env personal-rehearsal 2>&1 | tfsummary | tee /tmp/bmu-checklist-31-step9.txt
  ```

  Expected: "This deletes the rehearsal's VPC, NAT gateway and deployer role in account <masked>. Terraform asks
  first.", the summary of what Terraform destroys, and after `yes`, "Done. The [profile bmu-rehearsal-deploy] section
  in ~/.aws/config can go too." (keep it for the next rehearsal). The summary is in
  `/tmp/bmu-checklist-31-step9.txt`.

  Then delete the settings (type `personal-rehearsal` when asked). Expected: "This deletes <n> settings of
  'personal-rehearsal' in SSM, …", "The files on this computer stay.", then "Done.":

  ```bash
  ./bmu aws settings delete --env personal-rehearsal
  ```

  Last, switch the environment back to its files, and check the setting is gone (expected: `0`):

  ```bash
  sed -i '' '/^SETTINGS=ssm$/d' deploy/environments/personal-rehearsal.local.conf && grep -c '^SETTINGS=' deploy/environments/personal-rehearsal.local.conf
  ```

**Result (13 November 2026): steps 1 to 9 passed** on `personal-rehearsal`. The deployer read the settings and was
refused `ssm:PutParameter` by IAM. Step 9 found one bug: once `rehearsal-vpc destroy` had removed `VPC_ID`,
`settings delete` stopped at the check that a rehearsal has its VPC, so a rehearsal's settings could never be
deleted. The `settings` commands are now exempt from that check and the load balancer's, as `rehearsal-vpc` is
(commit "aws.sh: settings commands don't need a rehearsal's VPC", with a test); with it, the delete passed.
Everything the section made is gone again.

## 32. The deploy pipeline, proven on personal-rehearsal (14 November 2026; about 3 hours, in the personal account)

Branch `feature/deploy-pipeline`, the pipeline's third pull request; doing this section is the fourth (design:
Deploys, BP12). The deploy pipeline is the only way an environment with UC Berkeley data is to be deployed: someone
starts the Deploy workflow in GitHub, it plans in AWS CodeBuild in the environment's own account, a reviewer reads the
plan there and approves it in GitHub, and the apply applies exactly that plan (`deploy/README.md`, The deploy
pipeline). This section proves it end to end on `personal-rehearsal`, in the personal account, with the simulated
CollectionSpace: no museum data. The build's role has only the deployer policy, so the proof also checks that policy
again. Afterwards everything is deleted, the GitHub environments too. Note here anything that doesn't match, above
all any `AccessDenied` in a build's log: the action, the resource, and the fix.

**Before you start.**

- This pull request is merged: GitHub runs a workflow started by hand only from `main`. In your BMU clone, on `main`,
  pulled (`git switch main && git pull`). Every command runs from the clone's top folder.
- `deploy/environments/personal-rehearsal.local.conf` from section 24, with `ACCOUNT_ID` and `DOMAIN_NAME`, and
  without `SETTINGS=ssm` (section 31 took it out).
- Two AWS profiles: `bmu-personal`, the account's administrator, and `bmu-rehearsal-deploy`, the deployer.
  `./bmu aws` picks the right one for each command. Sign in once: `aws sso login --profile bmu-personal`.
- `gh` signed in as an administrator of the repository (`gh auth status`): `./bmu aws pipeline` reads the GitHub
  environments' rules and the repository's OIDC settings through it, and can set the environments' secrets.
- The AWS console, signed in to the personal account as the administrator: the plans are read there. Sign in through
  the AWS access portal (the `…awsapps.com/start` page `aws sso login` opens), the account, then AdministratorAccess ›
  Management console; a link to a build opens the IAM user sign-in page otherwise. Or read the latest plan build's
  log from the terminal, shortened, to hand to Claude:

  ```bash
  aws logs tail /pipeline/bmu-personal-rehearsal --log-stream-name-prefix plan --since 15m --profile bmu-personal --region us-west-2 | tfsummary | tee /tmp/bmu-checklist-32-plan.txt
  ```

- The Terraform steps pipe their output through `tfsummary` and save it in `/tmp` (as in section 31), to hand to
  Claude. When Terraform asks "Enter a value:", the short view may stop at the plan without showing the question:
  if the output stops there, Terraform is waiting; type `yes`. The full log in `~/.cache/tfsummary/` has everything.
- It costs a few dollars: the NAT gateway, the load balancer and the services, for the hours they exist.

- [x] **1. The GitHub environments, with their rules.** The pipeline's roles trust them, so they come first. In the
  repository's Settings › Environments, make two:
  - `personal-rehearsal-plan`: Deployment branches and tags › Selected branches and tags › add the branch `main`.
    No reviewers.
  - `personal-rehearsal`: the same `main` rule, and Required reviewers › yourself. Leave "Prevent self-review"
    unchecked: you'll start the runs and approve them (allowed here because the environment uses the simulated
    CollectionSpace; for `ucb-qa` only with `ALLOW_SELF_REVIEW=true` in its committed `.conf`).

  Check:

  ```bash
  gh api repos/ets-berkeley-edu/cspace-bulk-media-uploader/environments --jq '.environments[].name'
  ```

  Expected: both names (and any others the repository has).
- [x] **2. The rehearsal's VPC and deployer role**, as the administrator, as in section 31, step 1:

  ```bash
  set -o pipefail; ./bmu aws rehearsal-vpc --env personal-rehearsal 2>&1 | tfsummary | tee /tmp/bmu-checklist-32-step2.txt
  ```

  Expected: the VPC, its subnets and NAT gateway, the role `rehearsal-devqar-deployer` and its three policies are
  created (type `yes`); it saves `VPC_ID`, `APP_SUBNET_IDS` and `LB_SUBNET_IDS` in the `.local.conf`.
- [x] **3. The settings in SSM**, as in section 31, steps 2 and 3:

  ```bash
  echo 'SETTINGS=ssm' >> deploy/environments/personal-rehearsal.local.conf
  ```

  ```bash
  ./bmu aws settings push --env personal-rehearsal
  ```

  Expected: the `+` lines, among them `SIMULATED_CSPACE=true`, `FRONT_DOOR=alb`, `DOMAIN_NAME`, `VPC_ID` and
  `REHEARSAL=true`; type `y`; "Done. …".
- [x] **4. The pipeline's AWS side**, as the administrator:

  ```bash
  set -o pipefail; ./bmu aws pipeline --env personal-rehearsal 2>&1 | tfsummary | tee /tmp/bmu-checklist-32-step4.txt
  ```

  Expected, in order: "note: self-review is allowed (an environment with the simulated CollectionSpace)"; "The roles
  trust GitHub's tokens for repo:ets-berkeley-edu@…/cspace-bulk-media-uploader@…:environment:personal-rehearsal-plan
  and :personal-rehearsal."; then "GitHub's OIDC provider: the account's own (this pipeline doesn't make another)." if
  the account already has one (CI's ECR Public role made one, section 22), or "… this pipeline makes (or keeps) it."
  if not. Terraform's plan creates the roles `pipeline-bmu-personal-rehearsal-plan`, `-apply` and `-build`, the build
  role's three policies `pipeline-bmu-personal-rehearsal-build-1` to `-3` and its inline `pipeline` and
  `simulator-dns` policies, two CodeBuild projects, the log group `/pipeline/bmu-personal-rehearsal`, the bucket of
  plans with its settings, and the OIDC provider only in the second case. Nothing named `bmu-…`. Type `yes`. Then
  "Set them now with gh, signed in as you? Type y or n:": type `y`. It sets the secret `AWS_ROLE_ARN` and the variable
  `AWS_REGION` on both GitHub environments. It ends with "Next: Actions › Deploy › Run workflow, from main, with the
  environment personal-rehearsal. …". Check:

  ```bash
  gh secret list --repo ets-berkeley-edu/cspace-bulk-media-uploader --env personal-rehearsal
  ```

  Expected: `AWS_ROLE_ARN`. (The same with `--env personal-rehearsal-plan`.)
- [x] **5. The first run: the image repositories and the certificate.** In GitHub: Actions › Deploy › Run workflow,
  "Use workflow from" `main`, environment `personal-rehearsal`, Run workflow. Expected: the plan job's summary shows
  "Image repositories and certificate | N to add, 0 to change, 0 to destroy", "The BMU | not planned this run", and
  "Only the image repositories and certificate change this time: approve, then run the deploy again for the rest.",
  with a link to the build in the AWS console. Open it (signed in as the administrator) and read the plan in the log:
  the two image repositories, their lifecycle policies, and the certificate for `DOMAIN_NAME`. Nothing in the job's
  log shows the account number or the plan. Then the apply job waits: Review deployments › `personal-rehearsal` ›
  Approve and deploy. Expected: its summary says "The image repositories and certificate are applied: run the deploy
  again for the rest."
- [x] **6. The certificate.** Run the workflow again. If the certificate isn't issued yet, the summary says "The
  certificate waits for its DNS validation record, which is in the build log." and there's nothing to approve: read
  the record (a CNAME, its name and value) in the build's log, add it in Route 53 if it isn't there already from
  section 24 (the same name gets the same record), and wait until it's issued:

  ```bash
  aws acm list-certificates --profile bmu-personal --region us-west-2 --query 'CertificateSummaryList[].[DomainName,Status]' --output text
  ```

  Expected: your `DOMAIN_NAME`, `ISSUED`. (If the record from section 24 is still in Route 53, the certificate may be
  issued before this run, which then goes straight to step 7.)
- [x] **7. The BMU.** Run the workflow again. Expected: the plan build builds and pushes both images, tagged with the
  commit's first 12 characters (about 10 minutes the first time), then the summary shows "The BMU | N to add, 0 to
  change, 0 to destroy" and "Read the plan in the build log, then approve the deploy if it is what you expect." In
  the build's log: no CloudFront, no VPC or subnets of its own, the gateway endpoints, the internet-facing load
  balancer, the WAF and the simulator. Approve. The apply build takes 5 to 10 minutes. Expected: "Applied.", and at
  the end of the apply build's log "AWS · personal-rehearsal · simulated CollectionSpace is deployed at commit …",
  "DNS: <DOMAIN_NAME> must point at the load balancer …" and "Next: ./bmu aws sim-secrets --env personal-rehearsal".
  Any `AccessDenied` in either build: note it here (the build's role has only the deployer policy).
- [x] **8. The name's DNS record.** In Route 53, point `DOMAIN_NAME` at the load balancer the log named (a CNAME), as
  in section 24, step 4.
- [x] **9. The simulator's read-only account**, which a deploy from a laptop sets itself and the build can't:

  ```bash
  ./bmu aws sim-secrets --env personal-rehearsal
  ```

  Expected: "The read-only account for interns' checks is the simulator's bmureader." and "Done: the simulator's
  read-only account is set (nothing is shown)."
- [x] **10. The app.** `./bmu aws status --env personal-rehearsal`. Expected: "Deployed by: its pipeline (Actions ›
  Deploy); ./bmu aws deploy here is break-glass", the image tag is the commit's first 12 characters, web and worker
  "running 1 of 1". Then from this computer, `https://<DOMAIN_NAME>`: sign in as `admin`, make a job with a file,
  submit it (it runs at once), see it finish; sign in as `intern` and open a draft.

  The load balancer admits only `ALLOWED_CIDRS`. If this computer's address (`curl -s https://checkip.amazonaws.com`)
  isn't among them, `allow-my-ip` isn't the way in a pipeline environment: add it to `ALLOWED_CIDRS` in the
  `.local.conf`, `./bmu aws settings push --env personal-rehearsal`, and run the workflow. Expected plan: 1 to add (the
  load balancer's rule for the address), 1 to change (the staging bucket's policy), 0 to destroy; approve it. To see
  the worker run the job, read its log once (`./bmu aws logs worker` follows the log and never ends):

  ```bash
  aws logs tail /bmu/devqar/worker --since 1h --profile bmu-personal --region us-west-2 | tail -30
  ```
- [x] **11. A run with no changes.** Run the workflow again. Expected: the plan job's summary says "No changes: the
  environment matches this commit. Nothing to approve.", and the apply job is skipped.
- [x] **12. Pause and resume through the pipeline.**

  ```bash
  ./bmu aws pause --env personal-rehearsal
  ```

  Expected: "Saved RUNNING=false in SSM (/bmu-devqar/settings/RUNNING), as bmu-personal." and "The pipeline applies
  it: Actions › Deploy › Run workflow, from main, with the environment personal-rehearsal." Nothing changes yet. Run
  the workflow: the plan is 0 to add, 3 to change, 0 to destroy (`desired_count` of web, worker and fakecspace, and
  the output `running` from true to false). Approve it, and once applied `./bmu aws status
  --env personal-rehearsal` shows "RUNNING=false in SSM: …" and all three "running 0 of 0" (ECS takes a minute to
  stop the tasks; ask again if they're still running). Then `./bmu aws resume --env personal-rehearsal` ("Saved
  RUNNING=true …"), run the workflow (the reverse plan), approve: all three running 1 of 1 again.
- [x] **13. Break-glass.** First, refused:

  ```bash
  ./bmu aws deploy --env personal-rehearsal
  ```

  Expected: "'personal-rehearsal' has a deploy pipeline (pipeline-bmu-personal-rehearsal-…): it deploys it (Actions ›
  Deploy, from main)." and "Type 'break glass' to go ahead:". Type `no`: "Stopped; nothing was deployed." Then the same
  command again, typing `break glass`: an ordinary deploy from this computer, as the deployer (Terraform asks; type
  `yes`), with an image tagged with the commit and the time. Its plan is 3 to add, 3 to change, 3 to destroy: the
  three task definitions are replaced (a new image), and the services change in place to use them. Then run the
  workflow: the reverse plan (back to the commit's image); approve it. That run is the check that the environment
  matches `main` again: `status` shows the image tagged with the commit's first 12 characters.
- [x] **14. Clean up, in this order.** Delete the environment (type `personal-rehearsal` when asked):

  ```bash
  ./bmu aws destroy --env personal-rehearsal
  ```

  Expected at the end: "Its deploy pipeline stays: the account's administrator deletes it with ./bmu aws pipeline
  destroy --env personal-rehearsal." Delete the name's CNAME in Route 53 (keep the certificate's validation record
  for next time, if you like). Then the pipeline, as the administrator (Terraform asks; type `yes`):

  ```bash
  set -o pipefail; ./bmu aws pipeline destroy --env personal-rehearsal 2>&1 | tfsummary | tee /tmp/bmu-checklist-32-step14.txt
  ```

  Expected: "This deletes the deploy pipeline of 'personal-rehearsal' …"; if this pipeline made GitHub's OIDC provider
  (step 4), it says so and asks you to answer no if anything else in the account uses it. Terraform's plan: 22 to
  destroy, all named `pipeline-bmu-personal-rehearsal-…` (and the OIDC provider only if this pipeline made it). Then
  "Done. Delete the GitHub environments personal-rehearsal-plan and personal-rehearsal too." Then the VPC and the
  deployer role (22 to destroy; it ends with "The [profile bmu-rehearsal-deploy] section in ~/.aws/config can go
  too.", which you may keep for next time), the settings (type `personal-rehearsal`; they are under
  `/bmu-devqar/settings/`), and back to the files:

  ```bash
  set -o pipefail; ./bmu aws rehearsal-vpc destroy --env personal-rehearsal 2>&1 | tfsummary | tee /tmp/bmu-checklist-32-step14-vpc.txt
  ```

  ```bash
  ./bmu aws settings delete --env personal-rehearsal
  ```

  ```bash
  sed -i '' '/^SETTINGS=ssm$/d' deploy/environments/personal-rehearsal.local.conf && grep -c '^SETTINGS=' deploy/environments/personal-rehearsal.local.conf
  ```

  Expected: `0`. Last, the GitHub environments:

  ```bash
  gh api -X DELETE repos/ets-berkeley-edu/cspace-bulk-media-uploader/environments/personal-rehearsal-plan
  ```

  ```bash
  gh api -X DELETE repos/ets-berkeley-edu/cspace-bulk-media-uploader/environments/personal-rehearsal
  ```

**Result (14 to 16 November 2026): steps 1 to 14 passed** on `personal-rehearsal`, at `main`'s commit 6ec8f8b, with
no `AccessDenied` in any build: the build's role, with only the deployer policy, built and pushed both images,
planned and applied everything. Step 4 found one bug: `./bmu aws pipeline` stopped at its first check, because
`terraform state list` fails with "No state file was found!" before a root's first apply, and any failure there was
taken for a state that can't be read. That message now means the root holds nothing (commit "aws.sh: a root never
applied has no state yet, and holds no OIDC provider", with tests); with it, the pipeline was made with 22 resources,
using the account's own GitHub OIDC provider. The runs:

- Step 5, run 43635719960: the image repositories and certificate, approved and applied. The job's public log shows
  neither the account number nor the plan.
- Steps 6 and 7, run 43636238654: the certificate was already issued (section 24's validation record), so the run
  went straight to the BMU: both images tagged `6ec8f8b56124`, 66 to add, approved, applied.
- Steps 8 to 10: the name's CNAME, `sim-secrets`, and the app. An admin's job ran against the simulator (Media,
  files and Relations created), and an intern's draft used the read-only account. This computer's address was added
  to `ALLOWED_CIDRS` through `settings push` and a run (1 to add, 1 to change), as step 10 now says.
- Step 11, run 43646436303: no changes; the apply job was skipped and never waited for review.
- Step 12: pause, run 43922732684 (3 to change), all three services 0 of 0; resume, run 43926533807, all three 1 of 1.
- Step 13: "no" stopped the deploy; the break-glass deploy (3 to add, 3 to change, 3 to destroy: the task definitions
  replaced) applied; run 43931610848 put the commit's image back.
- Step 14: the environment's destroy (73 in all, with the certificate and image repositories), the pipeline's (22,
  leaving the account's OIDC provider) and the VPC's (22), the 12 settings, `SETTINGS=ssm`, and both GitHub
  environments. Everything the section made is gone again.

The expected text of steps 10, 12, 13 and 14 now gives the counts the runs showed, and "Before you start" says how to
read a plan build's log from the terminal and that tfsummary's short view can hide Terraform's question.

## 33. ucb-qa onto its deploy pipeline (16 November 2026; about 2 hours, with an Operations administrator for step 5)

Branch `feature/ucb-qa-pipeline`, the deploy pipeline's fifth pull request (design: Deploys, BP13). From now on
`ucb-qa`, which holds PAHMA QA's data in UC Berkeley's account, is deployed by its pipeline, as `personal-rehearsal`
was in section 32, and a deploy from a laptop is break-glass. `ucb-qa.conf` now has `SETTINGS=ssm` and
`ALLOW_SELF_REVIEW=true`. This section moves it: its settings into SSM, its pipeline, and a first run that should
change only what a new image changes. Nothing is destroyed, and the BMU's data stays. Note here anything that doesn't
match, above all any `AccessDenied`: the action, the resource, and the fix.

**Before you start.**

- Operations has made the changes in the design's "The deploy pipeline's asks" (the Jira ticket): `rtl-BmuQaDeployer`
  has the deployer policy's new parts 1 and 3 (with `SettingsRead`), the role `rtl-BmuQaSettings` exists with
  `deploy/iam/bmu-qa-settings-policy.json`, and an administrator is booked for step 5. Then this pull request is
  merged (`ucb-qa.conf`'s `SETTINGS=ssm` is on `main`), and nobody deploys `ucb-qa` from a laptop until step 7.
- In your BMU clone, on `main`, pulled and clean (`git switch main && git pull && git status --short` shows
  nothing): `REQUIRE_CLEAN=true` still holds for every command that applies or plans from here. Every command runs from
  the clone's top folder. If your clone is busy on another branch, a second worktree on `main` does as well (`git
  worktree add ../cspace-bulk-media-uploader-main main`), with `ucb-qa.local.conf` and `ucb-qa.url` copied into its
  `deploy/environments/`; the commands then start with `cd` to it.
- `deploy/environments/ucb-qa.local.conf` from section 23 (the account, the VPC and subnets, `DOMAIN_NAME`,
  `ALLOWED_CIDRS`). `settings push` copies it to SSM, so check it's what `ucb-qa` runs now: its `ALLOWED_CIDRS` is the
  list the last deploy applied.
- Your profiles in UC Berkeley's account, all through your IAM Identity Center sign-in: `bmu-qa-deploy`
  (`rtl-BmuQaDeployer`), `bmu-qa-settings` (`rtl-BmuQaSettings`, step 2), and the RTL-Developer permission set, with
  which you read the plans. Sign in once: `aws sso login --sso-session berkeley`.
- `gh` signed in (`gh auth status`), to check the environments and their secrets. The Operations administrator's
  `gh` (step 5) is signed in as an administrator of the repository: `./bmu aws pipeline` reads the GitHub
  environments' rules and the repository's OIDC settings through it, and sets the environments' secrets.
- The Terraform steps pipe their output through `tfsummary` and save it in `/tmp`, to hand to Claude; it masks the
  account number. When Terraform asks "Enter a value:", the short view may stop at the plan without showing the
  question: if the output stops there, Terraform is waiting; type `yes`. The full log is in `~/.cache/tfsummary/`.
- To read a plan build's log from the terminal, shortened, with the RTL-Developer profile (its name is looked up, so
  the account number isn't typed; `rtl-BmuQaDeployer` can't read the build's logs):

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && aws logs tail /pipeline/bmu-ucb-qa --log-stream-name-prefix plan --since 30m --profile "$(aws configure list-profiles | grep '^RTL-Developer-' | head -1)" --region us-west-2 | tfsummary | tee /tmp/bmu-checklist-33-plan.txt
  ```

  Or open the build from the plan job's summary in the AWS console, signed in through the AWS access portal with
  RTL-Developer.

- [x] **1. The GitHub environments, with their rules.** The pipeline's roles trust them, so they come first. In the
  repository's Settings › Environments, make two:
  - `ucb-qa-plan`: Deployment branches and tags › Selected branches and tags › add the branch `main`. No reviewers.
  - `ucb-qa`: the same `main` rule, and Required reviewers › yourself and the team `rtl-ops` (BP8; either may
    approve). Leave "Prevent self-review" unchecked: `ucb-qa.conf` allows it (`ALLOW_SELF_REVIEW=true`). Leave "Allow
    administrators to bypass configured protection rules" as it is.

  Check:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && gh api repos/ets-berkeley-edu/cspace-bulk-media-uploader/environments --jq '.environments[].name'
  ```

  Expected: `ucb-qa` and `ucb-qa-plan` (and any others the repository has).
- [x] **2. The settings role's profile.** Add a profile for `rtl-BmuQaSettings` to `~/.aws/config`, made from
  `bmu-qa-deploy`'s (the same account and sign-in; nothing is printed):

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && arn="$(aws configure get role_arn --profile bmu-qa-deploy)" && src="$(aws configure get source_profile --profile bmu-qa-deploy)" && printf '\n[profile bmu-qa-settings]\nrole_arn = %s\nsource_profile = %s\nregion = us-west-2\nduration_seconds = 3600\n' "${arn%/*}/rtl-BmuQaSettings" "$src" >> ~/.aws/config && echo 'SETTINGS_PROFILE=bmu-qa-settings' >> deploy/environments/ucb-qa.local.conf
  ```

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && aws sts get-caller-identity --profile bmu-qa-settings --query Arn --output text | sed 's/[0-9]\{12\}/<account>/'
  ```

  Expected: `arn:aws:sts::<account>:assumed-role/rtl-BmuQaSettings/…`.
- [x] **3. The settings in SSM**, as the settings role:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws settings push --env ucb-qa
  ```

  Expected: "From deploy/environments/ucb-qa.conf and deploy/environments/ucb-qa.local.conf to SSM, account …,
  /bmu-qa/settings/:", then a `+` line for each setting, among them `CSPACE_TENANTS=pahma=https://pahma.qa.collectionspace.org`,
  `FRONT_DOOR=alb`, `WAF_ENABLED=true`, `PROTECT_DATA=false`, `SIMULATED_CSPACE=false`, `DOMAIN_NAME`, `VPC_ID` and
  `ALLOWED_CIDRS`; none of `AWS_PROFILE`, `SETTINGS_PROFILE`, `SETTINGS`, `REQUIRE_CLEAN` or `ALLOW_SELF_REVIEW`. Read
  them; type `y`; "Done. …". An `AccessDenied` here is `rtl-BmuQaSettings`'s policy.
- [x] **4. The deployer reads them** (Operations' `SettingsRead`), and nothing has changed yet:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws status --env ucb-qa
  ```

  Expected: "Settings: SSM Parameter Store, /bmu-qa/settings/ (./bmu aws settings show)", no "Note: the files on this
  computer differ from SSM", web and worker "running 1 of 1", PAHMA with its read-only account set, and the deployed
  image. Note the image's tag here; its first 12 characters are the commit of the last laptop deploy. Then what a
  deploy of that image would change, which should be nothing:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && set -o pipefail; ./bmu aws plan --env ucb-qa 2>&1 | tfsummary | tee /tmp/bmu-checklist-33-step4.txt
  ```

  Expected: no changes. If there are some, `main`'s Terraform changed since the last laptop deploy; note them here, and
  expect them again in step 7. (`plan` asks nothing, and doesn't ask for the account's number.)
- [x] **5. The pipeline's AWS side, by an Operations administrator.** You have no administrator sign-in in this
  account, so an Operations administrator does this step, once, on their own computer, from their own clone of the
  repository (as for Serena's pipeline): their administrator profile in their `~/.aws/config`, `gh` signed in as an
  administrator of the repository (it reads the environments' rules and sets their secrets), and a
  `deploy/environments/ucb-qa.local.conf` that holds only `ADMIN_PROFILE=<their profile's name>`: the other settings
  come from SSM (step 3). They run, from their clone's top folder:

  ```bash
  set -o pipefail; ./bmu aws pipeline --env ucb-qa 2>&1 | tfsummary | tee /tmp/bmu-checklist-33-step5.txt
  ```

  Expected, in order: "note: self-review is allowed (ALLOW_SELF_REVIEW=true in deploy/environments/ucb-qa.conf; BP8:
  QA and dev only)"; the warning that `ucb-qa` uses a real CollectionSpace (pahma) and "If … is a UC Berkeley account,
  type its number to go ahead:": the administrator types the account's number, which it records as `REAL_DATA_ACCOUNT`
  in SSM (BP7); "The roles trust GitHub's tokens for
  repo:ets-berkeley-edu@…/cspace-bulk-media-uploader@…:environment:ucb-qa-plan and :ucb-qa."; "GitHub's OIDC provider:
  the account's own (this pipeline doesn't make another)." (Serena's pipeline made it; if it says "this pipeline
  makes (or keeps) it" instead, answer `no` at Terraform's question and stop: the account would get a second
  provider's owner). Terraform's plan: 21 to add, 0 to change, 0 to destroy: the roles `pipeline-bmu-ucb-qa-plan`,
  `-apply` and `-build`, the build role's three policies `pipeline-bmu-ucb-qa-build-1` to `-3` and its inline
  `pipeline` policy, two CodeBuild projects, the log group `/pipeline/bmu-ucb-qa` and the bucket of plans with its
  settings. No simulator policy, no OIDC provider, nothing named `bmu-…` or `serena-…`, nothing that changes or
  destroys. Type `yes`. Then "Set them now with gh, signed in as you? Type y or n:": type `y`. It ends with "Next:
  Actions › Deploy › Run workflow, from main, with the environment ucb-qa. …". Your own `ucb-qa.local.conf` doesn't
  change. Check the GitHub side, from your clone:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && gh secret list --repo ets-berkeley-edu/cspace-bulk-media-uploader --env ucb-qa && gh secret list --repo ets-berkeley-edu/cspace-bulk-media-uploader --env ucb-qa-plan
  ```

  Expected: `AWS_ROLE_ARN` for each.
- [x] **6. `sim-secrets` doesn't apply.** `ucb-qa` uses PAHMA QA, whose read-only account (`BMU_Reader`) was set in
  section 23 with `./bmu aws reader-secret` and stays set: nothing to do. (`./bmu aws sim-secrets --env ucb-qa` would
  say "'ucb-qa' uses a real CollectionSpace: its read-only accounts are set with ./bmu aws reader-secret.")
- [x] **7. The first run.** In GitHub: Actions › Deploy › Run workflow, "Use workflow from" `main`, environment
  `ucb-qa`, Run workflow. The plan build builds and pushes the image, tagged with the commit's first 12 characters
  (about 10 minutes), then plans. Expected in the plan job's summary: "Image repositories and certificate | no changes"
  (they exist since section 23), and "The BMU | 2 to add, 2 to change, 2 to destroy", with a link to the build. Read the plan (the command in "Before you start", or the console): the web and worker task
  definitions are replaced (the new image's tag), and the two services change in place to use them; plus exactly what
  step 4's plan showed, if anything. Nothing else: no load balancer, certificate, WAF, bucket, table, key or secret
  changes, nothing destroyed but the two task definitions. If it is anything more, don't approve: note it here (the
  apply job waits; cancel the run). Nothing in the job's public log shows the account number or the plan. Then Review
  deployments › `ucb-qa` › Approve and deploy (your own approval is accepted). The apply build takes 5 to 10 minutes.
  Expected: "Applied.", and at the end of the apply build's log "AWS · UC Berkeley QA · PAHMA QA is deployed at commit
  …" and the DNS line naming the load balancer, which is the one `DOMAIN_NAME` already points at. Any `AccessDenied` in
  either build: note it here (the build's role has only the deployer policy).
- [x] **8. The app.** `./bmu aws status --env ucb-qa`. Expected: "Deployed by: its pipeline (Actions › Deploy); ./bmu
  aws deploy here is break-glass", the image tagged with the commit's first 12 characters, web and worker "running 1
  of 1". Then `https://<DOMAIN_NAME>` (`./bmu open aws` isn't for this environment; `./bmu aws url --env ucb-qa`
  prints it): sign in with your own PAHMA QA account, see the jobs that were there, open a draft, and make a small job
  with one file, submitted to run at once; see it finish (it creates real records in PAHMA QA, as in section 23).
- [x] **9. A run with no changes.** Run the workflow again. Expected: "No changes: the environment matches this
  commit. Nothing to approve.", and the apply job is skipped.
- [x] **10. Pause and resume through the pipeline**, as the settings role. Do it when nobody is using `ucb-qa`:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws pause --env ucb-qa
  ```

  Expected: "Saved RUNNING=false in SSM (/bmu-qa/settings/RUNNING), as bmu-qa-settings." and "The pipeline applies it:
  Actions › Deploy › Run workflow, from main, with the environment ucb-qa." Run the workflow: the plan is 0 to add, 2
  to change, 0 to destroy (`desired_count` of web and worker). Approve; once applied, `./bmu aws status --env ucb-qa`
  shows "RUNNING=false in SSM: …" and both "running 0 of 0" (ECS takes a minute). Then `./bmu aws resume --env
  ucb-qa` ("Saved RUNNING=true …"), run the workflow (the reverse plan), approve: both running 1 of 1 again, and the
  app answers.
- [x] **11. Break-glass is refused unless asked for.** Don't deploy from here; only check it asks:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws deploy --env ucb-qa
  ```

  Expected: "'ucb-qa' has a deploy pipeline (pipeline-bmu-ucb-qa-…): it deploys it (Actions › Deploy, from main)." and
  "Type 'break glass' to go ahead:". Type `no`: "Stopped; nothing was deployed." Nothing was built or applied. (A real
  break-glass deploy, if the pipeline is ever broken when a deploy is urgent, asks for the account's number too, and
  replaces the two task definitions; the next pipeline run puts the commit's image back, as in section 32, step 13.)
- [x] **12. `allow-my-ip` says what to do instead.** `./bmu aws allow-my-ip --env ucb-qa`. Expected, if this
  computer's address is new: "'ucb-qa' keeps its settings in SSM. To allow …, set ALLOWED_CIDRS=… in
  deploy/environments/ucb-qa.local.conf; the account's administrator (or SETTINGS_PROFILE) then runs ./bmu aws settings
  push --env ucb-qa, and the next deploy applies it." (or "… is already allowed."). Nothing changes.

**Result (16 and 17 November 2026): steps 1 to 12 passed** on `ucb-qa`, at `main`'s commit d179e31, with no
`AccessDenied` anywhere. `ucb-qa` is now deployed by its pipeline. Two things differed from the section as first
written, and the steps above now say what was done: Richard chose `rtl-ops` as a second reviewer (step 1), and the
Operations administrator ran step 5 from their own clone, not on Richard's computer. The runs:

- Steps 1 to 4 (16 November): both GitHub environments as step 1 says, with `ucb-qa`'s reviewers Richard and
  `rtl-ops`; the settings role's profile; the settings pushed to SSM; `status` as the deployer read them (no "files
  differ" note), web and worker 1 of 1, the running image the laptop deploy of 8fd4737 (clean); `plan`: no changes.
- Step 5 (17 November, Jira CS-9532): an Operations administrator ran `./bmu aws pipeline --env ucb-qa` from their own
  clone, with only `ADMIN_PROFILE` in their `ucb-qa.local.conf`: 21 added, 0 changed, 0 destroyed; "GitHub's OIDC
  provider: the account's own" (Serena's, reused); `AWS_ROLE_ARN` set on `ucb-qa` and `ucb-qa-plan`. Step 6: nothing to
  do.
- Step 7, Deploy #9 (run 44184884254): the image `d179e3153ebc` built and pushed; "Image repositories and certificate |
  no changes", "The BMU | 2 to add, 2 to change, 2 to destroy": the web and worker task definitions replaced for the
  new image (with them, empty and default fields AWS fills in: `mountPoints`, `systemControls`, `volumesFrom`, the web
  container's `hostPort`, `tags`), the two services changed in place, nothing else. Approved; "Applied."
- Step 8: `status` showed "Deployed by: its pipeline", the image `d179e3153ebc` and 1 of 1 each; in the app, signed in,
  the jobs there, a draft opened, and a one-file job ran to the end in PAHMA QA.
- Step 9, Deploy #10 (run 44190723333): no changes; the apply job was skipped.
- Step 10: `pause` as `bmu-qa-settings`, Deploy #11 (run 44198868948): 0 to add, 2 to change (`desired_count` 1 to
  0), applied; 0 of 0 each, and "RUNNING=false in SSM". `resume`, Deploy #12 (run 44224867759): the reverse plan,
  applied; 1 of 1 each, and the app answered. A first try at `resume` left RUNNING=false in SSM (`status` still said
  so; its output wasn't kept, so the cause isn't known); run again, it said "Saved RUNNING=true …".
- Step 11: `no` at "Type 'break glass' to go ahead:" gave "Stopped; nothing was deployed." at once. Piped through
  `sed` the first time, the question didn't show before the answer was typed, so "break glass" went in and the next
  question, the account's number for UC Berkeley data, stopped it at "no": nothing was built or applied either way.
  Run `deploy` here as the step shows, not piped through another command, which can hold its questions back.
- Step 12: the address was new, and `allow-my-ip` gave the advice in step 12 (`ALLOWED_CIDRS` in the file, `settings
  push`, then the pipeline); nothing changed.

Not tested here: the settings role's `Deny` on `/bmu-qa/settings/REAL_DATA_ACCOUNT` (nothing in this section writes
that setting as that role). Checked separately on 1 December 2026: `aws ssm put-parameter` on it as `rtl-BmuQaSettings`
was refused (`AccessDenied`, an explicit deny), and nothing changed. GitHub's notice on the runs, that `ubuntu-latest` moves to Ubuntu 26, concerns every
workflow, not this one.

## 34. The Selenium tests: Demo tools (16 November 2026; 10 minutes)

Branch `test/bmut-demo-tools`. Tests only: no change to the app. Nine more checks in `bmut/tests/test_demo_tools.py` (`bmut/README.md` lists them), automating most of sections 2e and 2h; those steps are marked above. The file runs last (`conftest.FILE_ORDER`), because Delete all jobs and Reset everything delete every other file's jobs.

Claude ran the new file twice and `./bmu test` once, each on a fresh stack: 77 tests passed (68 before), about 5½ minutes of tests after the stack's start-up.

Still by hand: 2e's slowed browser upload, how a draft shows a renamed language, Copy to the clipboard, dark mode and `./bmu up qa`; 2h's `./bmu up qa`.

One thing the tests showed, not changed here: after Demo tools deletes a person, a draft that uses it doesn't show "no longer exists" in the editor or in Drafts for up to 10 minutes (`rows.LOOKUP_TTL_SECONDS`); Submit checks afresh and refuses the job. Section 2e, step 4 expected it at once. Say whether the editor should check terms afresh when a draft is opened.

- [ ] On the pull request, the `bmut` job passes. Note how long it took.
- [ ] `./bmu test -k test_demo_tools --headed`: watch Reset everything refused while "bmut demo running" runs, then the lists empty after it.

## 35. The Selenium tests: drafts and their addresses (16 November 2026; 10 minutes)

Branch `test/bmut-drafts-and-addresses`. Six more checks in `bmut/tests/test_drafts_and_addresses.py` (`bmut/README.md` lists them), for steps left by hand in sections 2, 2b, 2j and 12; those steps are marked above. Delete selected's "Deleting…" lasts a moment, so that test has Chrome add 3 seconds to each request while it looks.

Claude ran the new file twice and `./bmu test` once, each on a fresh stack: 83 tests passed (77 before).

Still by hand: how long Delete selected takes.

One change to the app, from what the tests showed (decided November 17, 2026): when staff make a draft staff only while an intern is editing it, the intern's next change was refused with "Open this draft for editing first.", which the intern can't do. It now gives the reason: "This draft is for staff only now, so an intern can't edit it and your change wasn't saved. Everything you changed before was saved." The page still becomes read-only (the refusal is still `not_editing`). `backend/tests/test_roles.py` and the bmut test check the wording.

- [ ] On the pull request, the `bmut` job passes.
- [ ] `./bmu test -k test_delete_selected_while_it_works --headed`: watch the three rows dim and read "Deleting…".
- [ ] By hand, as in section 2j, step 6: as `intern` in one browser, open a draft that is open to interns; as `admin` in a private window, make it staff only from Drafts. Back as the intern, change a description: the message reads "This draft is for staff only now, so an intern can't edit it and your change wasn't saved. Everything you changed before was saved.", and the page is read-only.

## 36. Focus without a jump back to the heading (18 November 2026; 10 minutes, on your local stack)

Branch `fix/focus-prevent-scroll`. When a page opens, its heading takes the keyboard half a second later (`loadingComplete`). That `focus()` also scrolled the page, so someone who started scrolling in that half second was jumped back to the top (the cause of the bmut flake fixed in #170). The heading now takes the focus without scrolling (`putFocusNextTick` with `scroll: false` calls `focus({preventScroll: true})`), and the router opens each new page at the top instead. Moving within the editor (`/job` to `/job/<id>` when a draft is first saved) leaves the page where it is, as before. A document's Delete and its Cancel scroll only if the button they focus is out of sight.

- [x] *Automated:* `test_scrolling_as_the_editor_opens_is_kept`. `./bmu up sim`, sign in as `admin`, open a draft with 20 or more documents and, at once, scroll down: the page stays where you scrolled.
- [x] *Partly automated:* `test_a_new_page_opens_at_the_top`, from Drafts to the editor; Job queue to Drafts and the editor to Drafts by hand, as follows. Do every step in the browser's DevTools Console (Cmd-Option-J) and don't touch the page meanwhile: the tabs scroll out of sight with the page, and a scroll of the mouse wheel or trackpad would change the result. The page you go to must be taller than the window, or it can only open at the top: on it, `document.documentElement.scrollHeight - innerHeight` must be more than 0 (add drafts, or make the window shorter, until it is).
  1. `document.getElementById('tab-queue').click()`, then `window.scrollTo(0, document.documentElement.scrollHeight)`, then `scrollY`: more than 0.
  2. `document.getElementById('tab-drafts').click()`, then `scrollY` at once and again 3 seconds later: `0` both times.
  3. With a draft open in the editor: `document.getElementById('tab-job').click()`, scroll it to the bottom as in 1, then step 2 again: `0` both times.
  Don't use the address bar or reload instead: a page loaded afresh always opens at the top, so that proves nothing.
- [x] *Partly automated:* `test_each_page_puts_the_focus_on_its_heading` checks that each tab's heading gets the focus and names the page; what VoiceOver says by hand. With VoiceOver on (Cmd-F5), open each tab: VoiceOver reads the page's heading ("Drafts", "Job queue", "Finished jobs", "Create / edit job"). Close DevTools first, and click each tab with the mouse: VoiceOver may read the tab first, then, about half a second later, "<page>, heading level 1" ("Create slash edit job" for the editor). Its caption panel shows what it says.
- [x] *Automated:* `test_delete_brings_its_confirmation_into_sight`. In the editor, scroll so that a document's row is the last one in sight and press its Delete with the keyboard: the confirmation scrolls into sight with Cancel focused. Press Cancel: the focus is back on Delete, and the page moves only if Delete was out of sight.

Result (18 November 2026, `./bmu up sim` from `test/bmut-focus-scroll`, which has PR 171, in Chrome): every step passes. The four bmut tests passed on PR 174's CI. By hand, with nothing touching the page: Job queue scrolled to 70, then Drafts opened at 0 and was still at 0 three seconds later (it could have scrolled to 125); the editor scrolled to 1855, then Drafts opened at 0 and stayed there (125 possible). VoiceOver read "<page>, heading level 1" for each of the four tabs. A first try, clicking the tabs and scrolling on the page, once seemed to leave Drafts at its bottom; repeated from the Console without touching the page it opened at the top every time, and a headless Chrome on the same stack agreed.

## 37. npm audit and pip-audit fail a pull request only for what it changes (18 November 2026; 20 minutes, on GitHub)

Branch `ci/npm-audit-changed-packages`. `npm audit` asks GitHub's live advisory database, so a new advisory, an allowlist entry's review date passing or an advisory withdrawn failed every open pull request at once (Security runs on 31 October, 8, 17 and 18 November 2026; on the 18th GitHub withdrew GHSA-fc5q-39xc-vjpf a day after it was allowlisted). On a pull request, security.yml's `npm-audit` job now runs `node scripts/audit.js --changed-since HEAD^1`: it fails on an unlisted advisory only in a package whose versions the pull request changes in `frontend/package-lock.json` (added, removed or moved to another version), and on an allowlist entry the pull request adds or changes; the rest are `::warning::` lines and in the job's summary. A push to `main` and the weekly `audit.yml` run check everything, as before. The job still runs on every pull request and push. `frontend/scripts/audit.test.js` covers the lockfile comparison and the new rules; Claude also ran the script against the withdrawn picomatch entry: with `--changed-since` the check passed with one warning, without it it failed, as `main` did.

`pip-audit` (ci.yml's `dependencies` job) had the same problem with newly published vulnerabilities; it had no allowlist then (since 22 December 2026 it has one, `backend/audit-allowlist.json`, with the same rules as npm's). It now runs through `backend/pip_audit_check.py`, which runs pip-audit over the four requirements files as before (two runs) and, with `--changed-since HEAD^1`, fails a pull request only on a vulnerability in a package whose pinned versions it changes (added, removed or moved to another version), or when pip-audit itself fails; the rest are warnings. Pushes to `main` and `audit.yml` run it in full. `backend/tests/test_pip_audit_check.py` covers it; Claude also ran it against PyPI's data, strictly and with `--changed-since HEAD~40`: no known vulnerabilities, and the names it compares are exactly those pip-audit reports.

- [x] On this pull request, the `dependencies` job runs the step "No known vulnerabilities in the pinned Python packages the pull request changes", says "Compared with HEAD^1: 0 pinned package(s) changed." and passes.
- [x] After the merge, the push to `main` runs "No known vulnerabilities in the pinned Python packages" and passes; so does the next Monday's `audit.yml` (or start it by hand from the Actions tab).
- [x] On this pull request, the `npm-audit` job runs the step "npm audit, failing only for what the pull request changes", says "Compared with HEAD^1: 0 package(s) changed in package-lock.json." and passes.
- [x] On a scratch branch (not merged), add an allowlist entry for a made-up advisory (`"id": "GHSA-zzzz-zzzz-zzzz"`, a reason, a `review_by` a month out) and open a draft pull request: `npm-audit` fails with "GHSA-zzzz-zzzz-zzzz is no longer reported: remove it", because the pull request added the entry. Close it without merging and delete the branch.
- [x] After the merge, the push to `main` runs the step "npm audit, every advisory" and passes.
- [ ] The next time an advisory is published, passes its review date or is withdrawn without a change here (npm or Python): open pull requests that don't touch the package or the entry show a warning in the job's summary and pass; `main`'s next push and the Monday `audit.yml` run fail until it is fixed (a new pin, or the allowlist).

Result (18 November 2026, from the GitHub Actions logs): five checks pass; the last waits for an advisory to change. PR 173's `dependencies` job said "Compared with HEAD^1: 0 pinned package(s) changed." and "pip-audit: no known vulnerabilities."; its `npm-audit` job (and PR 172's) said "Compared with HEAD^1: 0 package(s) changed in package-lock.json." and "npm audit: nothing but the allowed advisories.", with the full steps skipped. The push of the merge (`82a966c`) to `main` skipped the pull-request steps and passed the full ones, and so did `audit.yml`, started by hand on `82a966c`; every push to `main` since has passed. The scratch pull request (PR 179, closed without merging) failed `npm-audit` with "audit-allowlist.json: GHSA-zzzz-zzzz-zzzz is no longer reported: remove it", with 0 packages changed.

## 38. The Selenium tests: focus without a jump back (18 November 2026; 5 minutes)

Branch `test/bmut-focus-scroll`. Tests only: no change to the app. Four more checks in `bmut/tests/test_focus_and_scroll.py` (`bmut/README.md` lists them), for section 36; its steps are marked. The first scrolls the editor from a script in the page, because the heading takes the focus half a second after the editor opens and a Selenium round trip can take longer; it fails if it scrolled too late to test anything. `EditorPage.expand`'s docstring no longer blames the heading's focus for moving the page; its second click stays, as a guard.

Claude ran the new file twice and `./bmu test` once, each on a fresh stack: 87 tests passed (83 before). Each new test was also run with the change it checks undone in the stack's frontend (plain `focus()`, no `scrollBehavior`, Delete and Cancel back to `scroll: false`), and failed.

The first test's first version failed on CI and was unreliable: it scrolled to the very bottom, so the editor getting a line shorter as it settled pulled the page up 28 pixels, and it didn't wait for Drafts' own focus, whose timer could focus the editor's heading before the scroll (a heading that already has the focus never scrolls), so with the fix undone it failed only one run in three. It now scrolls to 400 pixels above the bottom, allows the page to settle by up to 100 pixels, waits for Drafts' focus, and fails if the heading already had the focus when it scrolled; with the fix undone it failed five runs out of five, and passed three out of three with it.

Still by hand: what VoiceOver says; Job queue to Drafts and the editor to Drafts opening at the top (both done 18 November 2026: section 36).

- [x] On the pull request, the `bmut` job passes.

## 39. The Selenium tests: the rest of roles (18 November 2026; 10 minutes)

Branch `test/bmut-roles-rest`. Tests only: no change to the app. Six more checks in `bmut/tests/test_roles_more.py` (`bmut/README.md` lists them), for steps left by hand in sections 2i, 2k and 12: Demo tools' Sign in as box (its list of users, a refused account leaving you signed in as you were, and a user who is let in); an intern's Creator search, Language list and date preview through the read-only account; staff submitting an intern's draft, which runs under `admin`; an intern's Delete off in a fix; and, as `limited`, the bulk panel's Group list. `test_accounts_without_the_role_or_the_permissions_are_refused` (`test_sign_in.py`) now checks the refusal's wording for `newstaff` and `reader`, and refuses `bmureader` too. Three steps already automated elsewhere are marked as well (section 2i: Finished jobs as `intern`, and `limited`).

Claude ran the new file and `./bmu test` on a fresh stack, on top of `main` of 18 November: 93 tests passed (87 before).

Still by hand: section 2k's log line ("reader: intern made 3 lookups"), which is in the web app's log, not on the page.

- [ ] On the pull request, the `bmut` job passes.
- [ ] `./bmu test -k test_sign_in_as --headed`: watch the reader and newstaff buttons show their refusals, and the intern button reload the app as `intern`.

## 40. SSM is the settings' one copy: settings set and pull, on ucb-qa (not run: replaced by section 41, 22 November 2026)

Not run, and it can't be now: `ucb-qa` moved to the settings document (section 41) before this was done, so its
settings are no longer one parameter each. Section 41 checked show, pull and set against `ucb-qa`'s document. Step 3
below (a push refused once SSM has the settings) was checked only in CI
(`backend/tests/test_aws_script.py`). Kept as written, for the record.

Branch `deploy/settings-pull-set`. Operations may now change a setting of `ucb-qa` in SSM Parameter Store (in the AWS
console) without telling anyone: `./bmu aws settings push` no longer copies a whole `.local.conf` into SSM once SSM has
the environment's settings, so an out-of-date copy can't undo their change. Instead, `./bmu aws settings set` changes
one setting, and `./bmu aws settings pull` brings your `.local.conf` up to date with SSM. CI checks them against a
stand-in AWS (`backend/tests/test_aws_script.py`); this checks them against `ucb-qa`'s real SSM. Nothing here deploys
anything: a setting changes the environment only at the next pipeline run, and the last step puts the one you change
back.

Run the commands from a checkout of the branch that has your `deploy/environments/ucb-qa.local.conf` (it isn't
committed). Sign in first, through your IAM Identity Center session:

```bash
cd <your clone> && git switch deploy/settings-pull-set && git pull && aws sso login --sso-session <your session>
```

- [ ] **1. Show the settings, as the deployer.**

  ```bash
  cd <your clone> && ./bmu aws settings show --env ucb-qa
  ```

  Expected: `'ucb-qa' in SSM, account …, /bmu-qa/settings/:` and one line per setting. Note `ENV_LABEL`'s value: step 5
  puts it back. If any line ends `(the files here: …)`, the last line says `To bring the files here up to date: ./bmu
  aws settings pull --env ucb-qa`; run step 4 first, then come back.
- [ ] **2. Change a setting as Operations would,** straight in SSM, as `SETTINGS_PROFILE` (the profile named in your
  `ucb-qa.local.conf`). Either in the AWS console (Systems Manager › Parameter Store › `/bmu-qa/settings/ENV_LABEL` ›
  Edit, adding ` (test)` at the end), or:

  ```bash
  cd <your clone> && aws ssm put-parameter --name /bmu-qa/settings/ENV_LABEL --type String --overwrite --value "AWS · UC Berkeley QA · PAHMA QA (test)" --profile <your SETTINGS_PROFILE> --region us-west-2
  ```

  Expected: `{"Version": …, "Tier": "Standard"}`.
- [ ] **3. A push from your files is refused.**

  ```bash
  cd <your clone> && ./bmu aws settings push --env ucb-qa
  ```

  Expected: `SSM already has the settings of 'ucb-qa' …`, naming `./bmu aws settings set --env ucb-qa SETTING VALUE`
  and `./bmu aws settings pull --env ucb-qa`. Nothing is changed (`settings show` still has the ` (test)` label).
- [ ] **4. Pull brings your file up to date.**

  ```bash
  cd <your clone> && ./bmu aws settings pull --env ucb-qa && ./bmu aws settings pull --env ucb-qa
  ```

  Expected: the first lists `  ENV_LABEL=AWS · UC Berkeley QA · PAHMA QA (test)   (was …)` and `Updated 1 setting(s)
  in …/ucb-qa.local.conf from SSM`; the second says `The files here already match SSM (/bmu-qa/settings/).`
  `ucb-qa.local.conf` now has the line `ENV_LABEL="AWS · UC Berkeley QA · PAHMA QA (test)"`, and your profile lines are
  unchanged.
- [ ] **5. Set puts it back, and changes only that setting.** Use the value you noted in step 1:

  ```bash
  cd <your clone> && ./bmu aws settings set --env ucb-qa ENV_LABEL "<the value from step 1>"
  ```

  Expected: `  ~ ENV_LABEL=<the value from step 1> (was AWS · UC Berkeley QA · PAHMA QA (test))` and `Write this to SSM?
  The next deploy uses it. [y/N]`; answer `y`. Then `Done.` Run step 1 again: the same settings as at first, and no
  line ends `(the files here: …)`.

## 41. The settings as one document, on ucb-qa (done 22 November 2026; 30 minutes, with Operations for step 3)

Merged in #185. Operations mostly edit the settings' values and wanted to see and change them in one place, so
`ucb-qa`'s settings move from about 20 SSM parameters into one, the settings document
`/bmu-qa/settings/all`: one `NAME="value"` line per setting, with comments, edited in the AWS console. `RUNNING` and
`REAL_DATA_ACCOUNT` stay parameters of their own. CI checks it against a stand-in AWS (`backend/tests/test_aws_script.py`);
this moves `ucb-qa` itself and checks the whole round: an edit in the console, `show` and `pull`, a mistake caught
before Terraform, `set`, and a pipeline run reading the document. No IAM policy changes: the document's name is under
`settings/*`, which the deployer, the settings role and the build already read (and the settings role writes).

Run the commands from a checkout of `main` that has your `deploy/environments/ucb-qa.local.conf`, which names
`SETTINGS_PROFILE`. Sign in first:

```bash
cd <your clone> && git switch main && git pull origin main && aws sso login --sso-session <your session>
```

- [x] **0. The old layout still deploys.** Before moving anything: GitHub › Actions › Deploy › Run workflow, from
  `main`, with `ucb-qa`. Expected: the plan build reads the settings one parameter each, as before, and plans no
  changes from the settings (an image change only if `main` moved). (It planned only the image moving to `main`'s
  commit; approved and applied.)
- [x] **1. Before: one parameter per setting.**

  ```bash
  cd <your clone> && ./bmu aws settings show --env ucb-qa
  ```

  Expected: `'ucb-qa' in SSM, account …, one parameter per setting under /bmu-qa/settings/`, then `(from before the
  settings document: ./bmu aws settings migrate --env ucb-qa moves them into one):` and the settings. Keep this output
  to compare in step 2.
- [x] **2. Move them into the document** (as `SETTINGS_PROFILE`, which the command uses itself):

  ```bash
  cd <your clone> && ./bmu aws settings migrate --env ucb-qa
  ```

  Expected: `This moves the settings of 'ucb-qa' (account …) into one document, /bmu-qa/settings/all:`, the document
  (three comment lines, then one `NAME="value"` line per setting, the same values as step 1's), `RUNNING and
  REAL_DATA_ACCOUNT stay as they are.`, and `Go ahead? [y/N]`. Answer `y`: `Done. Edit it in the AWS console …`. Then
  run step 1's command again: `the document /bmu-qa/settings/all (version 1):` and the same settings as before, with
  `RUNNING` and `REAL_DATA_ACCOUNT` among them. In the console (us-west-2, Systems Manager › Parameter Store), under
  `/bmu-qa/settings/` there are now three parameters: `all`, `REAL_DATA_ACCOUNT` and `RUNNING`. (The same 18
  settings, line for line.)
- [x] **3. Operations edit it in the console.** With Operations, as they would: open `/bmu-qa/settings/all` › Edit.
  Add a comment line at the end, `# Checklist 41: an Ops comment`, add ` (test)` at the end of `ENV_LABEL`'s value
  (inside the quotes), and Save changes. The History tab shows version 2, saved by the person who edited it.
- [x] **4. Show and pull see the edit.**

  ```bash
  cd <your clone> && ./bmu aws settings show --env ucb-qa && ./bmu aws settings pull --env ucb-qa
  ```

  Expected: `(version 2)`, `ENV_LABEL=… (test)   (the files here: …)` and `To bring the files here up to date: …`;
  then pull lists `  ENV_LABEL=… (test)   (was …)` and `Updated 1 setting(s) in …/ucb-qa.local.conf from SSM`.
- [x] **5. A mistake stops before Terraform.** In the console, edit the document again and remove the closing `"`
  from `ENV_LABEL`'s value; save. Then:

  ```bash
  cd <your clone> && ./bmu aws plan --env ucb-qa
  ```

  Expected: ``Line <n> of /bmu-qa/settings/all in SSM: ENV_LABEL's value must be in double quotes, without " $ ` or \
  in it: …``, and no Terraform output. Put the `"` back in the console and save (version 4). Run the plan again: the
  only change is `BMU_ENV_LABEL` gaining ` (test)` in both task definitions, so the console's edit reaches Terraform;
  don't apply it. (Line 8, then that one change.)
- [x] **6. Set changes one line and keeps the comment.** Use `ENV_LABEL`'s value from step 1:

  ```bash
  cd <your clone> && ./bmu aws settings set --env ucb-qa ENV_LABEL "<the value from step 1>"
  ```

  Expected: `  ~ ENV_LABEL=<the value from step 1> (was … (test))` and `Write this to SSM? …`; answer `y`, then `Done.`
  Then `./bmu aws plan --env ucb-qa`: no changes. In the console, the document (version 5) still ends with
  `# Checklist 41: an Ops comment`. Remove that line there if you like (version 6). (No changes.)
- [x] **7. The pipeline reads the document.** GitHub › Actions › Deploy › Run workflow, from `main`, with `ucb-qa`.
  Expected: the plan job ends with no changes to the app from the settings (an image change only if `main` moved),
  so the build read the same values from the document as before. (No changes in either part; nothing to approve.)

## 42. The web app's and worker's permissions: the actions not yet run on ucb-qa (done 1 December 2026; about 20 minutes, on ucb-qa)

The design's "Blocking production" item *Exercise the separate role permissions in AWS*: the web app and the worker
each have only the permissions their code uses, and an action that needs one they lack fails with `AccessDenied` only
in AWS. Already shown on `ucb-qa`: sign-in, uploads (JPEG and TIFF), thumbnails, Submit and a run (section 23, 9
November 2026), and Run now (17 November). Searched from CloudWatch on 30 November 2026: no `AccessDenied` in the web
or worker logs since 9 November, and these four actions never requested there: Edit on a queued job, deleting a
document, deleting a job, and Cancel run. Deleting a document is the one that needed two new S3 permissions.

*Partly automated* (branch `test/role-policy-calls`): every backend test now checks each AWS call the web app and the
worker make against their roles' policies in `iam.tf` (`backend/tests/aws_calls.py`), and these four actions' calls
pass. Still by hand, once: what only AWS can show, which is the KMS keys' own policies, the KMS calls S3 makes for
SSE-KMS uploads and reads, and the bucket policy.

The run creates real records in PAHMA QA, as section 23's did: use synthetic files and Object numbers that exist only
in PAHMA QA, and note the CSIDs the job lists so you can remove those records in CollectionSpace afterwards (the BMU
never deletes anything there). Sign in to the app as a staff member. Keep both logs open in their own terminals
throughout:

```bash
cd <your clone> && ./bmu aws logs web --env ucb-qa
```

```bash
cd <your clone> && ./bmu aws logs worker --env ucb-qa
```

- [x] **1. Delete a document.** Make a draft with about 10 synthetic files, one of them a TIFF, and let the uploads
  and thumbnails finish. In the editor, delete one document (its **Delete document** button,
  `document-<n>-delete-btn`, then confirm). Expected: the document is gone from the draft, and the web log has no
  `AccessDenied` (the staged file and its thumbnail are deleted from S3). (1 December 2026: a draft of 10 files,
  every upload and thumbnail `200`; the delete answered `200`. A delete S3 refuses answers `500`, and versions it
  can't list log "could not list the versions of a staged object": neither appeared.)
- [x] **2. Edit a queued job.** Submit the draft. In the Job queue, choose **Edit** on it (`job-<id>-edit-btn`).
  Expected: it opens in the editor as a draft again, with its documents. Submit it again; it's back in the queue.
  No `AccessDenied`. (1 December 2026: Submit, Edit and Submit again, each `200`, with the draft's 9 documents.)
- [x] **3. Cancel a run.** Choose **Run now** on the job (`job-<id>-run-now-btn`), and once its first document is
  done, **Cancel run** (`job-<id>-cancel-run-btn`). Expected: the worker finishes the document in progress and stops;
  the job is Needs attention, its run's code `cancelled` (Run cancelled), with who cancelled and when. No
  `AccessDenied` in either log. Note the CSIDs of the records it made. (1 December 2026: the run took under 2 seconds
  a document, so the cancel came only after the sixth; the worker had started the seventh 20 milliseconds before
  it, finished that one and stopped, leaving the last two of 9 untouched. 7 Media records with their 14 Relations, no new Object, every CollectionSpace call `200` or `201`; the worker
  deleted each finished document's staged file with no "could not delete staged file". One thumbnail asked for just
  after its document finished answered `404`, as in section 23: the staged thumbnail is deleted once the file is in
  CollectionSpace. Note the CSIDs before step 4: deleting the job removes the page that lists them.)
- [x] **4. Delete a job.** **Delete** the cancelled job (`job-<id>-delete-btn`, then **Delete job**). Expected:
  "Deleted the job.", and it's gone from the Job queue. No `AccessDenied` in the web log (its rows, staged files and
  thumbnails are deleted; the records it made in PAHMA QA stay, as designed). (1 December 2026: the delete answered
  `200`, with no warning in the log. No `AccessDenied`, warning or traceback in either log from sign-in to here.)
- [x] **5. Clean up.** Remove the records from step 3 in PAHMA QA by hand. Without their CSIDs, find them in PAHMA
  QA's Media by identification number (the job's Object numbers) and creation time: earlier runs may have made
  records with the same numbers. (1 December 2026: the 7 Media records deleted in PAHMA QA.)

## 43. Object Lock for production's audit files (not run yet: once, after production's first deploy with `AUDIT_OBJECT_LOCK=true`; about 20 minutes, spread over two days)

The design's Retention and audit, Tamper resistance (built on branch `feature/audit-object-lock`, BMU issue 207):
with `AUDIT_OBJECT_LOCK=true`, the staging bucket has S3 Object Lock on, with no default retention, and the app
writes each audit file with a governance retention of 365 days. The backend tests check this against moto; this
section checks it in AWS, where it matters. CloudTrail data events for the audit files (the audit trail,
`AUDIT_TRAIL`) are tried on `ucb-qa` in section 49.

Before you start: Operations has added `s3:PutBucketObjectLockConfiguration` to production's deployer role (it is in
`deploy/iam/bmu-deployer-policy.json` since 1 December 2026), and production's settings have `PROTECT_DATA=true` and
`AUDIT_OBJECT_LOCK=true`. Without the permission, the deploy stops with `AccessDenied` on
`PutBucketObjectLockConfiguration` and changes nothing else in the bucket.

The app writes an audit file only for a run of more than 100 documents (the run's per-row detail) or when a job with
more than 500 created records is deleted. Don't make a large test run in production for this: it would create real
records. Do steps 1 and 2 at the first deploy, and steps 3 to 5 after the first real run of more than 100 documents.

- [ ] **1. `ucb-qa` is unchanged.** In the plan of the next `ucb-qa` deploy (the Deploy workflow's plan job, or
  `./bmu aws plan --env ucb-qa`), look for `object_lock`. Expected: nothing about Object Lock, and
  `aws_s3_bucket.staging` neither changed nor replaced. The two task definitions gain `BMU_AUDIT_OBJECT_LOCK` with
  the value `false` (they are replaced on every deploy anyway, for the new image).
- [ ] **2. Production's plan turns Object Lock on in place.** In production's first plan with
  `AUDIT_OBJECT_LOCK=true`, expected: `aws_s3_bucket_object_lock_configuration.staging[0] will be created`, with
  `object_lock_enabled = "Enabled"` and no `rule`; `aws_s3_bucket.staging` is **not** replaced (no
  `must be replaced` and no `-/+` next to it; replacing the bucket would lose its files); the task definitions have
  `BMU_AUDIT_OBJECT_LOCK` set to `true`. If the plan replaces the bucket, stop and don't approve it. After the
  apply, confirm that Object Lock is on, signed in to production's account as yourself (an administrator):

  ```bash
  cd <your clone>
  ```

  ```bash
  aws s3api get-object-lock-configuration --profile <your administrator profile> --bucket <production's staging bucket>
  ```

  Expected: `"ObjectLockEnabled": "Enabled"` and no `Rule` (a default retention would lock staged uploads too).
  The bucket's name is `bmu-<BMU_ENV_NAME>-staging-<account>-<region>`, from production's settings
  (`./bmu aws settings show --env <production>`).
- [ ] **3. A run's audit file has its retention.** After the first real run of more than 100 documents, find its
  audit file, the newest under the museum's `audit/` prefix:

  ```bash
  aws s3api list-objects-v2 --profile <your administrator profile> --bucket <production's staging bucket> --prefix audit/pahma/ --query 'sort_by(Contents, &LastModified)[-1].Key' --output text
  ```

  Then read its lock (with the key the first command printed):

  ```bash
  aws s3api head-object --profile <your administrator profile> --bucket <production's staging bucket> --key <the key> --query '{mode: ObjectLockMode, until: ObjectLockRetainUntilDate, version: VersionId}'
  ```

  Expected: `"mode": "GOVERNANCE"`, and `until` 365 days after the run ended. Note the `version`. If `mode` is
  `null`, the file has no lock: stop here, don't do step 4, and check that the task definitions have
  `BMU_AUDIT_OBJECT_LOCK=true`.
- [ ] **4. An administrator can't shorten its retention without the bypass.** This is the check that matters: as an
  administrator, with every S3 permission, try to end the file's retention tomorrow without
  `--bypass-governance-retention`:

  ```bash
  aws s3api put-object-retention --profile <your administrator profile> --bucket <production's staging bucket> --key <the key> --version-id <the version> --retention '{"Mode": "GOVERNANCE", "RetainUntilDate": "<tomorrow, e.g. 2027-01-15T00:00:00Z>"}'
  ```

  Expected: `An error occurred (AccessDenied) when calling the PutObjectRetention operation`. Run step 3's
  `head-object` again: `until` is unchanged. This check deletes nothing. (A delete of that version without the bypass
  is refused the same way, but if the lock were missing it would remove the audit file for good, so this section
  doesn't use it.)
- [ ] **5. Staged files still delete.** The run in step 3 deleted each document's staged file once it was in
  CollectionSpace. Expected: no "could not delete staged file" in the worker's log for that run
  (`./bmu aws logs worker --env <production>`), and nothing left under that job's prefix:

  ```bash
  aws s3api list-object-versions --profile <your administrator profile> --bucket <production's staging bucket> --prefix staging/pahma/<the job's id>/ --query 'length(Versions || `[]`)'
  ```

  Expected: `0` once the job is done (thumbnails of documents not yet in CollectionSpace may remain until then).

## 44. The deployer policy split by environment (not run yet: about an hour in the personal account, then `ucb-qa` once Operations attaches QA's new policy, then production's roles once Operations creates them)

PA2 (decided 30 November 2026): QA and production share the cspace account, so each environment's deployer, and its
pipeline's build role, gets a policy that reaches only that environment's resources (`deploy/iam/README.md`). Built
on branch `feature/split-deployer-policy`. CI checks the policies themselves (`backend/tests/test_deploy.py`: every
environment's fits in three parts, and QA's and production's never name each other's resources, tags or state). This
section checks, in AWS, what only AWS shows: that one environment's deployer really is refused on the other's
resources, and that everything a deploy needs still works with the narrower policy.

Part A is in the personal account, with two rehearsal environments, `personal-rehearsal` (`devqar`) and
`personal-rehearsal-prod` (`devprodr`). Part B is on `ucb-qa`, after Operations replaces `rtl-BmuQaDeployer`'s three
managed policies with QA's new parts and re-applies `ucb-qa`'s pipeline root. Part C checks production's two roles in
the cspace account, after Operations creates them and before anything of production's exists there.

**A. Two environments in the personal account**

- [ ] **1. The parts.** Make each environment's policies from the template:

  ```bash
  python3 deploy/iam/split-policy.py --check
  ```

  Expected: one line per committed environment (`dev`, `devprodr`, `devqar`, `qa`), each `3 parts`, every number at
  most 6144. Then make QA's and production's files, as Operations will attach them, and check that neither names the
  other:

  ```bash
  python3 deploy/iam/split-policy.py --env qa && python3 deploy/iam/split-policy.py --env prod && grep -l 'bmu-prod' deploy/iam/out/bmu-qa-*; grep -l 'bmu-qa' deploy/iam/out/bmu-prod-*
  ```

  Expected: both commands list the files they wrote; the two `grep`s print nothing.
- [ ] **2. Both rehearsals' VPCs and deployers.** Sign in as the account's administrator
  (`aws sso login --profile bmu-personal`), then make each rehearsal's VPC and deployer role:

  ```bash
  ./bmu aws rehearsal-vpc --env personal-rehearsal
  ```

  ```bash
  ./bmu aws rehearsal-vpc --env personal-rehearsal-prod
  ```

  Expected: each applies, prints a `[profile …]` section for `~/.aws/config` (`bmu-rehearsal-deploy` and
  `bmu-rehearsal-prod-deploy`); add both. Each `.local.conf` needs its own `DOMAIN_NAME` in your Route 53 zone (a
  different name for each).
- [ ] **3. Both deploy, each as its own deployer.** Deploy each, as in section 24 (the first deploy stops at the
  certificate's validation record; add it in Route 53, wait for `ISSUED`, deploy again, then add the name's record):

  ```bash
  ./bmu aws deploy --env personal-rehearsal
  ```

  ```bash
  ./bmu aws deploy --env personal-rehearsal-prod
  ```

  Expected: both end with the app's address and no `AccessDenied`. An `AccessDenied` here is a permission the split
  took away that a deploy needs: note the action and resource, and stop. Neither prints "Setting up the Terraform state
  bucket" (the administrator set it up in step 2).
- [ ] **4. Each deployer is refused on the other's resources.** As `devqar`'s deployer, try harmless changes to
  `devprodr`'s resources, one of each kind. Each must fail with `AccessDenied` (or `AccessDeniedException`, or for S3
  `403 Forbidden`); none changes anything if it's refused, and none does harm if it isn't:

  ```bash
  aws ecs update-service --profile bmu-rehearsal-deploy --cluster bmu-devprodr --service web --desired-count 1
  ```

  ```bash
  aws s3 cp --profile bmu-rehearsal-deploy s3://bmu-tfstate-<account>-us-west-2/bmu/devprodr/app.tfstate - | head -c 100
  ```

  ```bash
  aws ssm get-parameters --profile bmu-rehearsal-deploy --names /bmu-devprodr/settings/all --query 'InvalidParameters'
  ```

  ```bash
  aws secretsmanager describe-secret --profile bmu-rehearsal-deploy --secret-id bmu-devprodr/cspace-reader/pahma
  ```

  ```bash
  aws kms tag-resource --profile bmu-rehearsal-deploy --key-id alias/bmu-devprodr-job --tags TagKey=probe,TagValue=section44
  ```

  ```bash
  aws dynamodb tag-resource --profile bmu-rehearsal-deploy --resource-arn arn:aws:dynamodb:us-west-2:<account>:table/bmu-devprodr-jobs --tags Key=probe,Value=section44
  ```

  Expected: every one refused. (`ssm get-parameters` reports a refusal as an error, not in `InvalidParameters`.) If
  one succeeds, note which: the policy has a hole. Then the same commands the other way round, with
  `--profile bmu-rehearsal-prod-deploy` and `devqar` in place of `devprodr`: every one refused too. Finally, one that
  must work, the deployer's own environment:

  ```bash
  aws ecs describe-services --profile bmu-rehearsal-deploy --cluster bmu-devqar --services web --query 'services[0].status'
  ```

  Expected: `"ACTIVE"`.
- [ ] **5. A deployer can't change the shared state bucket.** As `devqar`'s deployer:

  ```bash
  aws s3api put-bucket-versioning --profile bmu-rehearsal-deploy --bucket bmu-tfstate-<account>-us-west-2 --versioning-configuration Status=Suspended
  ```

  Expected: `AccessDenied`. (Run as the administrator, this would suspend versioning: don't.)
- [ ] **6. Afterwards.** Destroy both, each as its deployer, then their VPCs as the administrator:

  ```bash
  ./bmu aws destroy --env personal-rehearsal-prod && ./bmu aws rehearsal-vpc --env personal-rehearsal-prod destroy
  ```

  ```bash
  ./bmu aws destroy --env personal-rehearsal && ./bmu aws rehearsal-vpc --env personal-rehearsal destroy
  ```

  Expected: both destroyed; the NAT gateways are gone (about $3 a day each while they exist).

**B. `ucb-qa`, after Operations attaches QA's policy**

Before you start: the pull request is merged, and Operations has replaced `rtl-BmuQaDeployer`'s three managed
policies with `deploy/iam/out/bmu-qa-deployer-policy-part1.json` to `-part3.json` (step 1 makes them) and re-applied
`ucb-qa`'s pipeline root (`./bmu aws pipeline --env ucb-qa`, as for section 33), so its build role has them too.
`rtl-BmuQaSettings` doesn't change: QA's settings policy is the same as before.

- [ ] **7. QA's resources carry the environment tag.** The new policy changes a resource only if it is tagged
  `environment=qa`. Terraform's default tags have set it since October 2026, before `ucb-qa`'s first deploy; check it
  in QA's state, which the deployer may read:

  ```bash
  aws s3 cp --profile bmu-qa-deploy s3://bmu-tfstate-<account>-us-west-2/bmu/qa/app.tfstate - | python3 -c 'import json, sys; s = json.load(sys.stdin); print([r["type"] + "." + r["name"] for r in s["resources"] if r["mode"] == "managed" for i in r["instances"] if "tags_all" in i["attributes"] and (i["attributes"]["tags_all"] or {}).get("environment") != "qa"])'
  ```

  Expected: `[]`. Anything listed would be refused to the new policy: note it before the next step.
- [ ] **8. A run with no changes.** Start the Deploy workflow from `main` for `ucb-qa` at the commit already deployed.
  Expected: the plan job passes with no changes, so the apply job is skipped, and the build's log has no
  `AccessDenied` and no "Setting up the Terraform state bucket".
- [ ] **9. A deploy.** The next real `ucb-qa` deploy through the pipeline (any merged change). Expected: it applies
  with no `AccessDenied`, and `./bmu aws status --env ucb-qa` shows the app healthy.

**C. Production's roles, after Operations creates them**

Before you start: Operations has created `rtl-BmuProdDeployer`, with `deploy/iam/out/bmu-prod-deployer-policy-part1.json`
to `-part3.json` (step 1 makes them), assumable by Operations only, and `rtl-BmuProdSettings`, with
`bmu-prod-settings-policy.json`. Nothing of production's is deployed yet, so these checks are all reads, or writes
that must be refused; none can change QA or production. Each says who runs it and where. `<account>` is the cspace
account's number; type it in the command, and don't paste it anywhere else.

- [ ] **10. You can't assume production's deployer.** *You, on your computer*, signed in
  (`aws sso login --sso-session berkeley`), from your own RTL-Developer sign-in: the identity `bmu-qa-deploy` assumes
  `rtl-BmuQaDeployer` from, so a refusal can only come from the production role's trust. First the control, QA's role,
  which must work:

  ```bash
  aws sts assume-role --profile "$(aws configure list-profiles | grep '^RTL-Developer-')" --role-arn arn:aws:iam::<account>:role/rtl-BmuQaDeployer --role-session-name section44 --query 'AssumedRoleUser.Arn' --output text
  ```

  Expected: `…:assumed-role/rtl-BmuQaDeployer/section44` (the credentials aren't shown). Then production's:

  ```bash
  aws sts assume-role --profile "$(aws configure list-profiles | grep '^RTL-Developer-')" --role-arn arn:aws:iam::<account>:role/rtl-BmuProdDeployer --role-session-name section44 --query 'AssumedRoleUser.Arn' --output text
  ```

  Expected: `AccessDenied`, `not authorized to perform: sts:AssumeRole`. Production is deployed by its pipeline, and
  this role is Operations' break-glass only (PA2). If it prints an ARN, stop: the role's trust is too wide, and
  Operations narrows it. (If the control was refused too, your sign-in can't assume roles this way, and this step
  shows nothing: ask Operations to confirm the trust instead.)
- [ ] **11. Production's deployer is refused on QA's resources.** *Operations, on their computer*, as
  `rtl-BmuProdDeployer` (their profile for it, written `<prod deployer profile>` here), with you watching. First check
  who they are:

  ```bash
  aws sts get-caller-identity --profile <prod deployer profile> --query Arn --output text
  ```

  Expected: `…:assumed-role/rtl-BmuProdDeployer/…`. Then the same harmless changes as step 4, on QA's resources. Each
  must fail with `AccessDenied` (or `AccessDeniedException`, or for S3 `403 Forbidden`):

  ```bash
  aws ecs update-service --profile <prod deployer profile> --region us-west-2 --cluster bmu-qa --service web --desired-count 1
  ```

  ```bash
  aws s3 cp --profile <prod deployer profile> s3://bmu-tfstate-<account>-us-west-2/bmu/qa/app.tfstate - | head -c 100
  ```

  ```bash
  aws ssm get-parameters --profile <prod deployer profile> --region us-west-2 --names /bmu-qa/settings/all --query 'InvalidParameters'
  ```

  ```bash
  aws secretsmanager describe-secret --profile <prod deployer profile> --region us-west-2 --secret-id bmu-qa/cspace-reader/pahma
  ```

  ```bash
  aws kms tag-resource --profile <prod deployer profile> --region us-west-2 --key-id alias/bmu-qa-job --tags TagKey=probe,TagValue=section44
  ```

  ```bash
  aws dynamodb tag-resource --profile <prod deployer profile> --region us-west-2 --resource-arn arn:aws:dynamodb:us-west-2:<account>:table/bmu-qa-jobs --tags Key=probe,Value=section44
  ```

  Expected: every one refused. If one succeeds, note which and stop: the policy has a hole, and a production
  deployer could change QA. (If the KMS or DynamoDB one succeeds, Operations removes the `probe` tag.)
- [ ] **12. Production's deployer can reach its own names.** *Operations, on their computer*, the same profile.
  Nothing exists yet, so these find nothing, but they must not be refused:

  ```bash
  aws ssm get-parameters --profile <prod deployer profile> --region us-west-2 --names /bmu-prod/settings/all --query 'InvalidParameters'
  ```

  ```bash
  aws s3api list-objects-v2 --profile <prod deployer profile> --bucket bmu-tfstate-<account>-us-west-2 --prefix bmu/prod/ --query 'KeyCount'
  ```

  Expected: `["/bmu-prod/settings/all"]` (not found, which is right before any settings exist), then `0`. An
  `AccessDenied` here means production's first deploy would fail: note the action.
- [ ] **13. QA's deployer is refused on production's names.** *You, on your computer*, as `rtl-BmuQaDeployer`:

  ```bash
  aws ssm get-parameters --profile bmu-qa-deploy --region us-west-2 --names /bmu-prod/settings/all --query 'InvalidParameters'
  ```

  Expected: `AccessDeniedException`, not `["/bmu-prod/settings/all"]`: QA's deployer may not even look for
  production's settings, while step 12's could.
- [ ] **14. Production's settings role writes only production's settings, and never `REAL_DATA_ACCOUNT`.** *Whoever
  may assume `rtl-BmuProdSettings`* (Operations, and you if MON-14 decided so), on their computer, with their profile
  for it (`<prod settings profile>`):

  ```bash
  aws ssm put-parameter --profile <prod settings profile> --region us-west-2 --name /bmu-qa/settings/probe --type String --value section44
  ```

  ```bash
  aws ssm put-parameter --profile <prod settings profile> --region us-west-2 --name /bmu-prod/settings/REAL_DATA_ACCOUNT --type String --value 000000000000
  ```

  Expected: both `AccessDeniedException`: the first is QA's path, the second the parameter only an administrator sets
  (`./bmu aws pipeline`). If either succeeds, stop, and Operations deletes the parameter it made. Don't write anything
  else here: production's settings are set with `./bmu aws settings push` once its pull request is merged.

## 45. Operations' certificate on ucb-qa (not run yet: about 45 minutes, on `ucb-qa`, after this pull request is merged)

Built on branch `feature/existing-certificate`, as Serena's D310: with `CERTIFICATE_ARN`, the load balancer takes a
certificate Operations already has in ACM (their wildcard for the campus domain) in place of the BMU's own, and the
registry requests none (`deploy/README.md`, Terraform). CI checks the rules with a stand-in AWS CLI
(`backend/tests/test_aws_script.py`): the certificate must be in the environment's region and account, `ISSUED`, and
name `DOMAIN_NAME` exactly or as a one-label wildcard; the BMU's own certificate is kept, under the name it was issued
for, until the load balancer no longer uses it. This section moves `ucb-qa` to its campus name and checks it in AWS.

Who and where: steps 1 to 8 are yours, on your computer and in GitHub. Step 9 is Operations'.

Before you start:
- Operations has given you the campus name (written `bmu-qa.<campus domain>` below; it stays out of this
  repository) and has pointed it (a CNAME) at the load balancer. `ucb-qa` is deployed through its pipeline, on `main`
  with this pull request merged.
- You're signed in: `aws sso login --sso-session berkeley`. The commands use the profiles `bmu-qa-deploy` (reads
  ACM) and `bmu-qa-settings` (writes the settings, `SETTINGS_PROFILE` in `ucb-qa.local.conf`).

- [ ] **1. Find Operations' wildcard certificate.** It must be in the cspace account, in `us-west-2`:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && aws acm list-certificates --profile bmu-qa-deploy --region us-west-2 --query 'CertificateSummaryList[].[DomainName,Status,Type,CertificateArn]' --output text
  ```

  Expected: a line for `*.<campus domain>`, `ISSUED`, `AMAZON_ISSUED`. Copy its ARN (the last column) for step 3;
  don't paste it anywhere else. If there's none, or it's `IMPORTED`, stop and ask Operations: an imported
  certificate isn't renewed by ACM. You'll also see the BMU's own, for the current name.
- [ ] **2. The campus name points at the load balancer.**

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && dig +short bmu-qa.<campus domain> && ./bmu aws status --env ucb-qa
  ```

  Expected: `dig` shows the load balancer's name (`bmu-qa-….us-west-2.elb.amazonaws.com`) and then its addresses,
  the same load balancer `status` names. Off the VPN, `dig` may show nothing (campus DNS); connect first.
- [ ] **3. Set the name and the certificate in SSM**, as `rtl-BmuQaSettings`. Each command shows the change and asks
  `Write this to SSM?`: answer `y`.

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws settings set --env ucb-qa DOMAIN_NAME bmu-qa.<campus domain>
  ```

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws settings set --env ucb-qa CERTIFICATE_ARN <the ARN from step 1>
  ```

  Expected: `~ DOMAIN_NAME=bmu-qa.<campus domain> (was bmu-qa.<old domain>)`, then `+ CERTIFICATE_ARN=arn:aws:acm:…`,
  and `Done.` after each. A mistyped ARN is refused (`CERTIFICATE_ARN must be a certificate's ARN`) and nothing is
  written.
- [ ] **4. Look at the plan from your computer** (read-only, as the deployer):

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && set -o pipefail; ./bmu aws plan --env ucb-qa 2>&1 | tfsummary
  ```

  Expected: no `AccessDenied`, and no stop saying the certificate isn't `ISSUED` or isn't for the name. Two changes
  in place: the load balancer's HTTPS listener (`certificate_arn`, to Operations') and the staging bucket's CORS rule
  (its allowed origin, to the new name); the `url` output changes to the new name. Nothing is destroyed or replaced.
  The pipeline applies it, not this command.
- [ ] **5. First pipeline run: the move.** GitHub › Actions › Deploy › Run workflow, from `main`, environment
  `ucb-qa`. In the plan build's log (`cwlog-csv`, or the `aws logs filter-log-events` commands in
  `rtl-team-notes/_team/tools/cwlog-csv/README.md`), expected:
  - `Note: the load balancer still uses the BMU's own certificate (for bmu-qa.<old domain>). This deploy moves it to
    CERTIFICATE_ARN's, and the next deploy deletes the BMU's own.`
  - The registry: `No changes` (the BMU's own certificate is kept, under its old name).
  - The app: the same changes as step 4 (plus the task definitions, replaced for the new image if `main` moved).

  Approve it. The apply ends with `Apply complete!` and the new name in `url`.
- [ ] **6. The app on its new name.** On the VPN, open `https://bmu-qa.<campus domain>/`. Expected: no certificate
  warning; the browser's certificate viewer shows `*.<campus domain>`, issued by Amazon. Sign in to PAHMA QA, and
  start one upload of a small image and cancel it before running (checks the staging bucket's CORS for the new name).
  The old name now gets a certificate warning, if it still resolves: expected, it's no longer the load balancer's.
- [ ] **7. Second pipeline run: the BMU's own certificate goes.** Run the Deploy workflow again. Expected: the plan
  build says `The registry has changes. This run applies only them`, with `aws_acm_certificate.app[0] will be
  destroyed` and nothing else (`0 to add, 0 to change, 1 to destroy`). Approve it.
- [ ] **8. Third run: nothing left, and Operations' certificate untouched.** Run the Deploy workflow once more.
  Expected: no changes, and the apply job is skipped. Then:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && aws acm list-certificates --profile bmu-qa-deploy --region us-west-2 --query 'CertificateSummaryList[].[DomainName,Status,InUse]' --output text
  ```

  Expected: the BMU's own certificate for the old name is gone; Operations' wildcard is still `ISSUED` and in use.
- [ ] **9. Operations: the old name.** Ask Operations to remove the old name's DNS record and the old certificate's
  validation record, which nothing uses any more.

## 46. Production's first deploy (not run yet: about two hours over a day or two, with Operations; after this pull request, #210's `CERTIFICATE_ARN` and Operations' production asks)

BP14, built on branch `feature/production-environment`: `ucb-prod.conf`, the deploy workflow's check that
production takes only a commit already deployed to `ucb-qa`, and `./bmu aws pipeline` refusing a production GitHub
environment that lets administrators bypass its reviewers (PA5). CI checks these with stand-ins
(`backend/tests/test_production.py`); this section deploys production through its pipeline for the first time.

Who and where: each step names who runs it and on which computer. `rtl-BmuProdDeployer` is Operations' only, so every
command that signs in as production's deployer is theirs. Never put production's account number, VPC, subnets, name,
certificate ARN or ranges in this repository; they go only in SSM and the `.local.conf`.

Before you start: this pull request and the one adding `CERTIFICATE_ARN` are merged. Operations has created
`rtl-BmuProdDeployer` and `rtl-BmuProdSettings` (section 44, part C checks them) and given you production's VPC, its
private and public subnets (two zones each), whether its S3 gateway endpoint is routed for the private subnets,
production's campus name and their wildcard certificate's ARN.

- [ ] **1. The GitHub environments.** *You, in the browser* (repository Settings › Environments; you need admin on
  the repository):
  - `ucb-prod-plan`: Deployment branches and tags: **Selected branches**, `main` only. No required reviewers.
  - `ucb-prod`: the same branch rule; **Required reviewers**: Operations (the `rtl-ops` team) only; **Prevent
    self-review** checked; **Allow administrators to bypass configured protection rules** unchecked.

  Expected: both listed. Step 4 checks the rules again and refuses to go on if one is missing.
- [ ] **2. Your settings profile and file.** *You, on your computer.* Add a profile for `rtl-BmuProdSettings`,
  built like `bmu-qa-settings` (section 33, step 2), then write `ucb-prod.local.conf`, not committed:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && arn="$(aws configure get role_arn --profile bmu-qa-settings)" && src="$(aws configure get source_profile --profile bmu-qa-settings)" && printf '\n[profile bmu-prod-settings]\nrole_arn = %s\nsource_profile = %s\nregion = us-west-2\nduration_seconds = 3600\n' "${arn%/*}/rtl-BmuProdSettings" "$src" >> ~/.aws/config && aws sts get-caller-identity --profile bmu-prod-settings --query Arn --output text
  ```

  Expected: `…:assumed-role/rtl-BmuProdSettings/…`. Then, in `deploy/environments/ucb-prod.local.conf`, one line
  each: `SETTINGS_PROFILE=bmu-prod-settings`, `ACCOUNT_ID`, `VPC_ID`, `APP_SUBNET_IDS`, `LB_SUBNET_IDS`,
  `CREATE_GATEWAY_ENDPOINTS` (`false` if the VPC's S3 gateway endpoint is routed for the private subnets),
  `DOMAIN_NAME`, `CERTIFICATE_ARN`, `ALLOWED_CIDRS` (campus and VPN, as `ucb-qa`'s) and `CSPACE_TENANTS` (each
  museum and its production CollectionSpace server, `https://` only). `ucb-prod.conf`'s comments list them.
- [ ] **3. The settings into SSM.** *You, on your computer*, as `rtl-BmuProdSettings`:

  ```bash
  cd ~/dev/src/rtl/cspace-bulk-media-uploader && ./bmu aws settings push --env ucb-prod
  ```

  Expected: it lists every setting it writes to `/bmu-prod/settings/all` and asks; answer `y`; `Done.` Then
  `./bmu aws settings show --env ucb-prod` lists them, with nothing for `REAL_DATA_ACCOUNT` yet (step 4 sets it).
- [ ] **4. The pipeline root.** *Operations, on their computer*, from their clone on `main`, with only
  `ADMIN_PROFILE=<their admin profile>` in their `ucb-prod.local.conf`, and `gh` signed in as a repository admin:

  ```bash
  ./bmu aws pipeline --env ucb-prod
  ```

  Expected, in order: the GitHub environments pass (if `ucb-prod` lets administrators bypass, it stops with
  `ucb-prod needs: Allow administrators to bypass configured protection rules turned off`: fix step 1, run again);
  the warning about UC Berkeley data, where Operations types the account's number; "GitHub's OIDC provider: the
  account's own"; Terraform's plan creating only `pipeline-bmu-ucb-prod-*` (roles, two CodeBuild projects, a log group,
  the plans bucket) and nothing destroyed: `yes`; then `y` to set `AWS_ROLE_ARN` and `AWS_REGION` on both GitHub
  environments.
- [ ] **5. Production refuses a commit QA hasn't run.** *You, in GitHub*: Actions › Deploy › Run workflow, from
  `main`, environment `ucb-prod`, at a commit `ucb-qa` hasn't applied (for example, right after this pull request
  merges, before `ucb-qa`'s next deploy). Expected: the `preproduction` job fails with `Refused: commit … hasn't been
  deployed to ucb-qa first`, and the plan and apply jobs don't run (nothing signs in to AWS). Then deploy `ucb-qa`
  through its pipeline at that commit, with an apply (not a run with no changes), and go on.
- [ ] **6. The first run: the registry.** *You or Operations, in GitHub*: Run workflow, `ucb-prod`. Expected: the
  `preproduction` job passes ("was deployed to ucb-qa first"); the plan build creates the image repository
  (`bmu-prod`) and, with `CERTIFICATE_ARN`, no certificate, and says `The registry has changes. This run applies only
  them`. *Operations* reads the plan in the build's log and approves it in GitHub; if you started the run, you can't
  approve it, and if Operations started it, another Operations person approves.
- [ ] **7. The second run: the app.** Run the workflow again. Expected: the plan creates the app (tables, buckets
  with Object Lock, KMS keys, the load balancer with Operations' certificate, the WAF, the services) and destroys
  nothing. *Operations* reads it in the build's log and approves. The apply ends with the load balancer's name and
  `DNS: <name> must point at the load balancer …`.
- [ ] **8. The name.** *Operations*: point production's campus name (a CNAME) at the load balancer from step 7.
- [ ] **9. The read-only accounts.** *Operations, on their computer*, as `rtl-BmuProdDeployer`, once per museum
  (each museum's `BMU_Reader` account's password, which they type and which is never shown):

  ```bash
  ./bmu aws reader-secret pahma --env ucb-prod
  ```

  Expected: `Done`; then the same for `ucjeps`.
- [ ] **10. Production is up.** *Operations*: `./bmu aws status --env ucb-prod`, which checks `/api/health`.
  *You, on the VPN, in the browser*: the campus name, with no certificate warning; sign in to each museum. Off the
  VPN and off campus: nothing answers. Don't run a job in production here: section 43 and the go-live checks come
  with real work.
- [ ] **11. A run with no changes.** Run the workflow once more. Expected: no changes, the apply job is skipped.


Result:

## 47. The app roles' permissions boundary (not run yet: about 30 minutes in the personal account with section 44's part A, then `ucb-qa` once Operations creates `rtl-BmuQaRoleBoundary`)

Built on branch `feature/role-boundary` (PA2; `deploy/iam/README.md`, The app roles' permissions boundary). Each
environment's web, worker and execution roles get a permissions boundary, `rtl-Bmu<Env>RoleBoundary`, that caps them
to their own environment's resources, and the deployer may create or change those roles only with it. So even a
deployer that writes a policy into its own environment's role reaching another environment's table gets nothing from
it. CI checks the policies (`backend/tests/test_deploy.py`) and that Terraform sets the boundary
(`deploy/terraform/app/tests`); this section checks it in AWS.

Steps 1 to 4 are in the personal account, with section 44's two rehearsal environments deployed (its steps 2 and 3,
which now also make each environment's boundary). Steps 5 and 6 are on `ucb-qa`.

- [ ] **1. The roles have their boundary.** As `devqar`'s deployer:

  ```bash
  aws iam get-role --profile bmu-rehearsal-deploy --role-name bmu-devqar-web --query 'Role.PermissionsBoundary.PermissionsBoundaryArn' --output text
  ```

  Expected: `arn:aws:iam::<account>:policy/rtl-BmuDevqarRoleBoundary`. The same for `bmu-devqar-worker` and
  `bmu-devqar-ecs-execution`.
- [ ] **2. The deployer can't make a role without it, or with another environment's.** As `devqar`'s deployer, try to
  create a role with no boundary, then with `devprodr`'s:

  ```bash
  aws iam create-role --profile bmu-rehearsal-deploy --role-name bmu-devqar-probe --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
  ```

  ```bash
  aws iam create-role --profile bmu-rehearsal-deploy --role-name bmu-devqar-probe --permissions-boundary arn:aws:iam::<account>:policy/rtl-BmuDevprodrRoleBoundary --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
  ```

  Expected: both `AccessDenied` on `iam:CreateRole`. (If one succeeds, delete the role as the administrator,
  `aws iam delete-role --profile bmu-personal --role-name bmu-devqar-probe`, and note it: the policy has a hole.)
- [ ] **3. The deployer can't take the boundary off.** As `devqar`'s deployer:

  ```bash
  aws iam delete-role-permissions-boundary --profile bmu-rehearsal-deploy --role-name bmu-devqar-web
  ```

  Expected: `AccessDenied` on `iam:DeleteRolePermissionsBoundary`. Step 1's command still shows the boundary.
- [ ] **4. A role can't reach the other environment, whatever its policy says.** As the administrator, ask IAM's
  policy simulator whether `bmu-devqar-web` could read `devprodr`'s jobs table if its own policy allowed it (the
  simulator takes the boundary into account; this changes nothing):

  ```bash
  aws iam simulate-principal-policy --profile bmu-personal --policy-source-arn arn:aws:iam::<account>:role/bmu-devqar-web --action-names dynamodb:GetItem --resource-arns arn:aws:dynamodb:us-west-2:<account>:table/bmu-devprodr-jobs --policy-input-list '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Action":"dynamodb:*","Resource":"*"}]}' --query 'EvaluationResults[0].EvalDecision'
  ```

  Expected: `"implicitDeny"`. The same with `bmu-devqar-jobs`, its own table: `"allowed"`.

**`ucb-qa`, after Operations creates `rtl-BmuQaRoleBoundary`**

Before you start: Operations has created the customer managed policy `rtl-BmuQaRoleBoundary` from
`deploy/iam/out/bmu-qa-role-boundary-policy.json` (`python3 deploy/iam/split-policy.py --env qa` makes it), and has
attached QA's new parts to `rtl-BmuQaDeployer` and re-applied `ucb-qa`'s pipeline root (section 44, part B). Until
both are done, don't deploy `ucb-qa`: the old policy can't set the boundary, and the new one can't change the roles
without it.

- [ ] **5. The plan sets the boundary and nothing else on the roles.** Start the Deploy workflow from `main` for
  `ucb-qa` and read the plan in the AWS console. Expected: `aws_iam_role.web`, `.worker` and `.execution` are updated in
  place, each with only `+ permissions_boundary = "arn:aws:iam::<account>:policy/rtl-BmuQaRoleBoundary"`; no role is
  replaced; nothing else changes but the task definitions (a new image). Anything else: don't approve, and note it.
- [ ] **6. The apply and the app.** Approve it. Expected: the apply ends with no `AccessDenied`; then, in the app,
  open a job and its thumbnails (the web role's table, staged files and keys), and wait for the worker's next run, or
  use Run now on a small job (its tables, keys and the reader secret): `./bmu aws logs web --env ucb-qa` and `logs
  worker` show no `AccessDenied`. An `AccessDenied` there is an action the boundary leaves out: note the action and
  resource.

## 48. Dependabot's pip pull requests from the .in files (not run yet: 5 minutes, the first Monday after this pull request is merged)

Branch `chore/backend-requirements-in-files`. The backend's dependencies moved from `backend/pyproject.toml` (its
`dependencies` list and `dev` extra) into `backend/requirements.in` and `backend/requirements-dev.in`, as in Serena.
`pin-requirements.sh` now compiles every requirements file from `.in` files only. Dependabot's grouped pip PR #217
had dropped nearly every pin from `requirements-dev.txt`, because it couldn't rerun a pip-compile that used
`pyproject.toml`'s extra. Claude ran `pin-requirements.sh` after the move: every pin and hash stayed the same, and
only the files' headers and "via" comments changed. Claude also ran the backend tests from the new files.

1. On the first Monday after merging, open Dependabot's "python group" pull request for `/backend` (if there is
   none, Dependabot found nothing to update: wait for the next Monday, or start it from Insights → Dependency graph →
   Dependabot, the `backend/` pip entry, Check for updates).
2. In its Files changed tab, check that it changes only `backend/requirements*.txt` (not `pyproject.toml` or an
   `.in` file), and that `requirements-dev.txt` still lists pytest, moto and python-hcl2, each with `--hash` lines.
   Expected: a few changed `==` versions and their hashes in each file; no file loses most of its lines.
3. Check its CI: the `dependencies` job (which reruns `pin-requirements.sh` and fails if any file changes) and the
   `backend` job pass.
4. If a file loses its pins or `dependencies` fails, tell Claude: the fallback is to switch Dependabot off for
   `/backend` pip and run `backend/pin-requirements.sh --upgrade` in a scheduled workflow.

## 49. The audit trail, on ucb-qa and production (ucb-qa: steps 1 to 6 passed, 15 to 17 December 2026; production: passed 17 December 2026)

Branch `feature/audit-trail` (design: Retention and audit, Tamper resistance). With `AUDIT_TRAIL=true`, Terraform
makes the BMU's own CloudTrail trail, `bmu-<env>-audit`. It records every write to the audit table and to `audit/`
in the staging bucket (data events only), into a bucket of its own, `bmu-<env>-audit-trail-<account>-<region>`,
which the web and worker roles can't reach. `terraform test` and `test_deploy.py` check the trail, its selectors and
its bucket's policy against a simulated AWS; this section checks that the deployer can make it, that CloudTrail
writes to the bucket, and that the app's audit writes are recorded. On `ucb-qa` there is no Object Lock, so the
trail's bucket is still emptied by `destroy`.

Before you start, Operations has done three things for `ucb-qa` (deploy/iam/README.md):

- agreed to the BMU's own trail, rather than adding data events to Control Tower's organisation trail;
- re-attached parts 2 and 3 of QA's deployer policy to `rtl-BmuQaDeployer`
  (`python3 deploy/iam/split-policy.py --env qa` writes them; part 1 is unchanged);
- applied the pipeline root again (`./bmu aws pipeline --env ucb-qa`, as an administrator), so that the deploy
  pipeline's build role has the new parts too.

Without them, the deploy stops with `AccessDenied` on `cloudtrail:CreateTrail` (or `DescribeTrails`), after
creating the trail's bucket.

Every command below runs from your clone, signed in with `aws sso login --sso-session berkeley`:

```bash
cd <your clone>
```

- [x] **1. Nothing changes until it's turned on.** In the plan of the next `ucb-qa` deploy with this branch merged
  (the Deploy workflow's plan job, or `./bmu aws plan --env ucb-qa`), look for `cloudtrail` and `audit_trail`.
  Expected: none of either, apart from the new output `audit_trail_bucket = ""`. (Passed, 15 December 2026: the
  Deploy workflow's run at `main`'s commit a276d21, with PRs 228 and 235. Its plan was 2 to add, 2 to change and
  2 to destroy, only the new image's task definitions and the services using them, with no `cloudtrail` and only the
  new output; the apply finished with no `AccessDenied`.)
- [x] **2. Turn it on.** Set the setting in SSM's settings document:

  ```bash
  ./bmu aws settings set --env ucb-qa AUDIT_TRAIL true
  ```

  Then run the Deploy workflow for `ucb-qa`. Expected, in its plan: 8 to add for the trail, and nothing replaced or
  destroyed but the task definitions (so, with a new image, `10 to add, 2 to change, 2 to destroy` in all):
  - `aws_s3_bucket.audit_trail[0]` and its `ownership_controls`, `public_access_block`,
    `server_side_encryption_configuration`, `versioning`, `lifecycle_configuration` and `policy`;
  - `aws_cloudtrail.audit[0]`, with two `advanced_event_selector` blocks and no `event_selector`.

  There should be no `aws_s3_bucket_object_lock_configuration.audit_trail` (that comes only with
  `AUDIT_OBJECT_LOCK`). The task definitions change as on every deploy (the new image). Approve the apply. Expected:
  it finishes with no `AccessDenied`. If one appears, note the action and stop: Operations' parts are out of date.
  (Passed, 16 December 2026: the Deploy workflow's run 49893112947 at commit 10a03f4. Its plan was 10 to add, 2 to
  change and 2 to destroy: the 8 above, with both `advanced_event_selector` blocks, and the new image's two task
  definitions with the services using them. The apply finished with the same counts and no `AccessDenied`.)
- [x] **3. The trail is logging what it should.** Check the trail and its selectors:

  ```bash
  aws cloudtrail get-trail-status --profile bmu-qa-deploy --name bmu-qa-audit --query '{IsLogging:IsLogging,LatestDeliveryError:LatestDeliveryError}'
  ```

  ```bash
  aws cloudtrail get-event-selectors --profile bmu-qa-deploy --trail-name bmu-qa-audit --query 'AdvancedEventSelectors[].Name'
  ```

  Expected: `"IsLogging": true` and no `LatestDeliveryError`, then the two names `Writes to the audit files` and
  `Writes to the audit table`. (Passed, 16 December 2026, a few minutes after the deploy.)
- [x] **4. Make some audit entries.** Sign in to the app as a staff member. Make a draft with one synthetic file,
  **Submit** it, choose **Edit** on it in the Job queue (it goes back to Drafts), then **Delete** it. Each of these
  three writes an audit entry, and nothing is created in PAHMA QA (the job never runs). Note the time. (Done,
  16 December 2026: submitted at 20:25:55 UTC, edited at 20:26:16, deleted at 20:26:36; the job never ran.)
- [x] **5. The trail recorded them.** CloudTrail delivers its log files within about 15 minutes, so wait that long.
  Then find the trail's bucket and list the writes it recorded:

  ```bash
  b=$(aws s3api list-buckets --profile bmu-qa-deploy --query "Buckets[?starts_with(Name, 'bmu-qa-audit-trail-')].Name" --output text)
  ```

  ```bash
  for key in $(aws s3api list-objects-v2 --profile bmu-qa-deploy --bucket "$b" --prefix AWSLogs/ --query 'Contents[?contains(Key, `/CloudTrail/`) && ends_with(Key, `.json.gz`)].Key' --output text); do aws s3 cp "s3://$b/$key" - --profile bmu-qa-deploy | gunzip; done | jq -r '.Records[] | [.eventTime, .eventName, (.userIdentity.sessionContext.sessionIssuer.userName // .userIdentity.type), (.requestParameters.tableName // .requestParameters.key // ([.resources[]?.ARN | split("/") | last] | join(",")))] | @tsv'
  ```

  Expected, all by `bmu-qa-web` and at about the times you noted: a `PutItem` on `bmu-qa-audit` for Submit, another
  for Edit, and a `TransactWriteItems` for Delete, whose tables include `bmu-qa-audit`. Nothing only from another
  table, and nothing from `staging/`. (Audit files, under `audit/`, are written only for large runs and deletions, so
  there may be none.) The output names roles and tables only; if you paste it anywhere, check it has no account number.

  Some audit entries are written in a transaction with the change they describe: a job's or a document's deletion
  (`Storage.audit_once`, `delete_row_if_unchanged`) and a finished run (`finish_run`). So whoever searches the trail
  for writes to the audit table must look for `TransactWriteItems` as well as `PutItem`.

  (Passed, 16 December 2026: exactly three records, all by `bmu-qa-web`: `PutItem` on `bmu-qa-audit` at 20:25:55 and
  20:26:15 UTC, and `TransactWriteItems` at 20:26:35. The command then printed no table for the transaction; it has
  since been changed to take the table from the event's `resources`, tried only on made-up records, and to read only
  the `.json.gz` log files.)
- [x] **6. Log file validation (optional).** Signed in with your RTL-Developer profile (the deployer has no
  `cloudtrail:ListPublicKeys`), check that no log file was changed or removed since step 2:

  ```bash
  p=$(aws configure list-profiles | grep '^RTL-Developer-')
  ```

  ```bash
  aws cloudtrail validate-logs --profile "$p" --trail-arn "$(aws cloudtrail describe-trails --profile "$p" --trail-name-list bmu-qa-audit --query 'trailList[0].TrailARN' --output text)" --start-time <step 2's time, e.g. 2026-12-04T17:00:00Z>
  ```

  Expected: every digest file and log file `valid`, and no `INVALID`. An `AccessDenied` on reading the bucket means
  the RTL-Developer permission set can't read it: skip this step and note it. (Passed, 17 December 2026, from
  2026-12-16T20:30:00Z: 24 of 24 digest files and 1 of 1 log file valid. The RTL-Developer permission set could read
  the bucket. Two more `ucb-qa` deploys that day, at `a62f6fc` and `63a6c69`, left the trail unchanged, and it
  recorded that day's audit writes, all by `bmu-qa-web`.)
- [x] **7. Leave it on, or turn it off.** It costs little (the audit writes are few). To turn it off,
  `./bmu aws settings set --env ucb-qa AUDIT_TRAIL false` and run the Deploy workflow: its plan destroys the trail
  and its bucket (8 to destroy; the bucket is emptied first, since `ucb-qa` doesn't protect its data). (Left on.)

### On production (passed 17 December 2026; MON-17)

The same steps on `ucb-prod`, where `PROTECT_DATA` and `AUDIT_OBJECT_LOCK` are on, so the trail's bucket also has
Object Lock: every log file is kept for a year in governance mode, and the bucket can't be emptied before then
(deploy/README.md, `AUDIT_OBJECT_LOCK`). Production's deployer, `rtl-BmuProdDeployer`, is Operations' only, so the
checks below use your RTL-Developer profile, which can read the trail and its bucket.

**Check the settings before the deploy.** Production's first deploy after the trail was merged (17 December 2026, at
`63a6c69`, for another change) ran without it: `AUDIT_TRAIL` hadn't been set in production's settings, and nobody
noticed that its plan showed `audit_trail_bucket = ""`. Before a deploy meant to add the trail, read production's
settings (`rtl-BmuProdSettings` may use `ssm:GetParameters`, not `GetParameter`):

```bash
aws ssm get-parameters --profile <the rtl-BmuProdSettings profile> --region us-west-2 --names /bmu-prod/settings/all --query 'Parameters[0].Value' --output text | grep -E '^(AUDIT_TRAIL|AUDIT_OBJECT_LOCK|PROTECT_DATA)='
```

and in the plan, look for `aws_cloudtrail.audit[0] will be created`: an empty `audit_trail_bucket` means the trail is
off.

- [x] **P1. Prerequisites.** Operations re-attached parts 2 and 3 of production's deployer policy (10 December 2026)
  and applied production's pipeline root again (16 December 2026: 0 added, 2 changed). Production's settings had
  `PROTECT_DATA="true"` and `AUDIT_OBJECT_LOCK="true"` and no `AUDIT_TRAIL`, and the staging bucket's Object Lock
  was `Enabled` with no default rule (`aws s3api get-object-lock-configuration`). (Checked 17 December 2026.)
- [x] **P2. Turn it on and deploy.** `./bmu aws settings set --env ucb-prod AUDIT_TRAIL true`, as
  `rtl-BmuProdSettings`; then `ucb-qa` at the same commit first (production takes only a commit `ucb-qa` ran), then
  production's Deploy workflow, which Operations approves. Expected, in production's plan: 11 to add, 2 to change,
  2 to destroy: the 8 resources of step 2 and `aws_s3_bucket_object_lock_configuration.audit_trail[0]`
  (`Enabled`, `GOVERNANCE`, 365 days), with `force_destroy = false` on the bucket, and the new image's two task
  definitions and the services using them. (Passed, 17 December 2026: `ucb-qa` run 50162864167 at `f5013b6`, the image
  only and the trail unchanged; production run 50165684616 at `f5013b6`, its plan and apply exactly as expected, with
  no `AccessDenied`.)
- [x] **P3. The trail is logging.** As step 3, with `--name bmu-prod-audit`. (Passed, 17 December 2026: logging, no
  delivery or digest error, its first digest file a minute after it was made, and the two selectors.)
- [x] **P4. Make some audit entries.** As step 4. In production, first check the Job queue's next run time is hours
  away, give the job a name that says it's a test, and set the document's handling to Media only (no object), so that
  even a run would make no Object; never choose Run now. (Done, 17 December 2026, with one synthetic 64×64 PNG: the
  next run was at 7:00 PM; submitted, edited and deleted at 22:13 UTC; the job never ran.)
- [x] **P5. The trail recorded them.** As step 5, with `bmu-prod-audit-trail-`. Then check that a log file is locked:

  ```bash
  aws s3api get-object-retention --profile "$p" --bucket "$b" --key "$(aws s3api list-objects-v2 --profile "$p" --bucket "$b" --prefix AWSLogs/ --query 'Contents[?contains(Key, `/CloudTrail/`) && ends_with(Key, `.json.gz`)] | [0].Key' --output text)"
  ```

  Expected: `"Mode": "GOVERNANCE"` and a `RetainUntilDate` a year after the file was written. (Passed, 17 December
  2026: exactly three records, all by `bmu-prod-web`: `PutItem` on `bmu-prod-audit` at 22:13:25 and 22:13:30 UTC, and
  `TransactWriteItems` on `bmu-prod-audit` and `bmu-prod-jobs` at 22:13:39; the log file is under `GOVERNANCE`
  retention until 17 December 2027.)
- [x] **P6. Log file validation.** As step 6, with `bmu-prod-audit`, after the next digest file. (Passed, 17 December
  2026, from 21:55 UTC: 1 of 1 digest file and 2 of 2 log files valid.)

## 50. PAHMA's ETL sensitivity rules, the ucb-qa smoke test (passed 17 December 2026)

The `ucb-qa` deploy of `main` at a62f6fc, which brings PR 243: PAHMA's sensitivity rules follow the public portal
ETL's own tests, with the place hierarchy read through `placeauthorities` and `relations` (MON-93). These checks run in
the app at `ucb-qa`, against PAHMA QA, with a synthetic JPEG (a colour gradient, not a collection image). Production's
deploy waits until they pass.

- [x] **1. The deploy.** The web app and the worker run image a62f6fc387a3, PAHMA's read-only account is set, the
  audit trail logs, and `/api/health` answers 200. (Passed, 17 December 2026.)
- [x] **2. A draft as staff.** Sign in with your own PAHMA QA account and make a draft with one synthetic JPEG for
  each of two objects:
  - the Arizona-site object from section 14 (2-68512). Expected: not protected, Public portal "Public", and no
    "protected in case" warning;
  - an object from a US site with a charm stone, burial or the like in its record (1-69768: a California object
    whose object class is Charmstones). Expected: Protected, Public portal "Hidden: object sensitive", and the reason
    names the US-site rule.

  (Passed, 17 December 2026: both as expected. The Arizona document's one warning was that a Media record with ID
  2-68512 already exists, which has nothing to do with sensitivity. 1-69768 matched through the record's text
  (its object class), not its first object name.)
- [x] **3. The same draft as an intern.** Open the draft to interns, then sign in as a PAHMA QA account with
  BMU_Intern. Expected: the intern can edit the draft; the lookups go through the read-only account with no error;
  the Arizona document is Public, and its existing-Media warning names no CSID; the US-site document is Protected
  and hidden, with the reason "marked sensitive in CollectionSpace" (not the rule) and no thumbnail. (Passed,
  17 December 2026.)
- [x] **4. Submit, Edit and Delete, as staff.** Submit the draft before the queue's run time: it waits in the Job
  queue for the next run. Edit it ("Edit anyway"): it goes back to Drafts with its documents, still protected, and
  the Drafts list shows the 7-day expiry of a draft with protected files. Delete it: it is gone from Drafts, and the
  confirmation says it created nothing in CollectionSpace. (Passed, 17 December 2026: submitted at 12:13 PM for the
  7:00 PM run, moved back and deleted before it; the job then answers 404, and nothing was created in PAHMA QA.)

## 51. No 502s from idle connections, on ucb-qa, then ucb-prod (steps 1 and 2 passed, 23 December 2026; step 3 from 30 December 2026: 5 minutes; MON-119)

What it does: the web app now keeps an idle connection from the load balancer open for 130 seconds, longer than the
load balancer's 120. Before, it closed it after 5, and a request sent at that moment could get a `502`. Only the image's
start command changes; the Terraform file changes only in a comment. That the app's value stays the longer one is
*Automated* (`test_the_app_keeps_idle_connections_longer_than_the_load_balancer`).

- [x] **1. ucb-qa.** Deploy `main` with the pipeline. Expected: the plan replaces only the two task definitions and
  updates their services, the apply succeeds, and these pass:

  ```bash
  python3 scripts/smoke_check.py https://bmu-qa.cspace.berkeley.edu --museum pahma
  ./bmu test-readonly https://bmu-qa.cspace.berkeley.edu
  ```

  (Passed, 23 December 2026, at b4a2202: 2 added, 2 changed, 2 destroyed; every smoke check and all 8 read-only tests
  passed. A test job with a JPEG and a TIFF also completed, in PAHMA QA.)
- [x] **2. ucb-prod**, the same commit, approved by Operations. Expected: the same, with
  `https://bmu.cspace.berkeley.edu`. Only these read-only checks: never a test job. Note the time. (Passed,
  23 December 2026, at b4a2202: the same results, with no test job. The apply finished at 11:46 AM Pacific.)
- [ ] **3. A week later, production's 502s.** In CloudWatch › Metrics › ApplicationELB › Per AppELB Metrics, choose
  `HTTPCode_ELB_502_Count` for `bmu-prod`, with the statistic Sum, from the time of step 2 (23 December 2026,
  11:46 AM Pacific). Expected: no data, or none outside a deploy.

## 52. The alarms, on ucb-qa, then ucb-prod (not started: waits for Operations' policy change; about 30 minutes; MON-154)

What it does: four alarms email one address when the web app or the worker is down, a job's run fails, or CollectionSpace
refuses an account (design: Deploys, Alarms). *Automated*: which runs and refusals count, the log lines against the
alarms' own patterns, that no line names a person or file, the policy's limits, and what `./bmu aws status` says
(`backend/tests/test_alarms.py`, `terraform test`). By hand: that AWS accepts it and the emails arrive.

- [ ] **1. Before anything else, a deploy without `ALERT_EMAIL`.** Expected: the plan has no alarm, topic or key, only
  the new image's task definitions and services; `./bmu aws status` says "Alarms: none".
- [ ] **2. Turn them on in ucb-qa**, once Operations has attached the new parts 2 and 3 to QA's deployer and the pipeline
  root has been applied again (deploy/README.md, `ALERT_EMAIL`). Expected: the plan adds the topic, its key, alias and
  subscription, 4 alarms and 3 log metric filters, and changes nothing else; the apply succeeds.
- [ ] **3. Confirm the address.** `./bmu aws status` first says NOT CONFIRMED; open the link in AWS's email. Expected:
  status then says "Alarms: emailed to" the address.
- [ ] **4. Each alarm's email.** Set each of the four off by hand (deploy/README.md, `ALERT_EMAIL`). Expected: one email
  each, whose description says what to do, and none when it clears.
- [ ] **5. A real failed run.** In ucb-qa, submit a one-document test job and deploy, or stop the worker's task, while it
  runs. Expected: the job is Failed ("worker stopped") and *run-failed* emails within about 10 minutes;
  *cspace-refused* doesn't.
- [ ] **6. Pause and resume ucb-qa.** Leave it paused for at least 15 minutes. Expected: no email while it is
  paused, nor in the 15 minutes after it resumes.
- [ ] **7. ucb-prod**, with production's own policy parts: steps 2 to 4 only. Never a test job there, and never stop its
  worker.

## 54. Name searches and link buttons, on ucb-qa, then ucb-prod (passed 31 December 2026; MON-181)

Automated: the messages and the hint (`frontend/src/__tests__/components.test.ts`) and when a list counts as cut off
(`backend/tests/test_permissions.py`). By hand: the real servers' limits. Only reads: no draft is
saved and no job is run.

- [x] **1. A list that is cut off.** In Create / edit job, type `john` in Creator. Expected: "Showing the first … matching terms;
  there may be more. Continue typing to narrow the results." If it says "… found" instead, count the persons: QA's
  limit differs from `max_terms` in `backend/bmu/tenants/pahma.yaml`. (Passed on both, ucb-qa at 63123bc and
  ucb-prod at 1717f92: "Showing the first 109 matching terms", 100 of them persons, so both servers' limit is 100.)
- [x] **2. The start of a name.** Type `smith`, then `*smith`. Expected: the first shows how to search anywhere in a
  name; the second also finds persons whose last name is Smith, and doesn't show the hint.
  (Passed on both: `smith` finds 12 organizations and no persons; `*smith` at least 100 persons.)
- [x] **3. Link buttons.** Expand all and Collapse all in Drafts, Job queue and Finished jobs. Expected: easy to press
  on a phone, and nothing on the page looks out of line. (Passed in Finished jobs, 24 pixels tall on both, and at phone
  size on ucb-qa. Drafts and Job queue were empty, so theirs, which have the same style, weren't seen.)

## Not tests, but still open

- The design doc's Open questions and findings, in particular its "Blocking production" and "Before going live" items.
