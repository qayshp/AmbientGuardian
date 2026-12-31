"""Join existing reviews to movement sequences. No persistence during a photo check."""
from base64 import urlsafe_b64encode
from collections import Counter
from datetime import datetime
import hmac
import re
import secrets

from .corrections import CorrectionError
from .direction import MAX_PAIRS
from .outing_reviews import DIGEST, MAX_ITEMS, fingerprint, targets


def _order(entry):
    # Overnight windows start before midnight. Preserve offsets in a repeated hour.
    label = entry["start"]
    stamp = datetime.strptime(label, "%I:%M %p" + (" %z" if label.count(" ") == 2 else ""))
    offset = stamp.utcoffset()
    return ((stamp.hour + (24 if stamp.hour < 12 else 0)) * 60 + stamp.minute
            - (offset.total_seconds() // 60 if offset else 0))


def catalog(rows, keys, detail, decisions, pairs, replay=False, *, window="night"):
    """Preserve old review IDs. A direction sequence is evidence, not a second vote.

    A unique two-burst group and its single motion pattern represent one candidate.
    For a less tidy group keep distinct patterns separate, never attach a group
    judgment to multiple candidates. New IDs bind exact events, not display times.
    """
    items = targets(rows, keys, detail, decisions, window=window)
    by_ref = {r: item for item in items for r in item["refs"]}
    periods = {g["key"]: g for g in detail["items"]}
    entries = {}
    for item in items:
        ref = item["refs"][0]
        if ref.startswith("trip"):
            start, end, _ = decisions[int(ref[4:])]
        else:
            group = periods[ref]
            start, end = group["start"], group["end"]
        entries[item["id"]] = dict(id=item["id"], start=start, end=end, index=None,
                                   replay=replay and ref.startswith("trip"))
    slots = {}
    counts = Counter(key for key, _ in pairs)
    tag = "" if window == "night" else "-" + window
    # A report pair can be inside a gallery that did not meet the two-burst rule.
    # Only join an unambiguous pair of inner sightings already in this verified report.
    standalone = {tuple(decisions[int(x["refs"][0][4:])][:2]): x for x in items
                  if len(x["refs"]) == 1 and x["refs"][0].startswith("trip")}
    anchors = Counter(tuple(p["sightings"]) for p in detail["patterns"])
    complete = all(e.get("id") for e in rows)
    proof = fingerprint(["motion-v1" + tag, keys, [
        [e["id"], e["at"], e["type"], e["room_id"], e.get("source_id")] for e in rows]]) if complete else None
    for index, ((key, pair), pattern) in enumerate(zip(pairs, detail["patterns"], strict=True)):
        if not complete:
            break
        # These are the two individual bursts, even when several sequences share a gallery.
        identity = fingerprint([proof, [[e["id"] for _, e in b] for b in pair.bursts],
                                [[e["id"] for _, e in b] for b in pair.sightings], pair.trail])
        item = by_ref.get(key) if counts[key] == 1 else None
        edge = tuple(pattern["sightings"])
        if item is None and all(edge) and anchors[edge] == 1:
            item = standalone.get(edge)
        if item is None:
            if len(items) >= MAX_ITEMS or identity in entries:
                continue
            item = dict(id=identity, original="Pair", refs=[f"motion{index}"])
            if window != "night":
                item["window"] = window
            items.append(item)
            motion = pattern["motion"]
            entries[identity] = dict(id=identity, start=motion[0][0], end=motion[1][1],
                                     replay=False, index=None)
        entries[item["id"]]["index"] = index
        slots[index] = fingerprint(["direction-v1" + tag, item["id"], identity])
    return dict(outingTargets=items, entries=sorted(entries.values(), key=_order), slots=slots,
                incomplete=len(slots) != len(pairs) or len(items) >= MAX_ITEMS)


# A short-lived proof lets the browser explicitly commit the completed check
# without caching results on the hub or accepting caller-provided verdicts.
_KEY = secrets.token_bytes(32)
_CODES = dict(b="both", t="toward", l="limited", m="limited_return",
              r="return", c="conflict", u="unclear")
_RECEIPT = re.compile(r"([btlmrcu])(\d{10})\.([A-Za-z0-9_-]{43})")
TTL = 30 * 60


def _sign(day, token, side, index, prefix):
    raw = f"{day}|{token}|{side}|{index}|{prefix}".encode("ascii")
    tag = urlsafe_b64encode(hmac.digest(_KEY, raw, "sha256")).decode("ascii").rstrip("=")
    return prefix + "." + tag


def receipt(day, result, now):
    outcome = result["outcome"]
    if outcome == "limited" and result["last"] == ("right" if result["side"] == "left" else "left"):
        outcome = "limited_return"
    code = next(k for k, value in _CODES.items() if value == outcome)
    return _sign(day, result["token"], result["side"], result["index"], code + str(now // 1000 + TTL))


def validate(day, change, *, window=None):
    allowed = {"date", "version", "side", "receipts"} | ({"window"} if isinstance(change, dict) and "window" in change else set())
    if (not isinstance(change, dict) or set(change) != allowed
            or change.get("window", "night") not in ("night", "morning")
            or (window is not None and change.get("window", "night") != window)
            or change["date"] != day or change["side"] not in ("left", "right", None)
            or not isinstance(change["version"], str) or not DIGEST.fullmatch(change["version"])
            or not isinstance(change["receipts"], list) or len(change["receipts"]) > MAX_PAIRS
            or bool(change["receipts"]) != bool(change["side"])
            or not all(isinstance(r, str) and _RECEIPT.fullmatch(r) for r in change["receipts"])):
        raise CorrectionError(400)


def validate_file(doc, scope, day, start, *, window=None):
    expected = {"format", "archive", "date", "start", "report", "revision", "side", "entries"}
    actual = set(doc) if isinstance(doc, dict) else set()
    if (not isinstance(doc, dict)
            or not (actual == expected or (actual == expected | {"window"} and doc.get("window") == "morning"))
            or (window is not None and doc.get("window", "night") != window)
            or type(doc["format"]) is not int or doc["format"] != 1 or doc["archive"] != scope
            or doc["date"] != day or type(doc["start"]) is not int or doc["start"] != start
            or not isinstance(doc["report"], str) or not DIGEST.fullmatch(doc["report"])
            or type(doc["revision"]) is not int or not 1 <= doc["revision"] <= 2**53
            or doc["side"] not in ("left", "right", None) or not isinstance(doc["entries"], dict)
            or bool(doc["entries"]) != bool(doc["side"]) or len(doc["entries"]) > MAX_PAIRS
            or any(not DIGEST.fullmatch(k) or v not in _CODES.values() for k, v in doc["entries"].items())):
        raise ValueError("Invalid saved direction review")


def update(doc, slots, change, plans, now):
    """Replace only after explicit clear. Verify the whole current set as a unit."""
    validate(doc["date"], change, window=doc.get("window", "night"))
    if change["version"] != fingerprint(doc) or bool(doc["side"]) == bool(change["side"]):
        raise CorrectionError(409)
    side = change["side"]
    entries = {}
    if side:
        if len(plans) != len(change["receipts"]):
            raise CorrectionError(409)
        for plan, proof in zip(plans, change["receipts"], strict=True):
            code, expires, _ = _RECEIPT.fullmatch(proof).groups()
            if (plan.index not in slots or slots[plan.index] in entries or int(expires) <= now // 1000
                    or plan.offer()["expiresAt"] <= now
                    or not hmac.compare_digest(proof, _sign(doc["date"], plan.token, side, plan.index, code + expires))):
                raise CorrectionError(409)
            entries[slots[plan.index]] = _CODES[code]
    doc.update(revision=doc["revision"] + 1, side=side, entries=entries)


def summary(ctx, catalog, doc, *, selected, reviews_key="outingReviews", unavailable_key="outingUnavailable"):
    """No implicit negatives. Comparisons are over each day's matched candidates only."""
    reviews = ctx.get(reviews_key, {})
    items = reviews.get("items", [])
    counts = Counter(item["assessment"] for item in items)
    day = dict(date=ctx["date"], total=len(catalog["entries"]), patterns=len(catalog["slots"]),
               incomplete=catalog["incomplete"] or bool(reviews.get("unmatched")),
               likely=counts["bathroom"], uncertain=counts["uncertain"], unreviewed=counts[None],
               unavailable=bool(ctx.get(unavailable_key)), side=None)
    likely = {x["id"] for x in items if x["assessment"] == "bathroom"}
    possible = {x["id"] for x in items if x["original"] == "Possible"}
    overlap = likely & possible
    day["alsoOriginal"] = sum(e["id"] in overlap and not e["replay"] for e in catalog["entries"])
    if selected:
        day["entries"] = [dict(item) for item in catalog["entries"]]
    if doc is None:
        return day
    if selected:
        day["version"] = fingerprint(doc)
    day["side"] = doc["side"]
    if not doc["side"]:
        return day
    matched = {i: doc["entries"][slot] for i, slot in catalog["slots"].items() if slot in doc["entries"]}
    day["stale"] = len(matched) != len(doc["entries"])
    if day["stale"]:
        return day
    if selected:
        for item in day["entries"]:
            item["direction"] = matched.get(item["index"])
    checked = [matched[e["index"]] for e in catalog["entries"] if e["id"] in likely and e["index"] in matched]
    day["likelyChecked"] = len(checked)
    day["alsoToward"] = sum(code in ("both", "toward", "limited", "limited_return") for code in checked)
    evidence = Counter(matched.values())
    day.update(checked=len(matched), clearer=evidence["both"] + evidence["toward"],
               limited=evidence["limited"] + evidence["limited_return"],
               returns=evidence["both"] + evidence["limited_return"])
    return day
