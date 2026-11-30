# AmbientGuardian

Giving old devices a new purpose in caring for people.

Local-first ambient awareness and assistive monitoring using repurposed Android devices and distributed computer vision. This private feasibility project investigates whether an orientation clock can also provide a useful visible-person signal.

**GuardianClock** is the orientation display. **GuardianNode** captures or analyzes a camera input. **GuardianHub** runs inference and aggregates observations. The initial deployment keeps the already-configured clock and runs reversible experiments alongside it.

The initial scope is visible people and sensor health. A negative detection in a usable image describes the detector's output for that image. Missing frames, failed inference and unavailable monitoring require an explicit unknown state. Care decisions and automatic emergency notifications are outside this prototype.
