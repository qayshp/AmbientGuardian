"""Decision table for #47. The only destination is fictional and the only output is a label."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Draft:
    event: str
    kind: str
    expires: int
    audience: str = "fake-device"
    channel: str = "simulator"
    detail: str = "generic"
    revision: int = 1


@dataclass(frozen=True)
class Attempt:
    draft: Draft
    provider: str  # The fake sink can accept, refuse or give no answer.


def rehearse(draft, *, now, approved=None, current_grant=False, ready=False, online=False,
             history=(), response="unknown"):
    """No payload, delivery, persistence or clock access. All input is invented."""
    if (draft.kind not in ("digest", "approach") or draft.detail != "generic"
            or draft.audience != "fake-device" or draft.channel != "simulator"
            or type(now) is not int or type(draft.expires) is not int or not draft.event):
        return "unsupported", history
    if not current_grant or approved != draft:
        return "review_required", history
    if now >= draft.expires:
        return "expired", history
    if not ready:
        return "source_unverified", history
    # One logical occurrence per recipient/channel. Rewording a notice or
    # reopening the process does not silently grant a fresh delivery attempt.
    if any((p.draft.kind, p.draft.event) == (draft.kind, draft.event) for p in history):
        return "already_attempted", history
    if not online:
        return "local_only", history
    if response not in ("accepted", "failed", "unknown"):
        raise ValueError("Not a simulated provider response")
    return response, (*history, Attempt(draft, response))


if __name__ == "__main__":
    for category in ("digest", "approach"):
        item = Draft("invented-1", category, 60)
        facts = dict(approved=item, current_grant=True, ready=True, online=True)
        for answer in ("accepted", "unknown", "failed"):
            label, seen = rehearse(item, now=10, response=answer, **facts)
            replay, _ = rehearse(item, now=15, history=seen, **facts)
            print(category, label, replay)
        print(category, rehearse(item, now=60, **facts)[0])
