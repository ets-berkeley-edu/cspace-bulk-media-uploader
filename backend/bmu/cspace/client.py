"""Minimal CollectionSpace REST client used by the web app (checks, autocomplete) and the worker.

Every call uses the signed-in user's own credentials (HTTP Basic), never a service account.
Calls were checked against the Lyrasis PAHMA QA tenant with scripts/check_cspace.py.
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field
from typing import IO, Callable, Iterable
from xml.etree.ElementTree import Element

import httpx
from defusedxml import ElementTree as SafeET

SERVICES = "/cspace-services/"


class CSpaceError(Exception):
    """A failed CollectionSpace request, with a failure code from the BMU's catalog."""

    def __init__(self, code: str, detail: str, status: int | None = None):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class CSpaceUnavailable(CSpaceError):
    """A request the client refused to send: the last requests in a row all failed (design: Job-level failures,
    five failed requests in a row stop the job). Nothing reached CollectionSpace."""

    def __init__(self, failures: int):
        super().__init__("unavailable", f"{failures} requests in a row to CollectionSpace failed; no further request was sent")


def _code_for_status(status: int) -> str:
    if status == 401:
        return "auth"
    if status == 403:
        return "forbidden"
    if status == 409:
        return "account_inactive"
    if status >= 500:
        return "server"
    return "unknown"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(el: Element, name: str) -> Iterable[Element]:
    return (c for c in el.iter() if _local(c.tag) == name)


def _items(root: Element) -> Iterable[Element]:
    """List results: <list-item>, or <relation-list-item> for relations (confirmed on QA)."""
    return (c for c in root.iter() if _local(c.tag).endswith("list-item"))


def _text(el: Element, name: str) -> str:
    for c in el.iter():
        if _local(c.tag) == name:
            return (c.text or "").strip()
    return ""


# CollectionSpace action letters (C)reate (R)ead (U)pdate (D)elete (L)ist
_ACTION_LETTER = {"CREATE": "C", "READ": "R", "UPDATE": "U", "DELETE": "D", "SEARCH": "L"}


@dataclass
class Permissions:
    """Actions per resource from accounts/0/accountperms, e.g. {"media": {"C", "R"}}."""

    resources: dict[str, set[str]] = field(default_factory=dict)

    def can(self, resource: str, action: str) -> bool:
        return action in self.resources.get(resource, set())

    def missing(self, required: dict[str, str]) -> list[tuple[str, str]]:
        """The (resource, action letter) pairs of `required` (resource -> letters, e.g. {"media": "CRU"}) that
        this account lacks, in the order given."""
        return [(res, a) for res, letters in required.items() for a in letters if not self.can(res, a)]

    @property
    def summary(self) -> dict[str, bool]:
        return {
            # The file goes through media/{csid}/blob, so only media permissions apply (no blobs permission).
            "media": self.can("media", "C"),
            "relations": self.can("relations", "C"),
            "objects": self.can("collectionobjects", "C"),
            "readObjects": self.can("collectionobjects", "R"),
            "authorities": self.can("personauthorities", "R") and self.can("orgauthorities", "R"),
            "groups": self.can("groups", "C"),
            # Attaching the file is PUT media/{csid}/blob: update on media (verified in the services code).
            "mediaUpdate": self.can("media", "U"),
            "readMedia": self.can("media", "R"),  # the identification-number check searches Media records
            "readPersons": self.can("personauthorities", "R"),
            "readOrgs": self.can("orgauthorities", "R"),
            # The date parser is checked like any request. VERIFY on QA that accountperms lists structureddates;
            # when it doesn't, the BMU doesn't block and the parse call reports any refusal itself.
            "readDates": self.can("structureddates", "R") if "structureddates" in self.resources else True,
        }

    @classmethod
    def from_xml(cls, xml: bytes) -> "Permissions":
        # Confirmed on QA: <permission><resourceName> with an <actionGroup> such as "CRUDL";
        # <action><name> elements are also accepted.
        root = SafeET.fromstring(xml)
        res: dict[str, set[str]] = {}
        for perm in _children(root, "permission"):
            name = _text(perm, "resourceName")
            if not name:
                continue
            acts = res.setdefault(name, set())
            group = _text(perm, "actionGroup")
            acts.update(ch for ch in group.upper() if ch in "CRUDL")
            for a in _children(perm, "action"):
                letter = _ACTION_LETTER.get(_text(a, "name").upper())
                if letter:
                    acts.add(letter)
        return cls(res)


