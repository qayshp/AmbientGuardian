"""Experimental detector transitions. One instance per camera, no persistent history."""


class Activity:
    def __init__(self, max_gap):
        self.max_gap = max_gap
        self.session = None
        self.last_seen_at = None
        self.last_state = None
        self.quiet_since = None
        self.unavailable = False

    def observe(self, row, now):
        visible = row["person_visible"]
        usable = row["health"] == "ok" and row["freshness"] == "fresh" and visible is not None
        event = None
        if not usable:
            if not self.unavailable:
                event = "monitoring_unavailable"
            self.unavailable = True
            self.last_seen_at = self.quiet_since = None
            self.last_state = None
        else:
            continuous = (self.session == row["session"] and self.last_seen_at is not None
                          and 0 <= now - self.last_seen_at <= self.max_gap)
            if not continuous:
                event = "monitoring_resumed" if self.unavailable else "initial_observation"
                self.quiet_since = None
            elif self.last_state != visible:
                event = "person_detected" if visible else "detection_ended"
            self.unavailable = False
            self.last_state = visible
            self.session = row["session"]
            self.last_seen_at = now
            if visible and row.get("motion") is False:
                if self.quiet_since is None:
                    self.quiet_since = now
            else:
                self.quiet_since = None
        duration = None if self.quiet_since is None else round(now - self.quiet_since, 2)
        return {"event": event, "visible_low_scene_change_s": duration}
