"""Protected files (design: Protected files): set automatically from the linked Object's sensitivity."""
import pytest
from bmu.sensitivity import PlacesUnreadable, evaluate, hides_document
from bmu.storage import now
from bmu.tenant import load_tenant


def new_job(api, name="Protected test"):
    return api.post("/api/jobs", json={"name": name}).json()["id"]


def by_file(rows):
    return {r["file"]: r for r in rows}


PAHMA_OBJECT = ('<document name="collectionobjects">'
                '<ns2:collectionobjects_common xmlns:ns2="http://collectionspace.org/services/collectionobject">'
                '<objectNumber>BMU-DEMO-007</objectNumber>{common}</ns2:collectionobjects_common>'
                '<ns2:collectionobjects_pahma xmlns:ns2="http://collectionspace.org/services/collectionobject/local/pahma">'
                '{pahma}</ns2:collectionobjects_pahma><ns2:collectionobjects_anthropology '
                'xmlns:ns2="http://collectionspace.org/services/collectionobject/domain/anthropology">{anthropology}'
                '</ns2:collectionobjects_anthropology><ns2:collectionobjects_nagpra '
                'xmlns:ns2="http://collectionspace.org/services/collectionobject/domain/nagpra">{nagpra}'
                '</ns2:collectionobjects_nagpra></document>')
TERM = "urn:cspace:pahma.cspace.berkeley.edu:vocabularies:name({vocabulary}):item:name({key})'{name}'"
PLACE = "urn:cspace:pahma.cspace.berkeley.edu:placeauthorities:name(place):item:name({key})'{name}'"
# The place hierarchies these tests' places have, root first (on a tenant, CSpaceClient.broader_places walks them).
HIERARCHIES = {
    "Alameda County, California": ["The Americas", "North America", "United States", "California",
                                   "Alameda County, California"],
    "Cusco, Peru": ["The Americas", "South America", "Peru", "Cusco, Peru"],
}
CULTURALLY = "culturally sensitive object"
US_SITE = "object from a US site with burial, charm stone, human remains or funerary objects in its record"


def places(ref_name):
    return HIERARCHIES[ref_name.rsplit("'", 2)[1]]


def pahma_object(status="", department="", place="", usage=(), names=(), description="", restriction=None, nagpra=""):
    """An Object record in PAHMA's shape: text fields in collectionobjects_common, refNames in collectionobjects_pahma,
    access limitations in collectionobjects_anthropology, NAGPRA fields in collectionobjects_nagpra."""
    common = ("".join(f"<objectNameList><objectNameGroup><objectName>{n}</objectName></objectNameGroup></objectNameList>"
                      for n in names)
              + (f"<briefDescriptions><briefDescription>{description}</briefDescription></briefDescriptions>"
                 if description else "")
              + "".join(f"<usageGroupList><usageGroup><usage>{u}</usage></usageGroup></usageGroupList>" for u in usage))
    pahma = ((f"<pahmaObjectStatusList><pahmaObjectStatus>{TERM.format(vocabulary='pahmaObjectStatuses', key='s1', name=status)}"
              "</pahmaObjectStatus></pahmaObjectStatusList>" if status else "")
             + (f"<pahmaTmsLegacyDepartment>{TERM.format(vocabulary='pahmaTmsLegacyDepartments', key='d1', name=department)}"
                "</pahmaTmsLegacyDepartment>" if department else "")
             + (f"<pahmaFieldCollectionPlaceList><pahmaFieldCollectionPlace>{PLACE.format(key='p1', name=place)}"
                "</pahmaFieldCollectionPlace></pahmaFieldCollectionPlaceList>" if place else ""))
    anthropology = ("<accessRestrictionGroupList><accessRestrictionGroup><accessRestrictionType>{}"
                    "</accessRestrictionType><accessRestrictionLevel>{}</accessRestrictionLevel>"
                    "</accessRestrictionGroup></accessRestrictionGroupList>".format(*restriction) if restriction else "")
    nagpra_part = (f"<nagpraCategories><nagpraCategory>{TERM.format(vocabulary='nagpraPahmaApplicabilities', key='n1', name=nagpra)}"
                   "</nagpraCategory></nagpraCategories>" if nagpra else "")
    return PAHMA_OBJECT.format(common=common, pahma=pahma, anthropology=anthropology, nagpra=nagpra_part).encode()


