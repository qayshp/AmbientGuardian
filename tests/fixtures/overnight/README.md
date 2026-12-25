# Synthetic worked night

[The product handoff](../../../docs/AmbientGuardian-Product-Handoff.md#4-a-worked-night) supplies the times, layout and proposed interpretations. The dates, fixed UTC offset, synthetic IDs and intermediate kitchen detection at 11:22 PM were chosen for this test. No device or household data was used.

Use only [worked_night.json](worked_night.json) as input. The hall is the shared route to the kitchen and bathroom. The bathroom sensor reports a non-imaging occupancy interval. Each coverage span is explicit and applies only to the named source and capability. All intervals include the start and exclude the end. The 7 AM kitchen event exercises the next window.

[expected.json](expected.json) contains test targets. For the missing-return case, omit observation `h4` from a copy of the input. The occupancy reading still lasts six minutes, but the elapsed time between hall sightings becomes unknown. These synthetic interpretations do not establish identity, behavior or sleep.
