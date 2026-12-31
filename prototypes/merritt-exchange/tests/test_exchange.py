"""The whole exchange over HTTP: the worker, the fake Merritt and the callback endpoint, each on its own port."""
from datetime import timedelta

import httpx
import pytest
from merritt_poc.fake_merritt import Behavior, format_state
from merritt_poc.local import BUCKET, CALLBACK_LOGIN, SUBMIT_LOGIN, TIFF_FOLDER, now, require_local
from merritt_poc.worker import Worker

A, B = "JEPS1.TIF", "JEPS2.TIF"


def add(x, *images, title="A title"):
    for image in images:
        x.worker.add_tiff(image, b"II*\0 made-up TIFF " + image.encode(), title)


def results(x):
    return [m["result"] for m in x.ledger.all_messages()]


def send(x, job_id="jid-1", **fields):
    """A callback made by hand, with the right login, then processed."""
    state = {"jobID": job_id, "jobStatus": "COMPLETED", "localID": A, "primaryID": "ark:/99999/fk4aaaa"} | fields
    status = x.merritt.send_callback(job_id, format_state("job", "jobState", state, "json"))
    x.worker.process_messages()
    return status


def submitted_without_callback(x, *images):
    x.merritt.behaviors = {i: {Behavior.LOST} for i in images}
    add(x, *images)
    x.settle()


# ---- the normal path ---------------------------------------------------------------------------------------------
def test_images_are_confirmed_with_their_arks(x):
    add(x, A, B)
    x.settle()
    for image in (A, B):
        entry = x.ledger.get(image)
        assert entry["state"] == "CONFIRMED"
        assert entry["ark"] == x.merritt.objects[image]["ark"]
        assert entry["attempts"][0]["outcome"] == "accepted" and entry["attempts"][0]["batchId"].startswith("bid-")
    assert len(x.merritt.batches) == 1 and len(x.merritt.callbacks) == 2
    assert x.worker.submit_waiting() == 0                   # nothing is sent twice


def test_a_long_list_goes_in_several_manifests(x):
    x.worker.manifest_size = 2
    add(x, A, B, "JEPS3.TIF")
    assert [x.worker.submit_waiting() for _ in range(3)] == [2, 1, 0]


@pytest.mark.parametrize("title", ["Carex | sp. nov.", "two\nlines", "1234", "Ñandú <b> & \"q\"", ""])
@pytest.mark.parametrize("form", ["json", None])
def test_awkward_titles_get_through(x, title, form):
    x.worker.notification_format = form
    add(x, A, title=title)
    x.settle()
    assert x.state(A) == "CONFIRMED"


# ---- the message's format ----------------------------------------------------------------------------------------
@pytest.mark.parametrize(("asked", "profile", "xml"), [("json", None, False), (None, None, True), (None, "json", False),
                                                       ("json", "xml", False)])
def test_json_and_xml_are_both_understood(x, asked, profile, xml):
    x.worker.notification_format, x.merritt.profile_format = asked, profile
    add(x, A)
    x.settle()
    (message,) = x.ledger.all_messages()
    assert bytes(message["body"]).startswith(b"<?xml") is xml
    assert message["contentType"] == "application/json"     # whichever it is
    assert x.state(A) == "CONFIRMED"


@pytest.mark.parametrize("with_date", [False, True])
def test_a_completion_date_is_not_needed(x, with_date):
    x.merritt.behaviors = {A: {Behavior.COMPLETION_DATE} if with_date else set()}
    add(x, A)
    x.settle()
    assert (b"completionDate" in bytes(x.ledger.all_messages()[0]["body"])) is with_date
    assert x.ledger.get(A)["confirmedAt"]


def test_local_id_with_an_earlier_name(x):
    x.merritt.behaviors = {A: {Behavior.EARLIER_NAME}}
    add(x, A)
    x.settle()
    assert x.state(A) == "CONFIRMED"


# ---- failures at Merritt -----------------------------------------------------------------------------------------
def test_a_failed_job_keeps_no_ark_and_can_be_sent_again(x):
    x.merritt.behaviors = {A: {Behavior.FAIL}}
    add(x, A)
    x.settle()
    entry = x.ledger.get(A)
    assert entry["state"] == "FAILED" and "ark" not in entry and "simulated failure" in entry["note"]
    assert b"ark:/" in bytes(x.ledger.all_messages()[0]["body"])            # the message did hold one
    x.merritt.behaviors = {}
    assert x.worker.resubmit(A)
    x.settle()
    assert x.state(A) == "CONFIRMED" and len(x.ledger.get(A)["attempts"]) == 2