def test_a_culturally_sensitive_object_in_any_department_is_protected():
    """The public portal ETL withholds every document of an object whose status contains "culturally", whatever its
    department."""
    cfg = load_tenant("pahma").sensitivity
    for department in ("Human Remains", "Nonnative California (archaeology and ethnology)", ""):
        out = evaluate(cfg, pahma_object(status="culturally affiliated", department=department), places)
        assert out["protect"] == [CULTURALLY] and out["hides"] and out["hidesFor"] == [None]
    assert evaluate(cfg, pahma_object(status="accessioned", department="Human Remains"), places)["protect"] == []


def test_the_etl_doesnt_read_nagpra_fields_or_access_restrictions():
    """Neither the NAGPRA part nor access restrictions protect, and nothing gives a soft signal (PAHMA has no warn
    rule)."""
    cfg = load_tenant("pahma").sensitivity
    assert "warn" not in cfg
    for level in ("restriction", "preference"):
        out = evaluate(cfg, pahma_object(restriction=("displayVisualRestriction", level)), places)
        assert out == {"protect": [], "warn": [], "hides": False, "hidesFor": [], "placesUnread": []}
    assert evaluate(cfg, pahma_object(nagpra="sacred object"), places)["protect"] == []


def test_an_object_from_a_us_site_is_protected_by_the_etls_tests():
    """Its first field collection place, with its broader places, contains "United States"; then any of: the first
    usage contains "burial", the first object name a charm stone, the legacy department Associated Funerary Objects,
    or the record (except the NAGPRA part) one of the ETL's words. Only images are hidden."""
    cfg = load_tenant("pahma").sensitivity
    us, peru = "Alameda County, California", "Cusco, Peru"
    for kw in ({"usage": ["Burial offering"]}, {"names": ["Charm stone"]}, {"names": ["charmstone, fragment"]},
               {"department": "Associated Funerary Objects"}, {"description": "Found with human remains"},
               {"description": "a CHARM STONE, maybe"}, {"usage": ["ceremony", "unknown"], "description": "burial?",
                                                         "names": ["basket", "funerary"], "department": "Archives"}):
        out = evaluate(cfg, pahma_object(place=us, **kw), places)
        expected = [] if kw.get("department") == "Archives" else [US_SITE]
        assert out["protect"] == expected, kw
        if expected:
            assert out["hides"] and out["hidesFor"] == [["image/jpeg", "image/png", "image/tiff"]]
        assert evaluate(cfg, pahma_object(place=peru, **kw), places)["protect"] == [], kw
    # only the first usage and the first object name count, as in the ETL
    assert evaluate(cfg, pahma_object(place=us, usage=["ceremony", "burial"]), places)["protect"] == []
    assert evaluate(cfg, pahma_object(place=us, names=["basket", "charm stone"]), places)["protect"] == [US_SITE]  # record text
    # the record's text is read as the ETL's row is: display names of refNames, and no NAGPRA part
    assert evaluate(cfg, pahma_object(place=us, nagpra="Human Remains"), places)["protect"] == []
    assert evaluate(cfg, pahma_object(place=us, department="Human Remains"), places)["protect"] == [US_SITE]
    # both rules at once: each image is hidden for both reasons
    out = evaluate(cfg, pahma_object(status="culturally affiliated", place=us, usage=["burial"]), places)
    assert out["protect"] == [CULTURALLY, US_SITE] and out["hidesFor"] == [None, ["image/jpeg", "image/png", "image/tiff"]]


def test_a_rule_reading_broader_places_needs_a_place_lookup():
    cfg = load_tenant("pahma").sensitivity
    with pytest.raises(ValueError):
        evaluate(cfg, pahma_object(place="Cusco, Peru", usage=["burial"]))
    # an object with no field collection place never asks
    assert evaluate(cfg, pahma_object(usage=["burial"]), lambda ref: pytest.fail(ref))["protect"] == []


def test_a_failed_place_lookup_protects_in_case_and_cancels_no_other_rule():
    """When the place hierarchy can't be read, the US-site rule protects the document if its other conditions hold,
    without counting as hiding it; the "culturally" rule is decided as always. Other errors aren't caught."""
    cfg = load_tenant("pahma").sensitivity

    def unreadable(ref):
        raise PlacesUnreadable("forbidden")

    both = evaluate(cfg, pahma_object(status="culturally affiliated", place="Cusco, Peru", usage=["burial"]), unreadable)
    assert both["protect"] == [CULTURALLY, US_SITE] and both["hidesFor"] == [None] and both["placesUnread"] == ["forbidden"]
    burial = evaluate(cfg, pahma_object(place="Cusco, Peru", usage=["burial"]), unreadable)
    assert burial["protect"] == [US_SITE] and not burial["hides"] and burial["placesUnread"]
    # nothing else would make the object sensitive: the place doesn't matter, and the answer can be kept
    plain = evaluate(cfg, pahma_object(place="Cusco, Peru", usage=["ceremony"]), unreadable)
    assert plain["protect"] == [] and plain["placesUnread"] == []

    def broken(ref):
        raise RuntimeError("not a place lookup failure")

    with pytest.raises(RuntimeError):
        evaluate(cfg, pahma_object(place="Cusco, Peru", usage=["burial"]), broken)