@dataclass
class AccountRoles:
    """The signed-in account's tenant and role names from accounts/0/accountroles, e.g. ("15",
    ["ROLE_15_TENANT_READER", "ROLE_15_BMU_SCHEDULER"]) (design: Job scheduling)."""

    tenant_id: str = ""
    role_names: list[str] = field(default_factory=list)

    @classmethod
    def from_xml(cls, xml: bytes) -> "AccountRoles":
        # <ns2:account_role><account>…<tenantId>15</tenantId></account><role>…<roleName>ROLE_15_…</roleName></role>…
        root = SafeET.fromstring(xml)
        tenant = next((_text(a, "tenantId") for a in _children(root, "account")), "") or _text(root, "tenantId")
        names = [n for n in (_text(r, "roleName") for r in _children(root, "role")) if n]
        return cls(tenant, names)


class CSpaceClient:
    def __init__(self, base_url: str, username: str, password: str,
                 http: httpx.Client | None = None, timeout: float = 300.0, agent: str = "bmu-web"):
        """agent: the User-Agent sent with every request ("bmu-web" or "bmu-worker"), so CollectionSpace's
        logs show which part of the BMU made a call."""
        self.base = base_url.rstrip("/") + SERVICES
        self._http = http or httpx.Client(timeout=timeout, follow_redirects=False)
        self._auth = httpx.BasicAuth(username, password)
        self._headers = {"User-Agent": agent}
        # Consecutive requests that got a 5xx or no answer at all; a success resets it, a 4xx leaves it. The worker
        # stops a job as "unavailable" when it reaches five (design: Job-level failures): it sets max_failures_in_a_row,
        # and from then on this client sends nothing more (CSpaceUnavailable), even in the middle of a step that makes
        # several requests. None (the web app's per-request clients): no limit.
        self.failures_in_a_row = 0
        self.max_failures_in_a_row: int | None = None
        self.last_failure = ""  # the last 5xx or unanswered request, e.g. "PUT media/…/blob returned 503", for the job's detail
        # Called before every request, with its method and path: the reader account counts an intern's lookups
        # with it, and may refuse one by raising (bmu/reader.py).
        self.on_request: Callable[[str, str], None] | None = None

    def close(self) -> None:
        self._http.close()

    # -- low level ----------------------------------------------------------------------
    def _request(self, method: str, path: str, **kw) -> httpx.Response:
        if self.max_failures_in_a_row is not None and self.failures_in_a_row >= self.max_failures_in_a_row:
            raise CSpaceUnavailable(self.failures_in_a_row)
        if self.on_request is not None:
            self.on_request(method, path)
        try:
            headers = {**self._headers, **kw.pop("headers", {})}
            r = self._http.request(method, self.base + path, auth=self._auth, headers=headers, **kw)
        except httpx.TransportError as e:  # network problem, DNS, timeout
            self.failures_in_a_row += 1
            self.last_failure = f"{method} {path}: {e.__class__.__name__}"
            raise CSpaceError("unavailable", self.last_failure) from e
        # Only a success resets the count (design: five failed requests in a row); a 4xx is an answer about one
        # record, neither an outage nor a success, so it leaves the count as it was.
        if r.status_code >= 500:
            self.failures_in_a_row += 1
            self.last_failure = f"{method} {path} returned {r.status_code} {r.reason_phrase}".rstrip()
        elif r.status_code < 400:
            self.failures_in_a_row = 0
        if r.status_code >= 400:
            raise CSpaceError(_code_for_status(r.status_code), f"{method} {path} returned {r.status_code}", r.status_code)
        return r

    def _post_xml(self, path: str, xml: bytes) -> str:
        r = self._request("POST", path, content=xml, headers={"Content-Type": "application/xml"})
        return _csid_from(r)

    # -- account --------------------------------------------------------------------------
    def account_permissions(self) -> Permissions:
        """Verifies the credentials (401 if wrong) and returns the account's permissions."""
        r = self._request("GET", "accounts/0/accountperms")
        return Permissions.from_xml(r.content)

    def account_roles(self) -> AccountRoles:
        """The account's tenant id and roles (GET accounts/0/accountroles), to tell BMU schedulers (design: Job
        scheduling). VERIFY on QA: check_cspace.py --roles prints them."""
        r = self._request("GET", "accounts/0/accountroles")
        return AccountRoles.from_xml(r.content)

    # -- lookups --------------------------------------------------------------------------
    def find_objects(self, object_number: str) -> list[str]:
        """CSIDs of non-deleted Object records whose objectNumber equals object_number exactly."""
        # Confirmed on QA: the advanced search matches objectNumber exactly.
        q = f'collectionobjects_common:objectNumber = "{_quote(object_number)}"'
        r = self._request("GET", "collectionobjects", params={"as": q, "wf_deleted": "false", "pgSz": "10"})
        return [csid for csid, num in _list_items(r.content, "objectNumber") if num == object_number]

    def get_object(self, csid: str) -> bytes:
        """An Object record's XML, all parts (for its sensitivity fields)."""
        return self._request("GET", f"collectionobjects/{csid}").content

    def broader_places(self, ref_name: str, limit: int = 30) -> list[str]:
        """A place and its broader places, root first: the place hierarchy PAHMA's public portal ETL reads
        (objfcptree_ss). The term's collectionspace_core uri ends with its CSID; relations?sbj=<csid>&prd=hasBroader
        lists its broader place, whose <object> has its csid and name; walk up until none is listed. Seen on PAHMA QA
        (December 2026): the chain matched objfcptree_ss for the objects checked. A refName that isn't a term's
        gives []; a term that's gone, its own name only. Where a place has several broader places, the first."""
        m = _TERM_REF.match(ref_name)
        if not m:
            return []
        try:
            r = self._request("GET", f"{m['service']}/urn:cspace:name({m['vocab']})/items/urn:cspace:name({m['short']})")
        except CSpaceError as e:
            if e.status == 404:
                return [display_name(ref_name)]
            raise
        csid = _text(SafeET.fromstring(r.content), "uri").rstrip("/").rsplit("/", 1)[-1]
        chain, seen = [display_name(ref_name)], {csid}
        while csid and len(chain) < limit:
            rel = self._request("GET", "relations", params={"sbj": csid, "prd": "hasBroader", "wf_deleted": "false"})
            item = next(iter(_items(SafeET.fromstring(rel.content))), None)
            broader = next((c for c in item if _local(c.tag) == "object"), None) if item is not None else None
            csid = _text(broader, "csid") if broader is not None else ""
            if not csid or csid in seen:
                break
            seen.add(csid)
            chain.append(_text(broader, "name") or display_name(_text(broader, "refName")))
        return list(reversed(chain))

    def find_media(self, identification_number: str) -> list[str]:
        q = f'media_common:identificationNumber = "{_quote(identification_number)}"'
        r = self._request("GET", "media", params={"as": q, "wf_deleted": "false", "pgSz": "10"})
        return [csid for csid, num in _list_items(r.content, "identificationNumber") if num == identification_number]

    def find_media_like(self, identification_number: str, title: str) -> list[str]:
        """CSIDs of non-deleted Media records with this identification number (or, without one, this title) whose
        record has both exactly: what an earlier create of the same document would have made (design: Job
        execution, a create whose answer was lost). Each candidate is read, so the match doesn't depend on which
        fields the search list returns."""
        field, value = ("identificationNumber", identification_number) if identification_number else ("title", title)
        q = f'media_common:{field} = "{_quote(value)}"'
        r = self._request("GET", "media", params={"as": q, "wf_deleted": "false", "pgSz": "10"})
        out = []
        for csid, _ in _list_items(r.content, field):
            root = SafeET.fromstring(self._request("GET", f"media/{csid}").content)
            if _text(root, "identificationNumber") == identification_number and _text(root, "title") == title:
                out.append(csid)
        return out

    def find_groups(self, title: str) -> list[str]:
        """CSIDs of non-deleted Group records whose title equals title exactly. VERIFY on QA: groups_common:title
        in an advanced search."""
        q = f'groups_common:title = "{_quote(title)}"'
        r = self._request("GET", "groups", params={"as": q, "wf_deleted": "false", "pgSz": "10"})
        return [csid for csid, t in _list_items(r.content, "title") if t == title]

    def search_terms(self, service: str, vocabulary: str, text: str, limit: int = 20) -> list[dict[str, str]]:
        """Authority terms whose display name matches `text` (partial term search)."""
        return self.search_terms_page(service, vocabulary, text, limit)[0]

    def search_terms_page(self, service: str, vocabulary: str, text: str, limit: int = 20) -> tuple[list[dict[str, str]], int]:
        """The first page of matching terms, and how many match in all (the list's totalItems), as the
        CollectionSpace UI's autocomplete shows them: no paging through results. CollectionSpace itself ignores pgSz
        here: it returns up to its own limit (a setting per tenant) and gives the number returned as the total."""
        path = f"{service}/urn:cspace:name({vocabulary})/items"
        r = self._request("GET", path, params={"pt": text, "wf_deleted": "false", "pgSz": str(limit)})
        out = []
        root = SafeET.fromstring(r.content)
        for item in _items(root):
            ref = _text(item, "refName")
            name = _text(item, "termDisplayName") or _text(item, "displayName") or display_name(ref)
            if ref:
                out.append({"refName": ref, "displayName": name})
        total = next((int(e.text) for e in root if _local(e.tag) == "totalItems" and (e.text or "").isdigit()), len(out))
        return out, max(total, len(out))

    def authority_term(self, service: str, vocabulary: str, short_id: str) -> str | None:
        """The current refName of an authority term, by its vocabulary's and its own short identifiers
        (GET <authority>/urn:cspace:name(<vocabulary>)/items/urn:cspace:name(<shortId>)), or None when the term is
        gone: 404, or soft-deleted (its workflow state is deleted). Other failures raise CSpaceError, so a term
        that couldn't be checked is never reported as missing. VERIFY on QA: a merged term's state."""
        return self.authority_term_state(service, vocabulary, short_id)[0]

    def authority_term_state(self, service: str, vocabulary: str, short_id: str) -> tuple[str | None, str]:
        """authority_term with why a term is gone: (current refName, ""), or (None, "deleted") when its workflow
        state is deleted, or (None, "404") when CollectionSpace doesn't have it. Other failures raise CSpaceError."""
        try:
            r = self._request("GET", f"{service}/urn:cspace:name({vocabulary})/items/urn:cspace:name({short_id})")
        except CSpaceError as e:
            if e.status == 404:
                return None, "404"
            raise
        root = SafeET.fromstring(r.content)
        if "deleted" in _text(root, "workflowState").lower():  # deleted, or locked_deleted / replicated_deleted
            return None, "deleted"
        return _text(root, "refName") or short_id, ""

    def parse_date(self, text: str) -> dict[str, str] | None:
        """Parse a display date with CollectionSpace's own parser (GET structureddates?displayDate=), as the
        CollectionSpace UI does. Returns the structured date group's fields (earliest and latest parts,
        era, certainty, qualifiers and the scalar values used for searching), or None if CollectionSpace
        can't interpret the text. VERIFY on QA: the response's element names (check_cspace.py prints them)."""
        try:
            r = self._request("GET", "structureddates", params={"displayDate": text})
        except CSpaceError as e:
            if e.status == 400:
                return None
            raise
        root = SafeET.fromstring(r.content)
        fields = {}
        for el in root.iter():
            name = _local(el.tag)
            if (name.startswith("date") or name == "scalarValuesComputed") and len(el) == 0 and (el.text or "").strip():
                fields[name] = el.text.strip()
        return fields if any(k.startswith("dateEarliest") for k in fields) else None

    def authority_vocabularies(self, service: str) -> list[dict[str, str]]:
        """The vocabularies of an authority (e.g. personauthorities): local, shared, ulan… as the server has them."""
        r = self._request("GET", service, params={"wf_deleted": "false", "pgSz": "0"})
        return [{"shortIdentifier": _text(i, "shortIdentifier"), "displayName": _text(i, "displayName"), "csid": _text(i, "csid")}
                for i in _items(SafeET.fromstring(r.content))]

    def vocabulary_items(self, vocabulary: str) -> list[dict[str, str]]:
        """Every term of a vocabulary (e.g. languages), as refName and display name: pgSz=0 asks for all items,
        the same call the CollectionSpace UI makes (design: Vocabularies)."""
        r = self._request("GET", f"vocabularies/urn:cspace:name({vocabulary})/items",
                          params={"pgSz": "0", "wf_deleted": "false"})
        out = []
        for item in _items(SafeET.fromstring(r.content)):
            ref = _text(item, "refName")
            if ref:
                out.append({"refName": ref, "displayName": _text(item, "displayName") or display_name(ref)})
        return out

    # -- creates (the BMU never updates or deletes) ---------------------------------------
    def upload_file(self, media_csid: str, filename: str, stream: IO[bytes], content_type: str) -> str:
        """Attach the file to an existing Media record: multipart PUT media/{csid}/blob.

        CollectionSpace creates the Blob record, stores the file and sets the Media record's blobCsid
        in one call. The body is streamed. Returns the new Blob CSID when the response names it, else "".
        Confirmed on QA: field "file"; the Media record's blobCsid is set to the new Blob.
        """
        files = {"file": (filename, stream, content_type or "application/octet-stream")}
        r = self._request("PUT", f"media/{media_csid}/blob", files=files)
        loc = r.headers.get("location", "")
        return loc.rstrip("/").rsplit("/", 1)[-1] if loc else ""

    def create_media(self, xml: bytes) -> str:
        return self._post_xml("media", xml)

    def create_object(self, xml: bytes) -> str:
        return self._post_xml("collectionobjects", xml)

    def create_group(self, xml: bytes) -> str:
        return self._post_xml("groups", xml)

    def create_relation(self, xml: bytes) -> str:
        return self._post_xml("relations", xml)

    def derivative(self, blob_csid: str, name: str = "Thumbnail") -> tuple[bytes, str]:
        """A Blob's derivative image made by CollectionSpace (Thumbnail, Medium, OriginalJpeg), as the
        CollectionSpace UI shows it: GET blobs/{csid}/derivatives/{name}/content. VERIFY on QA."""
        r = self._request("GET", f"blobs/{blob_csid}/derivatives/{name}/content")
        return r.content, r.headers.get("content-type", "image/jpeg")

    def media_blob_csid(self, media_csid: str) -> str:
        """The blobCsid CollectionSpace set on a Media record (after PUT media/{csid}/blob)."""
        r = self._request("GET", f"media/{media_csid}")
        return _text(SafeET.fromstring(r.content), "blobCsid")

    def find_relations(self, subject_csid: str, object_csid: str, predicate: str = "affects") -> list[str]:
        """CSIDs of existing relations from subject to object, so a rerun never creates a duplicate.
        Results are <relation-list-item> elements, not <list-item> (seen on QA)."""
        r = self._request("GET", "relations", params={"sbj": subject_csid, "obj": object_csid, "prd": predicate, "wf_deleted": "false"})
        return [csid for csid, _ in _list_items(r.content, "csid") if csid]


_TERM_REF = re.compile(r"^urn:cspace:[^:]+:(?P<service>[a-z]+):name\((?P<vocab>[^)]+)\):item:name\((?P<short>[^)]+)\)'.*'$")


def _quote(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _csid_from(r: httpx.Response) -> str:
    loc = r.headers.get("location", "")
    csid = loc.rstrip("/").rsplit("/", 1)[-1]
    if r.status_code != 201 or not csid:
        raise CSpaceError("unknown", f"expected 201 with a Location header, got {r.status_code}", r.status_code)
    return csid


def _list_items(xml: bytes, field_name: str) -> list[tuple[str, str]]:
    root = SafeET.fromstring(xml)
    return [(_text(it, "csid"), _text(it, field_name)) for it in _items(root)]


def display_name(ref_name: str) -> str:
    """The display part of a refName: urn:...:item:name(x)'Display Name' -> Display Name."""
    if ref_name.endswith("'") and "'" in ref_name[:-1]:
        return ref_name[ref_name.index("'") + 1:-1]
    return ref_name