def test_a_damaged_tiff_fails_the_checksum(x):
    x.merritt.behaviors = {A: {Behavior.CORRUPT}}
    add(x, A, B)
    x.settle()
    assert (x.state(A), x.state(B)) == ("FAILED", "CONFIRMED")
    assert "checksum mismatch" in x.ledger.get(A)["note"] and A not in x.merritt.objects


def test_one_unreachable_tiff_silences_the_whole_manifest(x):
    x.merritt.behaviors = {A: {Behavior.UNREACHABLE}}
    add(x, A, B)
    x.settle()
    assert x.merritt.callbacks == [] and [b["status"] for b in x.merritt.batches.values()] == ["FAILED"]
    assert x.worker.check_overdue(now() + timedelta(seconds=5)) == [A, B]
    x.merritt.behaviors = {}
    assert x.worker.resubmit(A) and x.worker.resubmit(B)
    x.settle()
    assert x.state(A) == x.state(B) == "CONFIRMED"


def test_merritt_staff_can_rerun_a_failed_job(x):
    submitted_without_callback(x, A)
    send(x, jobStatus="FAILED", jobStatusMessage="disk full")
    assert x.state(A) == "FAILED"
    send(x)
    assert x.state(A) == "CONFIRMED" and x.ledger.get(A)["note"] == ""


# ---- submitting --------------------------------------------------------------------------------------------------
def test_merritt_down_then_back(x):
    x.merritt_server.stop()
    add(x, A)
    x.worker.submit_waiting()
    entry = x.ledger.get(A)
    assert entry["state"] == "WAITING" and entry["attempts"][0]["outcome"] == "not accepted"
    x.merritt_server.start()
    x.settle()
    assert x.state(A) == "CONFIRMED"


def test_waits_longer_after_each_refusal(x):
    x.worker.retry_after = timedelta(minutes=5)
    x.merritt.answer_with = 503
    add(x, A)
    start = now()
    assert x.worker.submit_waiting(start) == 1
    assert x.worker.submit_waiting(start + timedelta(minutes=4)) == 0
    assert x.worker.submit_waiting(start + timedelta(minutes=6)) == 1
    assert x.worker.submit_waiting(start + timedelta(minutes=12)) == 0      # ten minutes this time
    assert x.worker.submit_waiting(start + timedelta(minutes=17)) == 1


def test_a_refused_manifest_is_held_for_a_person(x):
    x.worker.login = ("prototype-submitter", "wrong")
    add(x, A)
    x.settle()
    assert x.state(A) == "HELD" and "401" in x.ledger.get(A)["note"]
    x.worker.login = SUBMIT_LOGIN
    assert x.worker.resubmit(A)
    x.settle()
    assert x.state(A) == "CONFIRMED"


@pytest.mark.parametrize("status", [500, 502, 504])
def test_an_unclear_answer_is_never_sent_again_by_itself(x, status):
    x.merritt.answer_with = status
    add(x, A)
    x.settle()
    assert x.state(A) == "SUBMITTED" and x.worker.submit_waiting() == 0
    send(x)                                                                 # Merritt had it after all
    assert x.state(A) == "CONFIRMED"


def test_a_lost_answer_is_never_sent_again_by_itself(x):
    def lose_the_answer(request):
        raise httpx.ReadTimeout("lost", request=request)
    x.worker.http = httpx.Client(transport=httpx.MockTransport(lose_the_answer))
    add(x, A)
    assert x.worker.submit_waiting() == 1
    assert x.state(A) == "SUBMITTED" and "answer lost" in x.ledger.get(A)["attempts"][0]["outcome"]
    assert x.worker.submit_waiting() == 0


def test_a_callback_that_beats_the_answer(x):
    """The callback is processed while the worker is still waiting for the answer to its submission."""
    def answer(request):
        assert x.state(A) == "SUBMITTING"
        send(x)
        return httpx.Response(200, content=format_state("bat", "batchState", {"batchID": "bid-1", "batchStatus": "QUEUED"},
                                                        "json"))
    x.worker.http = httpx.Client(transport=httpx.MockTransport(answer))
    add(x, A)
    x.worker.submit_waiting()
    entry = x.ledger.get(A)
    assert entry["state"] == "CONFIRMED" and entry["attempts"][0]["batchId"] == "bid-1"


