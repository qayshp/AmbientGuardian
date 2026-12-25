"""Present preselected, individual timeline events without estimating coverage."""
from operator import itemgetter


def legacy_report(events, source_labels, rooms, room_aliases):
    """Use current names while preserving each recorded room and UTC timestamp.

    The caller selects the time window. Dashboard timestamps use fixed-width UTC
    milliseconds, so their lexical ordering matches the timeline's ordering.
    """
    entries = []
    for event in events:
        if "count" in event or "first_at" in event:
            raise ValueError("Use individual events for overnight activity.")
        source = event["source_id"]
        recorded = event["room"]
        canonical = room_aliases.get(recorded, recorded)
        entries.append(dict(
            at=event["at"], id=event["id"], type=event["type"],
            source_id=source, device_label=source_labels.get(source, event["label"]),
            room=recorded, room_id=canonical, room_label=rooms.get(canonical, canonical),
            direction=event.get("direction"),
        ))
    entries.sort(key=itemgetter("at", "id"))
    return dict(coverage="Coverage unknown", events=entries)