def test_a_document_is_protected_in_case_when_the_places_cant_be_read(api, login, add_uploaded, fake):
    """An account that can't read place terms: 12-2001 (culturally) is decided as always; 12-2004 (US site, burial)
    is protected in case, with a warning, and asked again at the next check."""
    login()
    job = new_job(api)
    fake.perm_overrides["admin"] = {"placeauthorities": ""}
    add_uploaded(job, ["12-2001.jpg", "12-2004.jpg", "12-2005.jpg"])
    rows = by_file(api.post(f"/api/jobs/{job}/check").json()["rows"])
    assert rows["12-2001.jpg"]["protected"] == {"reason": CULTURALLY, "hides": True}
    for name in ("12-2004.jpg", "12-2005.jpg"):  # both are burial objects; the place decides, and it can't be read
        r = rows[name]
        assert r["protected"] == {"reason": US_SITE, "hides": False} and r["restricted"]
        assert any(c["level"] == "warn" and "protected in case" in c["text"] for c in r["checks"])
    fake.perm_overrides["admin"] = {}
    rows = by_file(api.post(f"/api/jobs/{job}/check").json()["rows"])
    assert rows["12-2004.jpg"]["protected"] == {"reason": US_SITE, "hides": True}
    assert rows["12-2005.jpg"]["protected"] is None
    assert not any("protected in case" in c["text"] for r in rows.values() for c in r["checks"])


def test_the_public_portal_shows_legacy_documentation_and_the_us_rule_hides_only_images():
    cfg = load_tenant("pahma").sensitivity
    culturally = evaluate(cfg, pahma_object(status="culturally affiliated"), places)
    us_site = evaluate(cfg, pahma_object(place="Alameda County, California", usage=["burial"]), places)
    assert hides_document(cfg, culturally, "", "12-2001_a.jpg", "image/jpeg")
    assert hides_document(cfg, culturally, "", "12-2001.pdf", "application/pdf")
    assert hides_document(cfg, us_site, "", "12-2004_a.tif", "image/tiff")
    assert not hides_document(cfg, us_site, "", "12-2004.pdf", "application/pdf")
    assert not hides_document(cfg, us_site, "", "12-2004.dng", "image/x-adobe-dng")
    for description, name in (("Catalog card, front", "12-2001_a.jpg"), ("HSR datasheet", "12-2001_b.jpg"),
                              ("Accession index page", "12-2001_c.jpg"), ("", "12-2001_ledger.jpg")):
        assert not hides_document(cfg, culturally, description, name, "image/jpeg")
        assert not hides_document(cfg, us_site, description, name, "image/jpeg")
    # a lookup kept from before hidesFor hides every document, as it did
    assert hides_document(cfg, {"protect": [CULTURALLY], "hides": True}, "", "x.pdf", "application/pdf")
    assert not hides_document(cfg, {"protect": ["x"], "hides": False, "hidesFor": []}, "", "x.jpg", "image/jpeg")


def test_the_rule_language():
    """Conditions in "any"; contains with a list; a refName compared by its display name, not its short identifier."""
    cfg = {"protect": [{"reason": "r", "all": [{"element": "a", "present": True}],
                        "any": [{"element": "b", "contains": ["x", "y"]}, {"element": "c", "equals": "Z"}]}]}
    assert evaluate(cfg, b"<d><a>1</a><b>no Y here</b></d>")["protect"] == ["r"]
    assert evaluate(cfg, b"<d><a>1</a><c>z</c></d>")["protect"] == ["r"]
    assert evaluate(cfg, b"<d><a>1</a><b>no</b></d>")["protect"] == []
    assert evaluate(cfg, b"<d><b>x</b></d>")["protect"] == []
    ref = b"<d><a>1</a><b>urn:cspace:x:vocabularies:name(v):item:name(xylophone1)'Drum'</b></d>"
    assert evaluate(cfg, ref)["protect"] == []


