"""The text formats exchanged with Merritt: the manifest we send, its answer, and its callback messages."""
import json
from xml.etree.ElementTree import ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

MANIFEST_HEADER = """\
#%checkm_0.7
#%profile | http://uc3.cdlib.org/registry/ingest/manifest/mrt-single-file-batch-manifest
#%prefix | mrt: | http://merritt.cdlib.org/terms#
#%prefix | nfo: | http://www.semanticdesktop.org/ontologies/2007/03/22/nfo#
#%fields | nfo:fileUrl | nfo:hashAlgorithm | nfo:hashValue | nfo:fileSize | nfo:fileLastModified | nfo:fileName | \
mrt:primaryIdentifier | mrt:localIdentifier | mrt:creator | mrt:title | mrt:date
"""


def manifest(rows: list[dict], creator: str) -> str:
    """The legacy archive scripts' manifest, plus each TIFF's checksum, size and file name.

    The file name must be there: without it Merritt names the file after the URL, and a presigned URL ends in a
    signature. "%7c" is how Merritt's manifests write a "|" inside a value.
    """
    lines = []
    for row in rows:
        title = " ".join(row["title"].split()).replace("|", "%7c")
        lines.append(" | ".join([row["url"], "SHA256", row["sha256"], str(row["size"]), "", row["image"], "",
                                 row["image"], creator, title, ""]))
    return MANIFEST_HEADER + "\n".join(lines) + "\n#%eof\n"


class Unreadable(ValueError):
    pass


def read_state(body: bytes, name: str) -> dict[str, str]:
    """A Merritt "state" (jobState or batchState) as a flat dictionary, from JSON or XML.

    The format is told from the text itself: Merritt labels both as JSON. Values become text, because Merritt's JSON
    turns a title such as 1234 into a number.
    """
    try:
        text = body.decode("utf-8").lstrip("\ufeff \t\r\n")
        if text.startswith("<"):
            root = fromstring(text.encode())
            found = root.tag.rpartition("}")[2]
            fields = {child.tag.rpartition("}")[2]: (child.text or "").strip() for child in root}
        else:
            ((found, value),) = json.loads(text).items()
            found = found.rpartition(":")[2]
            fields = {k.rpartition(":")[2]: str(v).strip() for k, v in value.items() if not isinstance(v, (dict, list))}
    except (ValueError, AttributeError, TypeError, RecursionError, ParseError, DefusedXmlException) as e:
        raise Unreadable(f"neither JSON nor XML we understand ({type(e).__name__})") from e
    if found != name:
        raise Unreadable(f"expected {name}, not {found[:40]}")
    return fields