def test_a_worker_that_stops_while_submitting(x, monkeypatch):
    add(x, A)
    monkeypatch.setattr(x.worker, "_send", lambda *args: None)
    x.worker.submit_waiting()
    assert x.state(A) == "SUBMITTING"
    assert x.worker.check_overdue(now() + timedelta(seconds=5)) == [A]      # found, not forgotten


def test_a_missing_or_changed_tiff_is_held(x):
    add(x, A, B, "JEPS3.TIF")
    x.s3.delete_object(Bucket=BUCKET, Key=TIFF_FOLDER + A)
    x.s3.put_object(Bucket=BUCKET, Key=TIFF_FOLDER + B, Body=b"something else")
    x.settle()
    assert [x.state(i) for i in (A, B, "JEPS3.TIF")] == ["HELD", "HELD", "CONFIRMED"]


# ---- confirmations -----------------------------------------------------------------------------------------------
def test_a_duplicate_callback_changes_nothing(x):
    x.merritt.behaviors = {A: {Behavior.DUPLICATE}}
    add(x, A)
    x.settle()
    before = x.ledger.get(A)
    (message,) = x.ledger.all_messages()
    assert message["timesReceived"] == 2
    send(x, primaryID=before["ark"], job_id="jid-2")                        # the same news in other words
    assert x.ledger.get(A) == before and "already confirmed" in results(x)


def test_a_message_processed_twice(x):
    """The worker stopped after updating the image and before marking the message as done."""
    add(x, A)
    x.settle()
    before = x.ledger.get(A)
    x.ledger.messages.update_item(Key={"id": x.ledger.all_messages()[0]["id"]}, UpdateExpression="REMOVE #r",
                                  ExpressionAttributeNames={"#r": "result"})
    x.worker.process_messages()
    assert x.ledger.get(A) == before


def test_late_and_missing_callbacks(x):
    submitted_without_callback(x, A, B)
    assert x.worker.check_overdue() == []
    assert not x.worker.resubmit(A)                                         # too early: Merritt may still answer
    later = now() + timedelta(seconds=5)
    assert x.worker.check_overdue(later) == [A, B]
    assert x.worker.check_overdue(later) == []                              # one alarm each
    send(x)
    assert x.state(A) == "CONFIRMED" and not x.overdue(A) and x.overdue(B)


def test_a_late_callback_after_asking_again(x):
    submitted_without_callback(x, A)
    x.worker.check_overdue(now() + timedelta(seconds=5))
    assert x.worker.resubmit(A)
    send(x)
    assert x.state(A) == "CONFIRMED" and x.worker.submit_waiting() == 0


def test_a_confirmed_image_stays_confirmed(x):
    add(x, A)
    x.settle()
    before = x.ledger.get(A)
    send(x, "jid-2", jobStatus="FAILED")
    send(x, "jid-3", primaryID="ark:/99999/fk4other")
    assert x.ledger.get(A) == before and not x.worker.resubmit(A)
    assert results(x)[1:] == ["ignored: FAILED, but the image is already confirmed",
                              "refused: already confirmed with a different ARK"]


@pytest.mark.parametrize("change", [{"localID": "JEPS999.TIF"}, {"localID": ""}, {"localID": f"{A}; {B}"},
                                    {"primaryID": ""}, {"primaryID": "javascript:alert(1)"}, {"jobStatus": "PENDING"},
                                    {"jobID": "jid-other"}, {"hashValue": "0" * 64}])
def test_messages_that_are_refused(x, change):
    submitted_without_callback(x, A, B)
    assert send(x, **change) == 200                                         # saved, whatever it says
    assert results(x)[0].startswith("refused")
    assert x.state(A) == x.state(B) == "SUBMITTED"


def test_an_image_not_submitted_yet_cannot_be_confirmed(x):
    add(x, A)
    send(x)
    x.merritt_server.stop()
    x.worker.submit_waiting()                                               # and Merritt never got it
    send(x, "jid-2")
    assert x.state(A) == "WAITING" and set(results(x)) == {"refused: not an image we submitted"}