def test_documents_linked_to_sensitive_objects_are_protected(api, login, add_uploaded):
    """The simulator's sample Objects, one per test of PAHMA's public portal ETL (fakecspace 0.5.0)."""
    login()
    job = new_job(api)
    names = ["12-2001.jpg", "12-2002_a.jpg", "12-2003.jpg", "12-2004.jpg", "12-2005.jpg", "12-2006.jpg",
             "12-2007.jpg", "15-1234_1.jpg"]
    add_uploaded(job, names)
    rows = by_file(api.post(f"/api/jobs/{job}/check").json()["rows"])
    protected = {name for name in names if rows[name]["protected"]}
    assert protected == {"12-2001.jpg", "12-2002_a.jpg", "12-2004.jpg", "12-2006.jpg", "12-2007.jpg"}
    assert all(rows[name]["protected"]["hides"] for name in protected)
    assert rows["12-2002_a.jpg"]["protected"]["reason"] == "culturally sensitive object"
    assert "US site" in rows["12-2004.jpg"]["protected"]["reason"]
    # protected files default to Restricted; the others keep the tenant's default
    assert all(rows[name]["restricted"] == (name in protected) for name in names)
    assert any(c["level"] == "info" and c["text"].startswith("Protected file:") for c in rows["12-2001.jpg"]["checks"])
    # no soft signals at PAHMA: a display restriction is no longer a warning
    assert rows["12-2003.jpg"]["softSignals"] == [] and not any(c["level"] == "warn" for c in rows["12-2003.jpg"]["checks"])
    # users can't set or clear the flag
    plain = rows["15-1234_1.jpg"]
    assert api.patch(f"/api/jobs/{job}/rows/{plain['n']}", json={"protected": {"reason": "x"}}).status_code == 422
    # a protected draft expires after 7 days instead of 30
    j = api.get(f"/api/jobs/{job}").json()["job"]
    assert j["protectedCount"] == 5 and j["expiresAt"] < now() + 8 * 86400


def test_a_protected_document_the_portal_would_show_warns_when_made_public(api, login, add_uploaded):
    """A PDF of an object from a US site (the ETL replaces only its images) and a catalog card of a culturally
    sensitive object are protected but not hidden: unrestricting them warns, and the choice stands."""
    login()
    job = new_job(api)
    rows = by_file(add_uploaded(job, ["12-2004.pdf", "12-2001_card.jpg"]))
    api.patch(f"/api/jobs/{job}/rows/{rows['12-2001_card.jpg']['n']}", json={"description": "Catalog card"})
    checked = by_file(api.post(f"/api/jobs/{job}/check").json()["rows"])
    for name in ("12-2004.pdf", "12-2001_card.jpg"):
        assert checked[name]["protected"] and not checked[name]["protected"]["hides"] and checked[name]["restricted"]
        n = checked[name]["n"]
        r = api.patch(f"/api/jobs/{job}/rows/{n}", json={"restricted": False}).json()["row"]
        assert not r["restricted"] and r["protected"]
        assert any(c["level"] == "warn" and "would appear on the public portal" in c["text"] for c in r["checks"])
        r = api.post(f"/api/jobs/{job}/check", json={"rows": [n]}).json()["rows"][0]
        assert not r["restricted"]  # the automatic default doesn't override the user's choice
    # a hidden protected file needs no warning: the portal withholds it whatever its setting
    n = add_uploaded(job, ["12-2001_a.jpg"])[0]["n"]
    api.post(f"/api/jobs/{job}/check", json={"rows": [n]})
    r = api.patch(f"/api/jobs/{job}/rows/{n}", json={"restricted": False}).json()["row"]
    assert r["protected"]["hides"] and not any("would appear on the public portal" in c["text"] for c in r["checks"])


def test_changing_the_object_clears_the_flag_and_its_default(api, login, add_uploaded):
    login()
    job = new_job(api)
    n = add_uploaded(job, ["12-2001.jpg"])[0]["n"]
    assert api.post(f"/api/jobs/{job}/check").json()["rows"][0]["restricted"]
    r = api.patch(f"/api/jobs/{job}/rows/{n}", json={"obj": "12-5678"}).json()["row"]
    assert r["protected"] is None and not r["restricted"]
    assert api.get(f"/api/jobs/{job}").json()["job"]["protectedCount"] == 0
    r = api.patch(f"/api/jobs/{job}/rows/{n}", json={"handling": "mediaonly"}).json()["row"]
    assert r["protected"] is None


