"""Object-level sensitivity (design: Protected files). The web app reads the Object record a document links
to and applies the tenant's rules: a "protect" rule makes the document a protected file, a "warn" rule is a
soft signal that only raises a warning. The rules are tenant configuration (tenants/<key>.yaml), not code.

A rule matches when every condition in "all" holds and, if it has "any", at least one of those does. A condition
reads one element (or one of a list of names) anywhere in the record, or the record's whole text:
  - element: the element's name, or a list of names; first: true reads only the first one in the record;
  - broader_places: true reads, for each value (a place refName), the place and its broader places;
  - record_text: true reads every element's text instead, except under the parts named in except_parts;
  - then present: true, contains: <text or list, any of which>, equals: <text> or in: [<texts>].
Text compares without regard to case, and a refName counts as its display name (what the museums' public portal
ETLs read). "within" limits the conditions to one repeating group (for example one access-restriction entry).

A protect rule with hides: true is one the museum's public portal ETL withholds the object's documents for (the
Public portal column); hides_types limits that to these content types. The tenant's legacy_documentation lists the
documents such an ETL shows anyway (hides_document).

When the place lookup raises PlacesUnreadable, a broader_places condition counts as holding: the rule protects the
document if its other conditions hold, but isn't counted as hiding it, and the answer names the failure
(placesUnread) so it isn't kept. A failed lookup never cancels another rule.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeET

Places = Callable[[str], list[str]]  # a place refName -> the place and its broader places, root first


class PlacesUnreadable(Exception):
    """A place lookup couldn't read the place hierarchy (the message says why). Other errors aren't caught."""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].split(":")[-1]


def _shown(text: str) -> str:
    """A refName's display name (urn:cspace:...:item:name(x)'Shown' -> Shown); other text as it is."""
    if text.startswith("urn:cspace:") and text.endswith("'") and "'" in text[:-1]:
        return text[text.index("'") + 1:-1]
    return text


def _texts(elements: Iterable[Element]) -> list[str]:
    return [_shown((e.text or "").strip()) for e in elements if (e.text or "").strip()]


def _record_text(scope: Element, except_parts: list[str]) -> list[str]:
    skip = set(except_parts)

    def walk(e: Element) -> Iterable[Element]:
        if _local(e.tag) in skip:
            return
        yield e
        for child in e:
            yield from walk(child)

    return _texts(walk(scope))


def _values(scope: Element, c: dict[str, Any], places: Places | None) -> list[str]:
    if c.get("record_text"):
        return _record_text(scope, c.get("except_parts") or [])
    names = {c["element"]} if isinstance(c["element"], str) else set(c["element"])
    elements = [e for e in scope.iter() if _local(e.tag) in names and (e.text or "").strip()]
    if c.get("first"):
        elements = elements[:1]
    if not c.get("broader_places"):
        return _texts(elements)
    if places is None:
        raise ValueError(f"sensitivity condition reads broader places, but no place lookup was given: {c}")
    return [name for e in elements for name in places((e.text or "").strip())]


def _cond(scope: Element, c: dict[str, Any], places: Places | None, unread: list[str]) -> bool:
    try:
        vals = [v.lower() for v in _values(scope, c, places)]
    except PlacesUnreadable as e:
        unread.append(str(e))
        return True  # couldn't read the places: assume the condition holds, so the document is protected, not missed
    if c.get("present"):
        return bool(vals)
    if "contains" in c:
        wanted = c["contains"] if isinstance(c["contains"], list) else [c["contains"]]
        return any(str(w).lower() in v for w in wanted for v in vals)
    if "equals" in c:
        return any(v == str(c["equals"]).lower() for v in vals)
    if "in" in c:
        return any(v in {str(x).lower() for x in c["in"]} for v in vals)
    raise ValueError(f"sensitivity condition needs present, contains, equals or in: {c}")


def _scopes(root: Element, within: str | None) -> Iterable[Element]:
    return (e for e in root.iter() if _local(e.tag) == within) if within else [root]


def _matches(root: Element, rule: dict[str, Any], places: Places | None, unread: list[str]) -> bool:
    def holds(scope: Element) -> bool:
        return (all(_cond(scope, c, places, unread) for c in rule.get("all", []))
                and (not rule.get("any") or any(_cond(scope, c, places, unread) for c in rule["any"])))

    return any(holds(scope) for scope in _scopes(root, rule.get("within")))


def evaluate(config: dict[str, Any] | None, object_xml: bytes, places: Places | None = None) -> dict[str, Any]:
    """{"protect": [reasons], "warn": [reasons], "hides": bool, "hidesFor": [content types, or None for every
    document, per hiding rule], "placesUnread": [why, for each failed place lookup]} for an Object record. places
    looks up a place's broader places (rules with broader_places need it)."""
    out: dict[str, Any] = {"protect": [], "warn": [], "hides": False, "hidesFor": [], "placesUnread": []}
    if not config:
        return out
    root = SafeET.fromstring(object_xml)
    for rule in config.get("protect", []):
        unread: list[str] = []
        if _matches(root, rule, places, unread):
            out["protect"].append(rule["reason"])
            out["placesUnread"] += unread
            if rule.get("hides") and not unread:  # unconfirmed: protected, but not counted as hidden
                out["hides"] = True
                types = rule.get("hides_types")
                out["hidesFor"].append([str(t).lower() for t in types] if types else None)
    if not out["protect"]:  # a soft signal matters only when the file isn't protected anyway
        out["warn"] = [r["reason"] for r in config.get("warn", []) if _matches(root, r, places, [])]
    return out


def hides_document(config: dict[str, Any] | None, sens: dict[str, Any], description: str, file_name: str,
                   content_type: str) -> bool:
    """Whether the public portal ETL withholds this document for its Object's sake (sens is evaluate's answer):
    not for the tenant's legacy documentation, and for a rule with hides_types only for those content types."""
    if not sens.get("hides"):
        return False
    legacy = (config or {}).get("legacy_documentation") or {}
    if (any(str(p).lower() in (description or "").lower() for p in legacy.get("description", []))
            or any(str(p).lower() in (file_name or "").lower() for p in legacy.get("file", []))):
        return False
    hides_for = sens.get("hidesFor") or [None]  # an answer kept from before hidesFor: every document
    return any(types is None or (content_type or "").lower() in types for types in hides_for)
