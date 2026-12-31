"""Caregiver judgments about reviewed evidence, independent of the saved text."""
from collections import Counter
import hashlib
import json
import re

from .corrections import CorrectionError
from .outings import distinct_events

ASSESSMENTS = ("bathroom", "elsewhere", "incorrect", "uncertain")
ORIGINAL = ("Possible", "Review", "Excluded", "Unresolved", "Pair")
DIGEST = re.compile(r"[a-f0-9]{64}")
MAX_ITEMS = 256


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def validate(day, change):
    if (not isinstance(change, dict) or set(change) != {"date", "outing", "version", "assessment"}
            or change["date"] != day or change["assessment"] not in (*ASSESSMENTS, None)
            or any(not isinstance(change[k], str) or not DIGEST.fullmatch(change[k])
                   for k in ("outing", "version"))):
        raise CorrectionError(400)


def targets(rows, keys, detail, decisions, *, legacy=False):
    """Give a pair in both sections the same identity, independent of photo expiry.

    Include the ordered event set, placement, rules and verdict. Suppress old
    labels after changed evidence rather than guessing from an index or minute.
    Older Pair rows keep their existing identity when they match one detail pair
    uniquely. Ambiguous minute matches stay separate so no review moves.
    """
    if not distinct_events(rows):
        return []
    proof = fingerprint(["pairs-v1", keys, [
        [e["id"], e["at"], e["type"], e["room_id"], e.get("source_id")] for e in rows]])
    items = []
    counts = Counter((a, b) for a, b, _ in decisions)
    paired = []
    for pair in detail["items"]:
        if not pair["paired"]:
            continue
        data = {k: v for k, v in pair.items() if k != "key"}
        paired.append(dict(key=pair["key"], edges=tuple(pair["edges"]),
                           id=fingerprint([proof, "pair", data]), data=data))
    id_counts = Counter(record["id"] for record in paired)
    for record in paired:
        if id_counts[record["id"]] > 1:
            record["id"] = fingerprint([proof, "pair", record["data"], record["key"]])
    exact = detail.get("_exact", {})
    by_pair = {}
    for record in paired:
        signature = exact.get(record["key"])
        if signature is not None:
            by_pair[signature] = None if signature in by_pair else record
    claimed = set()
    for i, (a, b, verdict) in enumerate(decisions):
        if verdict not in ORIGINAL[:-1] or counts[a, b] != 1:
            continue
        match = by_pair.get(exact.get(f"trip{i}"))
        if match and (match["key"] in claimed or match["edges"] != (a, b)):
            match = None
        if match is not None:
            claimed.add(match["key"])
            identity = match["id"] if legacy else fingerprint([proof, "trip", a, b, verdict])
            items.append(dict(id=identity, refs=[f"trip{i}", match["key"]], original=verdict))
        else:
            items.append(dict(id=fingerprint([proof, "trip", a, b, verdict]),
                              refs=[f"trip{i}"], original=verdict))
    for record in paired:
        if record["key"] in claimed:
            continue
        items.append(dict(id=record["id"], refs=[record["key"]], original="Pair"))
    unique = Counter(item["id"] for item in items)
    return [item for item in items if unique[item["id"]] == 1 and len(item["refs"]) <= 2][:MAX_ITEMS]


def validate_file(doc, scope, day, start):
    if (not isinstance(doc, dict) or set(doc) != {"format", "archive", "date", "start", "report", "entries"}
            or type(doc["format"]) is not int or doc["format"] != 1 or doc["archive"] != scope
            or doc["date"] != day or type(doc["start"]) is not int or doc["start"] != start
            or not isinstance(doc["report"], str) or not DIGEST.fullmatch(doc["report"])
            or not isinstance(doc["entries"], dict) or len(doc["entries"]) > MAX_ITEMS):
        raise ValueError("Invalid assessment file")
    for identity, entry in doc["entries"].items():
        if (not DIGEST.fullmatch(identity) or not isinstance(entry, dict)
                or set(entry) != {"revision", "original", "assessment"}
                or type(entry["revision"]) is not int or not 1 <= entry["revision"] <= 2**53
                or entry["original"] not in ORIGINAL or entry["assessment"] not in (*ASSESSMENTS, None)):
            raise ValueError("Invalid assessment")


def annotate(doc, items, change=None):
    """One optimistic revision per outing. A clear leaves only the revision and original."""
    entries = doc["entries"]
    reviews = []
    updated = False
    for item in items:
        identity = item["id"]
        entry = entries.get(identity, dict(revision=0, original=item["original"], assessment=None))
        if item["original"] != entry["original"] and not (
                entry["original"] == "Pair" and item["original"] in ("Possible", "Excluded", "Unresolved")):
            raise ValueError("Original assessment changed")

        def version():
            return fingerprint([doc["archive"], doc["date"], doc["report"], identity, entry])

        if change and change["outing"] == identity:
            if change["version"] != version():
                raise CorrectionError(409)
            if entry["assessment"] != change["assessment"]:
                entry = entries[identity] = dict(entry, revision=entry["revision"] + 1,
                                                 assessment=change["assessment"])
                updated = True
            change = None
        reviews.append(dict(item, assessment=entry["assessment"], version=version()))
    if change:
        raise CorrectionError(409)
    present = {item["id"] for item in items}
    unmatched = sum(k not in present and v["assessment"] is not None for k, v in entries.items())
    return dict(items=reviews, unmatched=unmatched), updated