def test_restricted_reaches_collectionspace(api, login, add_uploaded, worker, fake):
    login()
    job = new_job(api)
    add_uploaded(job, ["12-2001.jpg"])
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    worker.tick()
    row = api.get(f"/api/jobs/{job}").json()["rows"][0]
    assert "<approvedForWeb>false</approvedForWeb>" in fake.media[row["result"]["steps"]["media"]["csid"]]["xml"]


def test_protected_uploads_are_removed_from_stopped_jobs_after_7_days(api, login, add_uploaded, worker, services, fail_on):
    login()
    job = new_job(api)
    add_uploaded(job, ["12-2001.jpg", "15-1234_1.jpg"])
    fail_on("media", status=401)  # the job stops before either document is uploaded
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    worker.tick()
    assert worker.sweep_protected_staged() == []  # not yet
    services.storage.update_job(job, {"finishedAt": now() - 8 * 86400})
    removed = worker.sweep_protected_staged()
    rows = by_file(api.get(f"/api/jobs/{job}").json()["rows"])
    assert removed == [(job, rows["12-2001.jpg"]["n"])]
    assert rows["12-2001.jpg"]["upload"] == {"s": "failed", "reason": "removed"}
    assert services.storage.head_object(rows["12-2001.jpg"]["s3Key"]) is None
    assert rows["15-1234_1.jpg"]["upload"]["s"] == "done"
    assert worker.sweep_protected_staged() == []  # once
    # fixing: the document asks for its file again, and Retry takes it
    api.post(f"/api/jobs/{job}/fix")
    r = api.post(f"/api/jobs/{job}/check").json()["rows"]
    assert any("removed this protected file" in c["text"] for c in by_file(r)["12-2001.jpg"]["checks"])
    ok = api.post(f"/api/jobs/{job}/rows/{rows['12-2001.jpg']['n']}/retry-upload", json={"name": "12-2001.jpg", "size": 3, "type": "image/jpeg"})
    assert ok.status_code == 200


def test_a_draft_with_protected_files_expires_after_7_days_even_if_they_are_excluded_or_its_sign_in_expired(
        api, login, add_uploaded, worker, services):
    """Design (Drafts, Expiry): 7 days if any of its documents is a protected file."""
    login()
    job = new_job(api)
    add_uploaded(job, ["12-2001_1.jpg", "15-1234_1.jpg"])
    api.post(f"/api/jobs/{job}/check")
    j = services.storage.get_job(job)
    assert j["protectedCount"] == 1 and j["expiresAt"] - j["lastSavedAt"] == pytest.approx(7 * 86400, abs=5)
    api.patch(f"/api/jobs/{job}/rows/1", json={"include": False})  # excluded: the BMU still holds the file
    api.post(f"/api/jobs/{job}/check")
    assert services.storage.get_job(job)["protectedCount"] == 1
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    services.storage.update_job(job, {"credentialExpires": 1})
    assert worker.sweep_expired_sign_ins() == [job]
    j = services.storage.get_job(job)
    assert j["status"] == "Draft" and j["expiresAt"] - now() == pytest.approx(7 * 86400, abs=5)


def test_a_running_job_past_the_sign_in_limit_loses_its_stored_sign_in(api, login, add_uploaded, worker, services):
    login()
    job = new_job(api)
    add_uploaded(job, ["15-1234_1.jpg"])
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    services.storage.update_job(job, {"status": "Running", "credentialExpires": 1})
    assert services.storage.get_credential(job)
    worker.sweep_expired_sign_ins()
    assert services.storage.get_credential(job) is None and services.storage.get_job(job)["status"] == "Running"


def test_an_excluded_protected_documents_upload_is_removed_from_a_completed_job_too(api, login, add_uploaded, worker, services):
    """An excluded document never uploads, so in a job that completes its staged file would wait 30 days."""
    login()
    job = new_job(api)
    rows = by_file(add_uploaded(job, ["12-2001.jpg", "15-1234_1.jpg"]))
    assert api.patch(f"/api/jobs/{job}/rows/{rows['12-2001.jpg']['n']}", json={"include": False}).status_code == 200
    assert api.post(f"/api/jobs/{job}/schedule").status_code == 200
    worker.tick()
    assert api.get(f"/api/jobs/{job}").json()["job"]["status"] == "Completed"
    key = rows["12-2001.jpg"]["s3Key"]
    assert services.storage.head_object(key) is not None and worker.sweep_protected_staged() == []  # not yet
    services.storage.update_job(job, {"finishedAt": now() - 8 * 86400})
    assert worker.sweep_protected_staged() == [(job, rows["12-2001.jpg"]["n"])]
    assert services.storage.head_object(key) is None