@pytest.mark.parametrize("body", [b"", b"hello", b"[1]", b"{}", b'{"job:jobState": 3}', b'{"other": {}}', b"\xff\xfe",
                                  b"<a", b"<a/>", b"[" * 50000,
                                  b'<!DOCTYPE a [<!ENTITY b "c">]><jobState><localID>&b;</localID></jobState>'])
def test_unreadable_messages_are_kept_and_stop_nothing(x, body):
    assert x.merritt.send_callback("jid-1", body) == 200
    submitted_without_callback(x, A)
    send(x, "jid-2")
    assert x.state(A) == "CONFIRMED"
    first = x.ledger.all_messages()[0]
    assert bytes(first["body"]) == body and first["result"].startswith("refused: ")


# ---- the callback endpoint ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("login", [None, ("prototype-merritt", "wrong"), ("", "")])
def test_the_login_is_required(x, login):
    answer = httpx.post(x.callback_url + "/mc/jid-1", content=b"{}", auth=login, trust_env=False)
    assert answer.status_code == 401 and x.ledger.all_messages() == []


@pytest.mark.parametrize("header", ["Basic", "Basic !!!", "Basic YQ", "Bearer x", "Basic /////w=="])
def test_odd_login_headers(x, header):
    answer = httpx.post(x.callback_url + "/mc/jid-1", headers={"Authorization": header}, trust_env=False)
    assert answer.status_code == 401


def test_nothing_else_is_served(x):
    for method, path, status in (("GET", "/mc/jid-1", 405), ("POST", "", 404), ("POST", "/mc/a%20b", 404)):
        assert httpx.request(method, x.callback_url + path, auth=CALLBACK_LOGIN, trust_env=False).status_code == status
    for path in ("/", "/docs", "/openapi.json"):
        assert httpx.get(x.callback.url + path, trust_env=False).status_code == 404


def test_a_huge_message_is_refused(x):
    answer = httpx.post(x.callback_url + "/mc/jid-1", content=b"x" * 70_000, auth=CALLBACK_LOGIN, trust_env=False)
    assert answer.status_code == 413 and x.ledger.all_messages() == []


def test_an_endpoint_that_is_down_is_tried_four_times(x):
    x.callback.stop()
    add(x, A)
    x.settle()
    assert x.merritt.callbacks == [{"image": A, "tries": 4, "status": None}]
    assert x.worker.check_overdue(now() + timedelta(seconds=5)) == [A]


def test_an_endpoint_that_cannot_save_is_not_tried_again(x):
    x.ledger.messages.delete()
    add(x, A)
    x.worker.submit_waiting()
    x.merritt.wait()
    assert x.merritt.callbacks == [{"image": A, "tries": 1, "status": 500}]
    assert x.worker.check_overdue(now() + timedelta(seconds=5)) == [A]


# ---- staying local, names and the page ---------------------------------------------------------------------------
@pytest.mark.parametrize("url", ["https://merritt.example.org/object/update", "http://localhost.example.org/",
                                 "http://localhost@example.org/", "example.org"])
def test_only_this_machine(x, url):
    with pytest.raises(ValueError, match="only talks to this machine"):
        require_local(url)
    with pytest.raises(ValueError, match="only talks to this machine"):
        Worker(x.ledger, x.s3, url, SUBMIT_LOGIN)


@pytest.mark.parametrize("image", ["", "a;b.TIF", "a|b.TIF", "../a.TIF", "a b.TIF", "a\n.TIF"])
def test_names_that_could_confuse_merritt(x, image):
    with pytest.raises(ValueError, match="not a usable image name"):
        x.worker.add_tiff(image, b"x")


def test_an_image_is_added_once(x):
    add(x, A)
    with pytest.raises(ValueError, match="already in the ledger"):
        x.worker.add_tiff(A, b"other")
    x.settle()
    assert x.state(A) == "CONFIRMED"


def test_the_page_shows_the_ledger_as_text(x):
    submitted_without_callback(x, A)
    send(x, jobStatus="FAILED", jobStatusMessage="<script>alert(1)</script>")
    page = httpx.get(x.page.url, trust_env=False).text
    assert A in page and "&lt;script&gt;" in page and "<script>" not in page
