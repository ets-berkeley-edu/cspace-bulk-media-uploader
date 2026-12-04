#!/usr/bin/env python3
"""Check that a museum's CollectionSpace has the BMU's roles and read-only account (design: Roles;
deploy/README.md, The read-only account for interns' checks).

Read-only: GET requests only. Sign in as an account that can read roles and accounts (authorization/roles,
accounts), for example a tenant reader or administrator; not as the BMU's reader account.

  export CSPACE_URL=https://pahma.collectionspace.org CSPACE_USER=... CSPACE_PASSWORD=...
  python scripts/check_cspace_roles.py [--tenant pahma] [--account bmu]

It prints every role's name (names only), the BMU's roles with their permissions, whether BMU_Reader can read
everything interns' checks need and write nothing, and the accounts whose screen name or user id contains
--account, with their roles. It prints no other account. To prove the reader account itself can sign in and read,
run scripts/check_cspace.py signed in as it.

Run from the backend directory's environment (pip install -e backend).
"""
import argparse
import base64
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

from defusedxml import ElementTree as SafeET

from bmu.tenant import load_tenant

# What BMU_Reader must read for interns' checks (deploy/README.md): Objects, Media, the Person and Organization
# authorities, vocabularies and the date parser; and, where the tenant's sensitivity rules walk the place hierarchy
# (PAHMA), relations and the Place authority (reader_needs).
READER_NEEDS = {"collectionobjects", "media", "personauthorities", "orgauthorities", "vocabularies", "structureddates"}
PLACE_NEEDS = {"relations", "placeauthorities"}
READER_ROLE = "BMU_Reader"


def reader_needs(sensitivity: dict) -> set[str]:
    rules = [*sensitivity.get("protect", []), *sensitivity.get("warn", [])]
    walks = any(c.get("broader_places") for r in rules for c in [*r.get("all", []), *r.get("any", [])])
    return READER_NEEDS | PLACE_NEEDS if walks else set(READER_NEEDS)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def records(root, name):
    """Each element named `name`, as {child's local name: text}, with its attributes (a role's csid is one)."""
    out = []
    for el in root.iter():
        if local(el.tag) == name:
            rec = {local(c.tag): (c.text or "").strip() for c in el}
            for k, v in el.attrib.items():
                rec.setdefault(local(k), v)
            out.append(rec)
    return out


def texts(root, name):
    return [(el.text or "").strip() for el in root.iter() if local(el.tag) == name]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tenant", default="pahma", help="the museum, for its role names (backend/bmu/tenants/<tenant>.yaml)")
    ap.add_argument("--account", default="bmu", help="show accounts whose screen name or user id contains this")
    a = ap.parse_args()
    url, user, pw = os.environ.get("CSPACE_URL"), os.environ.get("CSPACE_USER"), os.environ.get("CSPACE_PASSWORD")
    if not (url and user and pw):
        sys.exit("Set CSPACE_URL, CSPACE_USER and CSPACE_PASSWORD")
    base = url.rstrip("/") + "/cspace-services/"
    auth = "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()

    def get(path, **params):
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        req = urllib.request.Request(base + path + q, headers={"Authorization": auth, "Accept": "application/xml"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return SafeET.fromstring(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                sys.exit(f"GET {path}: HTTP {e.code}. Sign in as an account that can read roles and accounts (a tenant "
                         "reader or administrator), not the BMU's reader account, which can't.")
            sys.exit(f"GET {path}: HTTP {e.code}")

    t = load_tenant(a.tenant)
    wanted = {*t.staff_roles, *t.intern_roles, READER_ROLE}
    all_roles = records(get("authorization/roles", pgSz=1000), "role")
    print(f"== All {len(all_roles)} roles (names only)")
    print("  " + ", ".join(sorted(r.get("displayName") or r.get("roleName", "?") for r in all_roles)))

    print(f"== The BMU's roles for {a.tenant}: staff {', '.join(t.staff_roles)}; intern {', '.join(t.intern_roles)}; "
          f"reader {READER_ROLE}")
    names = {r.get("displayName") for r in all_roles}
    for name in sorted(wanted - names):
        print(f"  MISSING {name}")
    problems = len(wanted - names)
    for r in sorted((r for r in all_roles if r.get("displayName") in wanted), key=lambda r: r.get("displayName")):
        print(f"  {r.get('displayName')}  ({r.get('roleName')})")
        perms = {p.get("resourceName", "?"): p.get("actionGroup", "?")
                 for p in records(get(f"authorization/roles/{r.get('csid')}/permroles"), "permission")}
        for res in sorted(perms):
            print(f"      {res}: {perms[res]}")
        if not perms:
            print("      (no permissions)")
        if r.get("displayName") == READER_ROLE:
            missing = sorted(reader_needs(t.sensitivity) - {res for res, ag in perms.items() if "R" in ag})
            writes = sorted(res for res, ag in perms.items() if set(ag) - {"R", "L"})
            ok = not missing and not writes
            problems += not ok
            print(f"      {'OK  ' if ok else 'FAIL'} reader: missing read on {missing or 'nothing'}; "
                  f"write actions on {writes or 'nothing'}")

    print(f"== Accounts whose screen name or user id contains {a.account!r}")
    seen = False
    for acc in records(get("accounts", pgSz=1000), "account-list-item"):
        if a.account.lower() not in (acc.get("screenName", "") + acc.get("userid", "")).lower():
            continue
        seen = True
        roles = texts(get(f"accounts/{acc.get('csid')}/accountroles"), "roleName")
        print(f"  {acc.get('screenName')}  user id {acc.get('userid')}  status {acc.get('status')}")
        print(f"      roles: {', '.join(roles) or '(none)'}")
        if any(n.upper().endswith(READER_ROLE.upper()) for n in roles) and len(roles) > 1:
            print(f"      FAIL a reader account should have only {READER_ROLE}")
            problems += 1
    if not seen:
        print("  none found")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
