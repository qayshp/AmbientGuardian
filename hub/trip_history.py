"""Join existing reviews to movement sequences. No persistence during a photo check."""
from base64 import urlsafe_b64encode
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hmac
import re
import secrets

from .corrections import CorrectionError
from .direction import MAX_PAIRS
from .history import millis
from .outing_reviews import DIGEST, MAX_ITEMS, fingerprint, targets
from .passage import BRIEF, JOIN, MAX_GAP, MIN_GAP, PERSON


def _order(entry):
    # Overnight windows start before midnight. Preserve offsets in a repeated hour.
    label = entry["start"]
    stamp = datetime.strptime(label, "%I:%M %p" + (" %z" if label.count(" ") == 2 else ""))
    offset = stamp.utcoffset()
    return ((stamp.hour + (24 if stamp.hour < 12 else 0)) * 60 + stamp.minute
            - (offset.total_seconds() // 60 if offset else 0))


def _signature(sides):
    """Exact ordered inner event IDs and timestamps, or None when incomplete."""
    if not isinstance(sides, (list, tuple)) or len(sides) != 2:
        return None
    out = []
    for item in sides:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            return None
        ident, when = item
        if not isinstance(ident, str) or not ident or not isinstance(when, int) or isinstance(when, bool):
            return None
        out.append((ident, when))
    return tuple(out)


def _pair_signature(pair):
    sides = []
    for values, position in ((pair.sightings[0], -1), (pair.sightings[1], 0)):
        if not values:
            return None
        when, event = values[position]
        ident = event.get("id") if isinstance(event, dict) else None
        if not isinstance(ident, str) or not ident or not isinstance(when, int) or isinstance(when, bool):
            return None
        sides.append([ident, when])
    return _signature(sides)


def _detail_evidence(detail):
    exact = detail.get("_exact") if isinstance(detail.get("_exact"), dict) else {}
    raw_items = exact.get("items") if isinstance(exact.get("items"), dict) else {}
    item_sigs = {key: _signature(value.get("sightings") if isinstance(value, dict) else None)
                 for key, value in raw_items.items()}
    raw_patterns = exact.get("patterns") if isinstance(exact.get("patterns"), list) else []
    pattern_sigs = [_signature(value.get("sightings") if isinstance(value, dict) else None)
                    for value in raw_patterns]
    return item_sigs, pattern_sigs


def _utc_clock(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%I:%M %p").lstrip("0")


def _resolve_decisions(rows, keys, detail, decisions, clock, item_sigs):
    """Resolve displayed boundaries to one exact person-event pair when possible."""
    registry = defaultdict(set)
    for pair in detail.get("items", []):
        if not isinstance(pair, dict) or not pair.get("paired"):
            continue
        edges = pair.get("edges")
        sig = item_sigs.get(pair.get("key"))
        if sig is None or not isinstance(edges, (list, tuple)) or len(edges) != 2:
            continue
        if all(isinstance(value, str) for value in edges):
            registry[(edges[0], edges[1])].add(sig)
    try:
        hall = keys[1]
        people = []
        for event in rows:
            if event.get("room_id") != hall or event.get("type") != PERSON:
                continue
            ident = event.get("id")
            if not isinstance(ident, str) or not ident:
                continue
            people.append((millis(event["at"]), event))
        people.sort(key=lambda item: item[0])
        groups = []
        for when, event in people:
            if not groups or when - groups[-1][-1][0] > JOIN:
                groups.append([])
            groups[-1].append((when, event))
        for left, right in zip(groups, groups[1:]):
            a, b = left[0][0], left[-1][0]
            c, d = right[0][0], right[-1][0]
            if max(b - a, d - c) > BRIEF or not MIN_GAP <= c - b <= MAX_GAP:
                continue
            sig = ((left[-1][1]["id"], b), (right[0][1]["id"], c))
            labels = (clock(b), clock(c))
            if all(isinstance(value, str) for value in labels):
                registry[labels].add(sig)
    except (ValueError, TypeError, KeyError, OverflowError, IndexError):
        pass
    counts = Counter((a, b) for a, b, _ in decisions)
    result = []
    for a, b, _ in decisions:
        if not isinstance(a, str) or not isinstance(b, str) or counts[a, b] != 1:
            result.append(None)
            continue
        candidates = registry.get((a, b), set())
        result.append(next(iter(candidates)) if len(candidates) == 1 else None)
    return result


def catalog(rows, keys, detail, decisions, pairs, replay=False, *, legacy=False, clock=None):
    """Preserve old review IDs. A direction sequence is evidence, not a second vote.

    Attach a motion pattern only when its exact inner sightings match one candidate.
    A gallery key, group verdict or equal displayed minutes alone cannot establish
    agreement. Ambiguous patterns stay separate and never share one verdict.
    """
    items = targets(rows, keys, detail, decisions, legacy=legacy)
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
    clock = clock or _utc_clock
    item_sigs, pattern_sigs = _detail_evidence(detail)
    decision_sigs = _resolve_decisions(rows, keys, detail, decisions, clock, item_sigs)
    signatures = {}
    for item in items:
        refs = []
        for ref in item["refs"]:
            if ref.startswith("trip"):
                sig = decision_sigs[int(ref[4:])]
            else:
                sig = item_sigs.get(ref)
            if sig is not None:
                refs.append(sig)
        signatures[item["id"]] = refs[0] if len(refs) == len(item["refs"]) and len(set(refs)) == 1 else None
    pair_sigs = []
    for index, (key, pair) in enumerate(pairs):
        derived = _pair_signature(pair)
        exact = pattern_sigs[index] if index < len(pattern_sigs) else None
        pair_sigs.append(None if derived is not None and exact is not None and derived != exact
                         else derived or exact)
    sig_counts = Counter(sig for sig in pair_sigs if sig is not None)
    sig_items = defaultdict(list)
    for item in items:
        sig = signatures[item["id"]]
        if sig is not None:
            sig_items[sig].append(item["id"])
    by_id = {item["id"]: item for item in items}
    bound = set()
    slots = {}
    complete = all(e.get("id") for e in rows)
    proof = fingerprint(["motion-v1", keys, [
        [e["id"], e["at"], e["type"], e["room_id"], e.get("source_id")] for e in rows]]) if complete else None
    for index, ((key, pair), pattern) in enumerate(zip(pairs, detail["patterns"], strict=True)):
        if not complete:
            break
        # These are the two individual bursts, even when several sequences share a gallery.
        identity = fingerprint([proof, [[e["id"] for _, e in b] for b in pair.bursts],
                                [[e["id"] for _, e in b] for b in pair.sightings], pair.trail])
        item = None
        sig = pair_sigs[index]
        if sig is not None and sig_counts[sig] == 1:
            candidates = sig_items.get(sig, [])
            if len(candidates) == 1 and candidates[0] not in bound:
                item = by_id.get(candidates[0])
        if item is None:
            if len(items) >= MAX_ITEMS or identity in entries:
                continue
            item = dict(id=identity, original="Pair", refs=[f"motion{index}"])
            items.append(item)
            by_id[item["id"]] = item
            motion = pattern["motion"]
            entries[identity] = dict(id=identity, start=motion[0][0], end=motion[1][1],
                                     replay=False, index=None)
        entries[item["id"]]["index"] = index
        bound.add(item["id"])
        slots[index] = fingerprint(["direction-v1", item["id"], identity])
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


def validate(day, change):
    if (not isinstance(change, dict) or set(change) != {"date", "version", "side", "receipts"}
            or change["date"] != day or change["side"] not in ("left", "right", None)
            or not isinstance(change["version"], str) or not DIGEST.fullmatch(change["version"])
            or not isinstance(change["receipts"], list) or len(change["receipts"]) > MAX_PAIRS
            or bool(change["receipts"]) != bool(change["side"])
            or not all(isinstance(r, str) and _RECEIPT.fullmatch(r) for r in change["receipts"])):
        raise CorrectionError(400)


def validate_file(doc, scope, day, start):
    if (not isinstance(doc, dict) or set(doc) != {
            "format", "archive", "date", "start", "report", "revision", "side", "entries"}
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
    validate(doc["date"], change)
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


def summary(ctx, catalog, doc, *, selected):
    """No implicit negatives. Comparisons are over each day's matched candidates only."""
    reviews = ctx.get("outingReviews", {})
    items = reviews.get("items", [])
    entries = catalog["entries"]
    assessments = {item["id"]: item.get("assessment") for item in items
                   if isinstance(item, dict) and isinstance(item.get("id"), str)}
    day = dict(date=ctx["date"], total=len(entries), patterns=len(catalog["slots"]),
               incomplete=catalog["incomplete"] or bool(reviews.get("unmatched")),
               likely=sum(assessments.get(e["id"]) == "bathroom" for e in entries),
               uncertain=sum(assessments.get(e["id"]) == "uncertain" for e in entries),
               unreviewed=sum(assessments.get(e["id"]) is None for e in entries),
               unavailable=bool(ctx.get("outingUnavailable")), side=None)
    likely = {e["id"] for e in entries if assessments.get(e["id"]) == "bathroom"}
    possible = {item["id"] for item in items
                if isinstance(item, dict) and item.get("original") == "Possible"}
    overlap = likely & possible
    day["alsoOriginal"] = sum(e["id"] in overlap and not e["replay"] for e in entries)
    if selected:
        day["entries"] = [dict(item) for item in entries]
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
    checked = [entries_item for entries_item in entries
               if entries_item["id"] in likely and entries_item["index"] in matched]
    day["likelyChecked"] = len(checked)
    day["alsoToward"] = sum(matched[e["index"]] in ("both", "toward", "limited", "limited_return")
                            for e in checked)
    day["likelyUnmatched"] = sum(e["id"] in likely and e["index"] is None for e in entries)
    day["likelyUnchecked"] = len(likely) - day["likelyChecked"] - day["likelyUnmatched"]
    evidence = Counter(matched.values())
    day.update(checked=len(matched), clearer=evidence["both"] + evidence["toward"],
               limited=evidence["limited"] + evidence["limited_return"],
               returns=evidence["both"] + evidence["limited_return"])
    return day
