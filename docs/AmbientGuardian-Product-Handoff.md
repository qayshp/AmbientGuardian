# AmbientGuardian

## Product goals, decisions and engineering handoff

**21 December 2026 · Review draft 1 · For the next conversation, developer or coding agent**

**Starting a new session?** Attach this file and use one of the [copyable prompts in section 12](#12-continuation-instructions). For a quick product review, read this overview, the [worked night](#4-a-worked-night) and the [delivery plan](#10-delivery-plan).

[Project](https://github.com/qayshp/AmbientGuardian) · [Reviewed revision](https://github.com/qayshp/AmbientGuardian/commit/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5) · [First engineering issue](https://github.com/qayshp/AmbientGuardian/issues/4) · [Latest physical recovery result](https://github.com/qayshp/AmbientGuardian/issues/4#issuecomment-7836235087)

This document carries the product review forward independently of chat history. It separates the intended outcome from the pilot, records where the review changes earlier plans and gives a way to test the work. It conveys no permission to start capture, change a deployed device, handle household data, publish material or enable a service.

### Read this first

**Give the person in the room a dependable way to orient themselves. Give the caregiver a useful account of activity when they could not be there.** Each should benefit independently. A clock with sensing disabled is a successful use of AmbientGuardian. A small non-imaging sensor can contribute to a useful report without a clock or a camera.

| Who | Question the product should answer | What success looks like |
| --- | --- | --- |
| Person looking at the clock | What day is it? Is it morning or night? What time and date is it? | A glance from the usual chair or bed is enough, including when the network is down. |
| Caregiver in the morning | Roughly how many times was there activity overnight? Where and when? How much could the system see? | A short summary, a supported estimate where possible, and a way to inspect the times or gaps behind it. |
| Caregiver during the day | Was there a possible bathroom trip? Roughly how long did it last? Is there a reason to check now? | The evidence and its limits are visible. Ordinary activity can trigger a temporary reminder. |
| Caregiver preparing for a conversation | Has the pattern changed? What can I responsibly report? | A printable account with comparable time windows, actual intervals, coverage limitations and optional notes. |
| Installer or maintainer | What is working, what has stopped, what leaves the home, and how do I recover? | A clear answer without routinely watching a console or maintaining several services. |

**Where to resume.** The product review is sufficiently defined to proceed. The first engineering priority is M0C, restoring a visible clock after an interruption. Two independent pieces of work can advance alongside it, the orientation display improvements and an offline, synthetic demonstration of overnight reporting. The latter needs coverage records before a quiet night can be distinguished from a broken sensor.

### How to use this document

- **Agreed direction** captures the review. These are product requirements or objectives, including long-term ones. Their presence here says nothing about availability today.
- **Current** describes the dated source and published evidence. Check for changes before acting. The device actually in use may differ.
- **Proposed** marks my translation into design choices, examples, checks or sequencing. These are starting points for engineering. They have no automatic claim to user approval.
- **Open** marks a consequential decision or experiment. Resolve it when it affects the next piece of work. Do not reopen the whole review.
- Requirement IDs stay meaningful if the work moves to a different tracker. Preserve the rationale when changing one. The checks below are proposed ways to show success unless they explicitly cite an existing project gate.

**Navigation** · [Current state](#1-current-state) · [Clock](#2-orientation-clock) · [Activity](#3-activity-and-uncertainty) · [Worked night](#4-a-worked-night) · [Reports](#5-caregiver-review-and-reports) · [Alerts](#6-notifications-and-check-ins) · [Privacy](#7-privacy-and-incident-review) · [Architecture](#8-devices-hub-and-offline-operation) · [Validation](#9-trust-and-validation) · [Delivery](#10-delivery-plan) · [Open decisions](#11-open-decisions) · [Continuation](#12-continuation-instructions)

## 1. Current state

[Public main at review](https://github.com/qayshp/AmbientGuardian/tree/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5) was `3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5`. The [repository handoff](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/handoff.md) is dated December 13 at `2738522`. Read its setup advice alongside the newer [investigation journal](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/experiments.md), [M0C discussion](https://github.com/qayshp/AmbientGuardian/issues/4) and actual code. The December 18 physical trial supersedes “physical behavior is unverified” in the earlier prototype description.

### What exists today

| Component | Verified scope at this revision | Boundary |
| --- | --- | --- |
| [GuardianClock](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) | Standalone Android display, caregiver camera controls, preview and shared capture service. Day Clock remains a separate fallback. | Household-defined day periods and a dedicated nighttime display profile remain work. Automatic foreground recovery failed the latest Portal Go trial. |
| [GuardianNode](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/node/src/main/java/com/qayshp/ambientguardian/node/CaptureService.java) and [protocol](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/protocol/README.md) | Foreground camera, local Stop, newest JPEG in memory, authenticated access and scene signals. A separate Android lab supports experiments. | A newest-frame feed discards superseded frames. A disconnected period cannot be replayed from that feed. |
| [GuardianHub](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/hub/dashboard.py) | The computer polls sources, commonly every two seconds, runs NanoDet and serves a local browser dashboard. Source health, freshness, current evidence, room labels and recent sightings already have a foundation. | A working endpoint proves neither a visible clock nor successful detection. An Android hub under the full workload remains experimental. |
| [Events](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/hub/events.py), [rooms](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/hub/rooms.py) and [history](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/hub/history.py) | The configured computer dashboard stores person-detection onsets and scene events in a private SQLite timeline. Room aliases and historical assignments matter. The demo defaults to in-memory events. | This history lacks a continuous record of usable negatives, coverage intervals, sustained presence and reliable ends. It cannot establish trip counts or durations on its own. |
| [Existing sighting groups](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/tests/test_sighting_groups.py) | Consecutive person notices from the same source and canonical room within 120 seconds can be grouped for display. Other events can break the group. | This is a presentation rule. Never reuse the number of groups as the number of outings. |
| [Archive](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/privacy.md) | Up to 15 days of metadata and separately opted-in event stills, subject to space. Current targets are 10 GiB and a 1 GiB free-space reserve. Oldest stills go first. | A record can outlive its image. The 15-day setting is a pilot policy. Future retention by data class remains open. |

> **Protect the pilot.** Disabling stills, excluding a source, or opening its archive with missing or mismatched settings can remove saved images. Keep the correct settings and archive together. Never point a test, demo, new configuration or exploratory process at a live archive. Use fresh disposable paths for settings, viewer credentials and history. A different port alone does not isolate the demo.

### The recovery result that changes the next task

The [opt-in prototype](https://github.com/qayshp/AmbientGuardian/commit/d60963ba7c6c2759d32832751121a34d2779e301) separates clock restoration from a one-shot attempt to resume previously live capture. Both choices default off. Six simulated recovery checks passed. On December 18, the team tried the prototype on a physical Android 10 Portal Go with both choices enabled, using the build recorded against `a0602ec`.

| Interruption | What happened automatically | What manual intervention accomplished |
| --- | --- | --- |
| Injected application crash | Android blocked three foreground launches. The process returned, the launcher stayed visible and coverage was lost. | Opening the clock resumed the opted-in capture session and fresh hub results. |
| Software reboot | Android again blocked three launches. The settings survived but the previously confirmed live marker disappeared before the receiver tried to launch. | Opening the clock restored the display alone. Manual Start restored capture. |

Two investigations remain separate. One concerns a supported way to regain foreground visibility. The other concerns why the live marker vanished. `CaptureService.onDestroy()` calls `beginStop(null)`, which clears the marker. That is a lead. The shutdown sequence was never traced. No evidence here establishes the cause of the earlier device crash. The Fire devices have no equivalent recovery result. Network or VPN recovery is a separate measurement.

**What earlier performance trials establish.** In a [one-minute trial at two-second intervals](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence), local inference returned 23 and 22 usable results out of 30 on the two Fire tablets and 30 out of 30 on Portal Go. With its camera off and a computer relay, the Portal also returned 30 usable results per Fire. Those figures measure timely usable results. They say nothing about the detector's accuracy. Three simultaneous inputs plus the dashboard and archive remain unproven on Portal. [Tailscale settings and access were investigated separately](https://github.com/qayshp/AmbientGuardian/commit/4ca7a255a37aad45fb8c216d8578d2a710c45db0). Automatic recovery of private remote access after boot still needs its own demonstration.

**Evidence boundaries.** [Host CI](https://github.com/qayshp/AmbientGuardian/actions/runs/50266166507) passed on Windows and Ubuntu at `3f251b8`. [Android CI](https://github.com/qayshp/AmbientGuardian/actions/runs/50264570725) passed at `a0602ec`. Open at review were [#4 recovery](https://github.com/qayshp/AmbientGuardian/issues/4), [#2 activity and optional stills](https://github.com/qayshp/AmbientGuardian/issues/2) and [#1 two-room pilot](https://github.com/qayshp/AmbientGuardian/issues/1), with no open pull requests. [The lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) is historical. No deployed version, permission, camera state, connectivity or present coverage was inferred. This handoff is a review of source and prior results. No application tests or hardware trials were run to prepare it.

## 2. Orientation clock

**Agreed direction.** Treat the clock as a first-class daily aid for a person living with dementia. The person should be able to glance up, get their bearings and continue what they were doing. No interaction, app knowledge, memorization of a rotating display or caregiver explanation should be necessary.

| ID | End goal | Proposed acceptance evidence |
| --- | --- | --- |
| GC-01 | Standalone operation. Start and maintain the display without a camera grant, network, account, inference service or hub. Keep the clock and Stop responsive under load. | Deny camera access, drop the network, stop the hub and stall a source. The local clock still advances. A camera error never covers the clock indefinitely. |
| GC-02 | Show the full weekday, general time of day, accurate numeric hour and minute, full month, day and year together by default. Make AM or PM clear in 12-hour mode. | A single view conveys “Wednesday · Morning · 8:42 AM · September 16, 2026.” Test noon, midnight, date and year changes, locale and time-zone changes, and clock corrections. |
| GC-03 | Give caregivers a small editor for familiar period names and local boundaries, with useful defaults and a safe way to restore them. Accommodate periods that span midnight and shorter routine labels such as Tea time. | A valid schedule covers every minute. Reject conflicts or explain precedence. On corrupt configuration retain the last good or default schedule. Editing a label never changes an overnight report window. |
| GC-04 | Use the available screen intelligently. Keep the locations of key information stable. Preserve generous, legible type, strong contrast, plain language, familiar capitalization, low clutter and a plain background. | Check longest expected names and dates, 9:59 to 10:00, AM to PM, supported screen sizes, orientations and font settings. No clipping, ellipses, scrolling, flashing separators or minute-by-minute layout jumps. |
| GC-05 | Remain comfortably readable at night. Keep caregiver setup, camera preview, alerts and diagnostics out of the normal clock view while preserving required capture notice and easy local Stop. | Check real distance, viewing angle, glare, reflections, dark adaptation and screen brightness. Verify dimming does not erase the day period or silently degrade any nearby sensing. |
| GC-06 | Recover from unexpected interruptions as far as each platform permits. Respect intentional exit, Stop, denied permissions and the independent camera opt-in. Keep the existing Day Clock usable. | Apply the M0C test in section 10. Report automatic, manual or unsupported recovery separately for each device and interruption. |

### What to retain and what to improve

[ClockFace.java](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockFace.java) already uses Android ICU for `hm`, `EEEE`, `yMMMMd` and flexible day-period text via `BBBB`. It handles localized time, weekday, date and day period. It does not provide a household schedule. The [layout](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/res/layout/clock_activity.xml) assigns about 16%, 43%, 22% and 19% of the four weighted rows to day period, time, weekday and date respectively. These percentages describe allocated space. Actual type size depends on content and the available display. The [style](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/res/values/styles.xml) uses auto-sizing with a 12sp floor, near-white text and a muted teal accent on dark navy. A nominal size floor and good source colors alone cannot establish legibility across a room.

**Proposed design experiment.** Start with the existing time-forward layout and one alternative giving the weekday and period more room. Keep the familiar numeric time prominent in both. Fit representative long strings once per display, locale and schedule change. If a user label would make a field unreadable, show that in the editor. A caregiver preview for daytime, just after midnight and the longest date is more useful initially than exposing sizes for every row. Keep an optional simplified face, explicit 12/24-hour selection, custom palettes and per-line controls as candidates. No universal visual hierarchy was established.

**Schedule fixture, entirely illustrative.** An early-hours label runs from midnight to 6 AM, Morning to noon, Afternoon to 6 PM, Evening to 10 PM and Night until midnight. Tea time overrides Afternoon from 3:30 PM until 4 PM. At 3:29, 3:30 and 4:00 the expected labels are Afternoon, Tea time and Afternoon. Try “Late night” or “Early hours” around midnight to see which is least confusing as the weekday changes. Also test a single Night interval from 10 PM through 6 AM. A repeated or skipped local hour must still yield one sensible label. The caregiver's overnight analysis window has its own boundaries.

**Evaluate gently.** Observe ordinary use, including at night. Does the person look again, move closer, ask what a label means or get useful orientation unaided? Ask for preferences when welcome. Avoid testing the person's memory. Keep the familiar fallback available. An optional brief calendar or bedtime message can sit below the clock, expire and be dismissed independently of monitoring. A label such as Tea time is a time cue and need not trigger a reminder.

**Design references.** [Dementia Day Clock](https://github.com/peterthevicar/dementiadayclock) and its [help text](https://github.com/peterthevicar/dementiadayclock/blob/master/app/src/main/res/values/strings.xml) provide functional precedent for period names, boundaries and the midnight wording problem. The [Alzheimer’s Society user panel](https://www.alzheimers.org.uk/dementia-together-magazine/april-may-2017/clocks-and-watches) includes people who valued a larger, clearer precise time. [W3C guidance on consistent visual design](https://www.w3.org/WAI/WCAG2/supplemental/patterns/o1p03-consistent-design/) supports stable placement. These inform the proposed experiment. They do not establish the best layout for an individual.

## 3. Activity and uncertainty

**Agreed direction.** A caregiver often knows by morning that something happened and has no way to reconstruct when, how often or for how long. The first monitoring outcome is a morning account of distinct overnight activity. The second is a useful estimate of bathroom-related trips and approximate durations through the day. Both need to work when the caregiver was away or asleep. The system has no bed sensor in the initial use case. No bedroom or bathroom camera is required. Prefer non-imaging occupancy sensing inside a privacy-sensitive space.

### What the words mean

| Object | Meaning | Example |
| --- | --- | --- |
| Observation | A time-stamped source result, including its capability, quality and availability. A detector output can itself be wrong. | Hallway detector reported a person at 1:12 AM. |
| Event | A recorded change or discrete occurrence produced from observations. | A new person detection began, or a door contact opened. |
| Episode | A related stretch of activity reconstructed from evidence. Preserve the original events and cite them. | Hallway, kitchen, hallway over nine minutes. |
| Possible trip or visit | A route or purpose suggested by one or more episodes and the household layout. One outing can include two destinations. | One outing may include both a kitchen visit and a bathroom visit. |
| Report | A versioned summary for a defined period, with its coverage, assumptions and links back to evidence where retained. | Two likely outings, one other ambiguous observation, one gap. |

**AC-01 · Windows and counting.** Support a configurable local overnight window crossing midnight. 10 PM to 7 AM is the working example. Support daytime and custom ranges. Propose dating a night by its start, using a start-inclusive, end-exclusive window. Preserve events outside the boundary for context where available. Flag an episode already underway or still open. Count its start once across adjacent reports and show overlaps separately. Agree on the final boundary convention before comparing reports.

**AC-02 · Reconstruct conservatively.** Combine repeated detections without multiplying outings. Use room topology, timing, observed direction if available, occupancy or contact evidence, and sensor quality. Explicitly handle lingering, reversing, one missed crossing, overlapping rooms, visitors and multiple people. Keep source events immutable within retention. Store the grouping method and allow recomputation. Time thresholds are proposals to validate per layout. A succession of rooms alone cannot establish that the same person moved through them.

**AC-03 · Bathroom estimate.** In a hallway-only deployment, two plausible passes can support a candidate interval. State what was seen, the elapsed time between passes, the likely interpretation and alternatives. The interval can include walking or waiting. A missing return leaves the end unknown. A nearby non-imaging occupancy sensor may strengthen the estimate. No assertion of bathroom use, toileting or direction from a single hallway detection.

**AC-04 · Kitchen and overnight estimate.** Show likely destinations, rough start and end times, distinct outing counts and activity distribution. Kitchen presence cannot establish eating. A hallway event cannot establish waking or leaving bed. Silence cannot establish sleep. Use “overnight activity” as the default heading. Make the caregiver's question answerable without turning uncertain evidence into a medical or behavioral claim.

**AC-05 · Make uncertainty useful.** Lead with the best supportable estimate when available. Separate additional possible events and unpaired observations. Show the reason for uncertainty, alternatives and exact local timestamps in one drill-down. When evidence is too weak for a count, show the observations and explain why. Avoid arbitrary probability scores. Distinguish a usable negative, a positive detector result, an unusable observation and a missing interval. Keep last sighting time and age visible even when current presence becomes unknown.

**AC-06 · Identity is optional.** Room-level reporting must be useful with unknown identity. If several people may be present, say so. Eventual experiments might use opt-in caregiver status, phone proximity, Bluetooth beacons or other context with a freshness limit. A phone can be left behind. Presence does not establish attention. Absence of a signal does not establish absence of a person. Never suppress a potentially urgent notice on this basis alone. A walker, posture or movement pattern may be a descriptive cue after validation. None identifies a person or establishes their role. No biometric recognition in the pilot.

**AC-07 · Coverage is part of the result.** Track availability by source and question. A functioning kitchen sensor cannot fill a hallway gap. Show usable periods, missing periods, reasons, late data and any uncertainty in time. A healthy sensor may still miss activity. Historical records without sufficient availability evidence carry “coverage unknown.” Never upgrade a past interval to continuous monitoring simply because the hub was running.

## 4. A worked night

**Proposed acceptance fixture.** All names and times below are synthetic. Use a nine-hour local night with no daylight-saving transition. The hall is the shared route to the kitchen and bathroom. A non-imaging occupancy sensor is present in the bathroom. For this fixture the hall alone has a 30-minute coverage gap. Other sources meet their configured availability criteria.

| Local time | Available evidence | Expected interpretation |
| --- | --- | --- |
| 11:18 PM, 11:19–11:25 PM, 11:27 PM | A hall detection, repeated kitchen detections, another hall detection | One likely kitchen-related outing. Nine minutes between hall sightings. Eating and identity unknown. |
| 1:12 AM, 1:13–1:19 AM, 1:20 AM | Hall detection, six minutes of reported bathroom occupancy, hall detection | One likely bathroom-related outing. Eight minutes between hall sightings. Preserve the distinct six-minute occupancy reading. |
| 3:10–3:40 AM | Hall source unavailable | The route was unobserved for 30 minutes. Do not infer whether anyone passed. |
| 5:51 AM | One hall detection, no corroborating destination or return | Additional possible outing, uncertain purpose and duration. |
| 7:00 AM | New kitchen event exactly at the closing boundary | Include it in the next window under the proposed convention. |

**Proposed morning card**

> **Two likely outings overnight, plus one hallway sighting.**  
> 11:18–11:27 PM · Likely kitchen visit.  
> 1:12–1:20 AM · Likely bathroom visit. The occupancy sensor reported six minutes.  
> 5:51 AM · Hallway activity. No return or destination was observed.  
> The hallway was offline from 3:10 to 3:40 AM. Other activity may have been missed. The system could not tell who was present.

The two supported starts were **1 hour 54 minutes apart**. That gives one measured interval. Hall coverage was **8 hours 30 minutes out of 9 hours**. Neither number describes sleep. A caregiver opening the bathroom row should see both hall timestamps and the occupancy interval, with the confidence reduced if corroboration is removed. Removing the last hall pass must remove the paired duration. The sensor's own occupancy reading can still be displayed.

**Additional cases for the same implementation**

| Test | Required outcome |
| --- | --- |
| Full usable coverage, no detections | Say “No activity detected during the monitored window.” Avoid an assurance that nobody got up. |
| No coverage or unknown historical coverage | Show “No usable coverage” or “Coverage unknown” as applicable. Show any retained events. Exclude missing windows from averages of quiet nights. |
| A single outing visits both rooms | Show one likely outing and two possible destinations. The destination totals do not have to sum to the outing count. |
| Two people appear at once, or a visitor passes in the opposite direction | Keep both observations. Avoid a confident single-person route. |
| One source repeats, stalls or sends late data after reconnecting | Preserve independent sources, deduplicate, revise the report visibly where justified. No stale real-time reminder. |
| Time changes, an episode spans midnight, or a device clock is wrong | Use the actual elapsed interval. Preserve local dates and offsets. Flag irreconcilable ordering. Avoid negative durations or double counts. |
| Hub has only the current onset archive | Show available sightings with unknown coverage. Do not synthesize the paired durations or the completeness of the worked example. |

## 5. Caregiver review and reports

**Agreed direction.** A caregiver should get value without constantly watching a dashboard. Start with a morning summary. Let a caregiver quickly check current coverage, last known activity and items needing attention, then inspect a timeline, manage reminders or prepare a report. Keep installation and diagnostics separate from routine care.

| ID | Capability | Proposed definition of done |
| --- | --- | --- |
| RP-01 | Time and place | Choose overnight, day or a date range. See distinct activity, possible destinations, approximate durations, unresolved sightings and gaps. Open a row to inspect supporting times and sources. |
| RP-02 | Frequency | Show total, mean and median by comparable monitored day or night. Give the number included, excluded and partial. Include true monitored zeros. Keep uncertain additional candidates separate. |
| RP-03 | Spacing | Calculate real intervals between qualifying starts within a comparable window. Optionally show end-to-next-start gaps separately. Show sample size, typical spacing and distribution. |
| RP-04 | Duration and distribution | Show duration estimates, missing ends, clustering and time-of-day distribution. Separate occupancy readings from hallway spans. Indicate when a time bin had little or no coverage. |
| RP-05 | Context and change | Let caregivers add brief optional notes to an event, period or report. Distinguish a human correction from source evidence. Surface changes in schedule, placement, firmware or coverage when interpreting trends. |
| RP-06 | Portable record | Preview, print or export a selected period with definitions, coverage, counts, estimates, annotations chosen for inclusion and report generation time. Keep images excluded by default. The caregiver decides what to share and with whom. |

**Proposed calculation rules.** Compute elapsed time from reliable timestamps. Do not divide nine hours by the number of trips to estimate spacing. A night with zero or one qualifying start contributes no interval. Avoid joining separate nights, bridging an unobserved stretch or inventing an end for an open episode. Show a marked partial window separately until an inclusion rule is set. A report containing two covered nights with counts zero and two, plus a third completely unobserved night, has a mean of one across two nights. Report the third as unavailable. A local night spanning a clock change can contain eight or ten elapsed hours.

**Longer term.** Begin with descriptive statistics and explicit caregiver rules. Compare an individual's recent pattern with their own comparable baseline only after coverage and history support it. Show what changed, over what period and how much usable data supports the difference. Flag sustained differences for human review. A placement change can mimic a behavior change. An explanatory note does not establish causation. Keep notes lightweight, avoid automatic training from corrections, and leave medical records, diagnosis and automatic clinician contact outside scope. Printable HTML, PDF, CSV and JSON are format candidates.

## 6. Notifications and check-ins

### What deserves attention

**NT-01 · Agreed direction.** Distinguish a scheduled digest, an ordinary time-sensitive reminder, a possible welfare concern and a device or coverage problem. The caregiver determines what should interrupt them. Silence and missing data must remain distinguishable. An ordinary event may be exactly the event a caregiver needs to hear about today.

**NT-02 · Proposed rule interface.** Begin with editable templates in plain language. Underneath, support a condition, room or source, schedule, first occurrence or recurrence, evidence requirements, expiration, recipients, channel, permitted detail, quiet hours, repeat limits, acknowledgement and failure handling. Provide preview, test, pause, cancellation and a visible list of armed rules. The user should never need to write code. Detailed choices depend on the rule. A schedule-only reminder should work with no monitoring.

**NT-03 · First morning reminder.** A caregiver may need to help with a one-off morning task before a bathroom visit. Waiting for a completed trip would miss the opportunity. This use case needs an early trigger from a new qualifying observation.

1. Arm a one-time rule for tomorrow, for example from 5 AM to 10 AM local time. Choose the approach sensor, permitted destinations and wording. Preview what bystanders or a provider could learn.
2. At the first fresh qualifying approach, notify the caregiver promptly. If separately chosen, display a brief message in the caregiver's own words, for example “Please check with me before going in.” Avoid claiming that help is on its way without confirmation.
3. Describe the trigger accurately. A hallway sensor may see the wrong person or miss the first approach. It cannot determine whether this is the first urination of the day. Show any preceding coverage gap.
4. Suppress duplicates and preserve the rule's fired state across restarts. Distinguish sent, accepted by the provider, acknowledged and completed where observable. Offer deliberate rearming after a mistaken trigger. Expire the rule even if it never fired.
5. If the source was offline or the notification failed, show that outcome. Never replay an expired instruction after synchronization. Keep the sensitive reason private unless a specific recipient and channel were authorized to receive it.

**Proposed check.** An event at 4:59 AM is outside the window. Three reports of the same 6:14 AM approach produce one rule activation. A restart at 6:15 AM cannot retrigger it. A delayed 6:14 AM event first arriving at 10:30 AM belongs in history. Test cancellation, wrong-person reports, missing coverage and a failed delivery independently.

### Who gets what

| ID | Agreed destination | Boundary and suggested test |
| --- | --- | --- |
| NT-04 | Local history, dashboard and local delivery | Retain locally authorized history when internet service fails. Show that remote delivery is unavailable. Verify which prompts still work if the hub also fails. |
| NT-05 | Remote summaries and notifications are a core product goal | Allow an explicitly chosen external push or messaging provider. Offer a generic notice, a brief summary or approved detail per recipient and channel. A caregiver away from home should be able to receive a useful notice without a VPN. |
| NT-06 | Home automation or shared speakers are optional | Treat provider routing and bystander exposure as separate choices. A local automation can still relay data externally. Preview the exact payload. Avoid sensitive spoken details and automatic photo attachments. |
| NT-07 | Convenient remote dashboard and evidence review are explicit later goals | Require authenticated, revocable access. Grant dashboard, images and exports separately. Test denied and revoked viewers. Keep camera endpoints private. A private VPN is one possible route, with setup burden weighed against alternatives. |

A provider may learn metadata even from generic content. Communicate that before enabling delivery. Keep provider integration replaceable and the local system useful without enrollment. A notification is never evidence that a human saw it. Escalation paths, recipients and timeouts require an explicit decision. **The current pilot forbids automatic external alerts and audio.** Keep all external delivery tests simulated until the project's policy and deployment permissions are deliberately revised.

### A later human check-in

**WC-01 · Agreed direction.** Favor a short, familiar yes/no question such as **“Do you need help?”** over an open-ended conversation. First support one-way text reminders. A later interactive trial could prompt once, wait, repeat within configured limits and increase volume only within a comfortable bound. Distinguish a request for help, a negative response, an unclear response, silence and an unavailable device or input. Let a caregiver review the result and decide what comes next. Silence alone establishes neither safety nor an emergency.

**Proposed safeguards.** Evaluate an accessible visual response before assuming speech recognition is necessary. Any microphone use would require its own privacy decision and permission. Stop after a short bounded exchange and preserve the clock. A cue about how to ask a familiar assistant for music or a call could be useful. Building a general voice assistant, continuously listening or autonomously dispatching emergency services is outside scope.

## 7. Privacy and incident review

**Agreed direction.** A useful activity history should be possible without saving photos. The project should make image retention a conscious, informed choice for each source. Even a sequence of timestamps and room names can reveal private routines. Protect metadata as well as pictures.

| ID | Decision | Required behavior |
| --- | --- | --- |
| PV-01 | Location and consent | Prefer the least intrusive sensor that answers the question. Use non-imaging sensing inside a bathroom. Agree on purpose, scope, notice, viewing, duration and how to stop with everyone potentially affected. Revisit when household participation changes. A sign or family relationship alone cannot settle consent. |
| PV-02 | Live sensing | Let clock-only operation stand alone. Distinguish enabling a camera, processing a frame on the device, transmitting it privately to a hub, viewing it live and retaining it. Show where processing occurs. Preserve obvious local control, visible operation and Stop. |
| PV-03 | Optional stills | Default storage off per source. Explain purpose, recipients, location, duration, deletion and what enabling or disabling changes. A testing mode should have a visible state, explicit end and automatic expiry. A developer's local preference must never become a new installation's default. |
| PV-04 | Data lifetime | Give structured observations, episode summaries, long-term statistics, images and incident holds separate retention policies. Prefer shorter image lifetimes. Apply time and space limits, protect free space and expose any loss. Define what happens to derived data, backups and exports. |
| PV-05 | Access and transfers | Restrict live viewing, retained images, incident preservation, remote access and export independently. Make grants revocable. Provide a way to see who can access what. Keep private details out of routine logs and public records. |

### Preserving a possible incident without requiring a perfect detector

**IN-01 · Manual first.** A caregiver may discover an incident later, when the person cannot recount what happened. Let the caregiver select a local time or range and preserve available evidence before, during and after it across relevant sources. Include observations, room assignments at the time, gaps, alerts and acknowledgements, authorized stills and a separate caregiver note. Show a preview of what actually remains. Allow a metadata-only incident. If there were no saved pictures or they expired, say so plainly. This should work even if no algorithm flagged the event.

**IN-02 · Optional later experiment.** A sustained unusual floor-level observation or another explicitly defined combination of signals could place already authorized material on a short, reviewable hold. A hold can use a more sensitive threshold than a notification because their costs differ. Require a quota, deduplication, expiry, visible reason, deletion and a deliberate way to keep selected material longer. Measure missed incidents, nuisance holds and retained volume before adoption. A person visible near the floor may be kneeling or retrieving something. Use observable descriptions. A fall remains a hypothesis.

**Open before implementation.** Decide whether and how holds interact with revocation, source removal, exports and explicit deletion. Never silently override a deletion choice. A prospective image buffer needs separate authorization and its own limits. The structured offline queue confers no image permission. No continuous recording, retroactive capture or guaranteed evidence. The current pilot's purge behavior in section 1 takes precedence until a tested migration changes it.

**Proposed checks.** With stills off, an incident contains only authorized metadata. With two sources and one opt-in, only that source can supply a still. Expiry and storage pressure leave an honest “image unavailable” state. Test deletion, denied viewers, restored backups and storage exhaustion with disposable fixtures. A failed detector must not prevent manual selection.

## 8. Devices, hub and offline operation

### Use one household timeline

**AR-01 · Agreed direction.** Support a logical local hub that accepts different kinds of evidence. Some devices are displays, some observe, some infer and some combine roles. Put inference where available hardware can run it reliably. Prefer compact local observations when a source can produce them. Keep the clock responsive by bounding work independently for each source. No cloud inference is required or permitted in the pilot.

| Role | Responsibility | Examples or constraints |
| --- | --- | --- |
| Display | Local time and routine cues, optional caregiver controls | An older Android phone or tablet. Camera permission can stay denied. |
| Source | Report its actual capabilities, timestamps, availability and observations | Camera with a private newest-frame endpoint, on-device person detector, door contact, motion or occupancy sensor. |
| Inference worker | Convert authorized inputs into explicit results with freshness and quality | On the source, another local device or hub. Skip stale work. Never let one blocked source starve the others. |
| Hub | Pair sources, retain authorized history, combine observations, calculate coverage, apply rules and serve the caregiver | Existing computer first available for development. Measure Android and computer candidates under comparable conditions. |
| Caregiver interface | Summary, status, evidence, rules, reports and configuration | Local browser first. Additional delivery and remote review are separate integrations. |

**AR-02 · Hardware decision.** The original Android-only aspiration is relaxed. Keep the Portal Go hub as a serious experiment. A reused always-on desktop, laptop or mini PC can be a primary supported hub if it simplifies reliable operation. Compare recovery without an interactive login, local network independence, energy, thermal behavior, storage, skill required, update cost and long-term maintainability. Start with one supported host path. No commitment to support every operating system. Document unavoidable unlock, encryption or restart constraints. Do not solve them by quietly weakening device security.

**AR-03 · Affordability.** Reuse equipment where practical and allow inexpensive new sensors when they fit better. Evaluate total cost, including power, batteries, mounting, privacy, support, failure replacement and recurring fees. Avoid a required subscription or cloud identity for local basics. No fixed dollar ceiling or manufacturing project was chosen.

**AR-04 · Candidate sensors and adapters.** Try an inexpensive non-imaging occupancy source near the bathroom use case first. ESP32 boards with locally attached sensors, passive infrared motion, millimeter-wave presence, magnetic contacts, infrared beams and ultrasonic distance sensors are possibilities. Motion can stop while a person remains in a room. A door opening cannot establish a visit. Check placement, missed still occupants, through-wall detections, pets, range and reset times. HTTP, MQTT, ESPHome and Home Assistant are candidate integration paths. Select one small adapter by measured need. [Nym Scout](https://usenym.com/scout) was an example of appealing packaging and cost. Confirm actual availability, local access, privacy and interoperability before relying on it. No vendor or protocol is a prerequisite.

**AR-05 · Installation.** A technically capable installer is acceptable initially. Daily caregiver use should need little administration. Work toward guided installation by a nontechnical caregiver. Aim for deliberate pairing with capture off, human-readable room names, source replacement, reconnect after address changes, clear last-good status, configuration backup and restore, and safe upgrades that preserve settings, permissions and history. Avoid hardcoded secrets, recurring manual logins and routine dependence on a development computer. Preserve the distinction between the household's chosen hub and a developer's tools.

### Proposed minimum data contract

Extend [the existing protocol](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/protocol/README.md) compatibly. This is a conceptual model for the next design review, with no mandated database schema or transport.

| Record | Minimum information for a useful first report |
| --- | --- |
| Source and placement | Stable source ID, capability, room ID and assignment effective time, placement version, expected cadence or event-only semantics, buffering ability. Renaming or moving a source must preserve history. |
| Observation | Stable event key, source ID, boot or session generation, sequence when available, observed time, received time, time quality, type, value, freshness, usability and origin. Model or adapter version where relevant. |
| Coverage interval | Source, start, end or still open, usable or unknown state and reason, enough timing detail to distinguish late results, intentional Stop, outage, clock error and queue loss. |
| Episode and interpretation | Contributing evidence IDs, start and end bounds, possible rooms and route, alternatives, uncertainty reasons, method version and revisions. A human note remains distinguishable. |
| Report and rule delivery | Window and time zone, inclusion criteria, coverage denominator, generation time, revisions, rule and occurrence ID, allowed destination, attempt state and acknowledgement if available. Avoid duplicating sensitive payloads. |

Use local wall time for familiar schedules, absolute instants and offsets for ordering across devices, and monotonic elapsed time within a valid clock domain for freshness and duration. Never compare raw uptime across reboots or devices. If clocks disagree materially, preserve that uncertainty. Scene motion, lighting changes or an unusable frame cannot establish a person. Expire stale evidence while keeping the age of the last valid result.

### Offline is several distinct cases

**OF-01 · Agreed direction.** Continue useful work locally when possible. Buffer bounded structured observations on capable devices and synchronize after reconnect. Tell the caregiver what actually survived.

| Condition | Expected behavior | Recovery check |
| --- | --- | --- |
| Internet unavailable, home network and hub healthy | Clock, local sensing, processing, history, local viewing and supported local prompts continue. Remote channels may fail. | Test a cold start without internet. Mark failed or delayed delivery honestly. |
| Hub down or home network split | Independent clocks continue. Capable sources keep local observations within consent and storage limits. Simple or frame-only sources may lose coverage immediately. | Reconnect, replay eligible observations and disclose irrecoverable gaps. An empty queue does not establish no activity. |
| One source stalls or returns unusable data | Other sources continue. Current evidence for the affected source goes unknown once stale. | Resume on fresh observations. No delayed stillness warning or stale time-sensitive instruction. |
| Queue fills, power fails or source reboots | Bound storage. Preserve session boundaries, sequence and any known loss. Respect Stop and revocation. | Explain overflow, duplicates, missing intervals and clock uncertainty. Never silently invent missing history. |
| Late or duplicate observations arrive | Deduplicate using stable occurrence identity. Use original event time for history. | Update affected episodes and reports visibly. Reprocessing the same input must not multiply counts, reminders or holds. |

**Practical distinction.** A local motion sensor that only sends changes may be quiet for hours while healthy. Define a heartbeat, a validity interval or an explicit “availability unknown” capability. A stream of current camera frames can provide sampling coverage even when no people are detected. The two sources need different health checks.

**Proposed implementation.** Keep structured event synchronization separate from newest-frame sampling. Use bounded persistent queues where feasible, durable acknowledgement after ingestion, retry with backoff and explicit loss markers. Test reordered delivery and restart before acknowledgement. The current newest-frame protocol lacks this mechanism. Do not add a backlog of photos by accident.

## 9. Trust and validation

**Agreed direction.** Make room for experimentation without asking the caregiver to guess which features they can rely on. Make it easy to tell what has been tested, whether the system is working right now and how much a particular interpretation deserves confidence. These are three independent questions.

| Question | Proposed language | Example |
| --- | --- | --- |
| How mature is this feature? | Experimental · Beta · Validated for stated conditions | “Bathroom visit estimates are experimental. Short hallway trials only.” |
| Did the system have useful coverage? | Live · Delayed · Partial · Unavailable · Unknown | “Hallway unavailable from 3:10 to 3:40 AM.” |
| What supports this particular conclusion? | Observed · Likely · Possible · Unknown, with a short reason | “Possible bathroom visit. Two hallway sightings eight minutes apart. Direction unknown.” |

**QA-01 · Proposed advancement criteria.** Experimental means there are examples or a prototype and material limits remain. Beta means repeatable tests and supervised trials support a specified use, with known limitations and an easy way to disable it. A scoped validation statement should name the hardware, placement, lighting, version, duration, sample, criteria, observed errors and unresolved cases. Reserve it for evidence reviewed against those criteria. No badge means safety, certification or universal reliability. A well-tested feature can still produce an uncertain event.

**QA-02 · Evidence to collect.**

1. Replay synthetic timelines and public fixtures with provenance. Check grouping, coverage, midnight, clock drift, expiry, outage and Stop deterministically.
2. Exercise actual devices under representative load. Separate on-screen time, successful capture, fresh inference, archive writes, delivery and acknowledgement. Verify power, heat, sustained operation and recovery.
3. With authorization and consent, compare short supervised trials to independent observer marks. Include ordinary motion, stillness, dim lighting, occlusions, walking aids, visitors, reflections and television images. Use safe ordinary positions. Never stage a dangerous fall.
4. Score proposed notifications silently before enabling them. Report supported and missed episodes, false notices per monitored hour, duplicates, delay, coverage gaps, unresolved cases and duration errors. Inspect both false positives and misses. A low alert count with poor coverage is uninformative.
5. Reassess over comparable days and nights. Record changes in placement, hardware or software. Review real usefulness and burden with the caregiver before raising reliance. Revalidate after material changes.

**Proposed caregiver wording.** Put a short explanation beside a feature the first time it is enabled and keep the limitations easy to find. For example, “Experimental · May combine two visits or miss a return. Tap a visit to see the original times.” A status page can give the underlying test conditions. For an ongoing outage, use the affected room and last successful time. Reserve uncertainty about a particular visit for that visit. This avoids a vague warning on every screen.

**QA-03 · Limits.** Set thresholds for each use case before judging the trial. A morning digest, a time-sensitive reminder and a possible emergency have different costs of delay or error. No universal performance threshold was agreed. No medical diagnosis, guaranteed fall detection, automatic emergency action or assurance of safety. A person looking at the clock should never have to interpret experimental badges or system diagnostics.

## 10. Delivery plan

**Proposed sequencing.** The product stages below describe usable outcomes. The repository's [M0–M6 sequence](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/deployment-proposal.md) describes deployment evidence and rollout. Keep both. A reporting prototype can be developed on the existing computer without waiting for a Portal hub. A working prototype is insufficient reason to deploy it.

| Stage | Useful result | Exit evidence |
| --- | --- | --- |
| 1A · Dependable clock and controlled capture | The display remains independently usable. Interrupted sessions and intentional Stop behave predictably. | M0C evidence per device or a documented manual fallback. Continued access to Day Clock. |
| 1B · Orientation and readability | Familiar periods, clear time and date, stable full-screen fit, comfortable night presentation. | GC-01 through GC-06 tests, followed by ordinary-use review. Can proceed alongside 1A. |
| 2 · First morning summary | Current history shown honestly, new coverage tracked, possible overnight activity reconstructed from synthetic and then consented data. | Section 4 passes with no saved images. A caregiver can explain what is known, what is inferred and what was missed. |
| 3 · Daytime trips and reports | Evidence-backed route and duration estimates, spacing, distributions, optional notes, print or export. | Compare to independent observations. Test single passes, different people, long gaps and biased coverage. |
| 4 · Timely help for the caregiver | Temporary and recurring rules, early reminder, remote summaries and notifications. | Silent rules first. Verify expiry, deduplication, disclosure, failure and acknowledgement. Require an explicit policy revision before external delivery. |
| 5 · Broader deployment | Additional non-imaging sources, measured hub choice, offline synchronization and convenient authenticated remote review. | Real outage and restoration trials, access denial and revocation, tested migration. Begin adapter and access design earlier where useful. |
| 6 · Patterns and incident review | Contextual comparisons, manual incident preservation and optional bounded holds. | Evidence retained only within policy. Show sustained changes and nuisance rate. Manual selection can move earlier once retention rules are settled. |
| 7 · Human check-ins and easier adoption | Bounded yes/no check-ins when appropriate, caregiver-led setup and recovery. | Demonstrate acceptable burden, accessible input, safe handling of silence or device failure, and installation by someone outside development. |

Privacy, affordability, offline behavior, evidence quality, access control and caregiver workload apply from the first change. Build the local reporting and notification interfaces early even when remote delivery is disabled. Improved installation is a continuing objective.

### Reconcile with the existing engineering plan

| Existing work | Carry forward | Change or qualify |
| --- | --- | --- |
| M0C · [#4](https://github.com/qayshp/AmbientGuardian/issues/4) | First engineering priority. Keep display recovery and camera recovery independent. | The physical prototype failed automatic launch on Portal Go. Use the newer evidence. |
| M0A and M0B | Installer experiments and three-source capacity tests can proceed independently. | A successful test installer or emulator upgrade proves little about recovery on physical hardware. Compare the Android hub to a reused computer on the same workload. |
| M1 and M2 | Durable release identity, verified upgrades, direct private pairing and revocation. | Preserve camera-off pairing. Technical setup is acceptable initially. Avoid imposing a VPN on every caregiver to receive a notice. |
| M3 | Demonstrate serving, private viewing, history migration, restore and failure recovery. | The earlier plan prioritizes Portal and treats the computer as fallback. The product review accepts a computer as a primary host. Choose a supported path using measured results and document it before migration. |
| M4–M6 | Attended rollout, mixed versions, outage trials and sustained operation including the planned seven-day fixture soak. | Carry forward gates for the selected topology. Track display, sensing, hub, network and delivery independently. No change to live deployment follows from this review. |

### Three bounded starting tasks

**A · The first engineering task, M0C.** Read [Recovery.java](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java), [ClockActivity.java](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java), [CaptureService.java](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/node/src/main/java/com/qayshp/ambientguardian/node/CaptureService.java), [the manifest](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/main/AndroidManifest.xml) and [RecoveryTest.java](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/android/clock/src/test/java/com/qayshp/ambientguardian/clock/RecoveryTest.java).

- Trace the lifecycle and write a transition table for unexpected process loss, orderly teardown, confirmed exit, in-app Stop, notification Stop, permission loss, camera error, application replacement, reboot and retry exhaustion. Distinguish leaving the activity from explicitly disarming recovery.
- Add focused regression tests before changing lifecycle behavior. Protect both default-off controls and the one-shot, previously-live requirement. Treat uncertain authorization conservatively. Updating or restarting must never defeat Stop.
- Investigate supported ways to return the display to the foreground independently of the live marker. Explain any required user action or privilege. Do not change the launcher, bypass Android protections or add aggressive retries. A marker fix alone cannot prove visible recovery.
- **Existing physical gate for a separately approved trial.** Start with cameras off. Test interruption types separately. After the launcher settles, the clock must be visible and advance through two minute changes without intervention, computer, hub or network. Record delay, build and interventions. Demonstrate manual fallback if blocked. Test opted-in capture separately with fresh dashboard evidence and a working Stop.

**B · Clock usefulness.** Implement a pure local schedule evaluator and tests for GC-02 through GC-04 before a large settings interface. Retain the system-localized fallback. Produce side-by-side previews for two layout choices, long labels and the day/night examples. Agree on the better layout from use. Keep capture behavior unchanged.

**C · The first monitoring task.** Use a clean synthetic dataset and an isolated computer hub. First show existing sightings with coverage explicitly unknown. Then add prospective coverage records, stable evidence references and a deterministic report builder for section 4. Present the summary, local timestamps, inferred visits and gaps with a drill-down. Add tests near [events](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/tests/test_events.py), [history](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/tests/test_history.py), [groups](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/tests/test_sighting_groups.py), [rooms](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/tests/test_rooms.py) and [dashboard](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/tests/test_dashboard.py). Defer a learned classifier, external delivery and actual household capture. This slice should answer a useful morning question before it tries to detect exceptional incidents.

## 11. Open decisions

Use these as a queue, one at a time. The broad product direction is settled. Prefer an experiment or reversible choice where it can answer the question.

| When | Question still open | Suggested way to resolve it |
| --- | --- | --- |
| M0C | Which interruptions permit automatic foreground recovery on each device? What cleared the marker? | Trace the paths, test them independently, document supported fallbacks. Make no unattended claim on simulated results alone. |
| Clock polish | Which local terms, boundaries, visual emphasis, brightness and optional format work best? | Offer a short preset and preview. Compare ordinary use of two layouts. Avoid expanding into a theme editor. |
| First report | Which sources observe the route? How should a pause, overlap or partial night affect the estimate? | Use an abstract room map, a few labelled examples and a visible grouping rule. Set the minimum coverage for comparisons only after seeing gaps. |
| First reminder | What counts as an early enough approach? What delay or false-trigger rate is acceptable? | Score silent activations. Choose whether a missed delivery should retry or request human review before allowing real prompts. |
| Saving evidence | How long should each data class survive? What happens to holds when consent changes? | Set retention, deletion, quota and access rules before introducing holds. Rehearse expiry and restoration on synthetic data. |
| First remote channel | Which provider and payload meet the need? Who gets which detail? | Compare privacy, reliability, subscription costs, support burden and a lost-phone scenario. Explicitly authorize the exact recipient and data before activation. |
| Hub and adapter | Which host and first non-imaging sensor offer dependable operation at low cost? | Compare power, login and boot behavior, memory, temperature, availability, dropped input and maintenance using the same fixtures. Verify offline support. |
| Later capabilities | When are patterns, role hints, automated holds or check-ins useful enough? | Define benefit, uncertainty and acceptable nuisance rate first. Leave the feature experimental or off if the evidence is weak. |

**Decisions to carry forward.** A useful orientation clock and a useful morning account are both central. The clock must stand alone. The caregiver needs the best supported estimate and inspectable evidence. Recognition of individuals is optional. A technically skilled installer is fine initially. Android-only operation, a fixed hardware budget, full visual customization, a comprehensive medical record and a general assistant are outside the requirements. Remote notices are core. Remote dashboard and image access are distinct later goals. A future feature request does not silently relax privacy restrictions.

## 12. Continuation instructions

### Paste into a new planning chat

> I’m continuing AmbientGuardian. Use the attached product handoff as the record of our review. Read the first page and the relevant sections before asking questions. Keep agreed goals, proposals, current code and hardware evidence separate. Check for newer project evidence if available. We have finished the broad discovery discussion. Focus next on a concrete decision or deliverable. If no narrower task is specified, walk me through the first morning report using the worked night, including what the existing system can and cannot support. Raise only consequential unresolved choices, one at a time. Preserve household privacy and leave deployed systems untouched.

### Paste into Codex or another engineering agent for documentation reconciliation

> Work in qayshp/AmbientGuardian. Use the accompanying AmbientGuardian-Product-Handoff.md as product context. First inspect repository instructions, status, branch, upstream, current issues, PRs, CI, dated experiments and actual source. Preserve concurrent work. Reconcile the review into a small durable product-goals document and minimal cross-links or corrections in the existing handoff, roadmap and deployment proposal. Preserve the historical evidence, especially the December 18 Portal recovery trial and any newer results. Identify conflicts explicitly. Separate accepted requirements, implementation proposals, pilot restrictions and demonstrated behavior. Keep M0C first unless newer evidence resolves it. Retain the distinction between a supported computer hub and the Android experiment, and between future remote notices and current restrictions. Use synthetic examples only. Check links and report the diff, tested revision, unresolved decisions and next acceptance test. Keep this task documentation-only and local. Do not publish, operate hardware, access private archives or activate services.

### Paste into a coding agent when ready for implementation

> Continue AmbientGuardian using the attached handoff and current repository instructions. Verify whether issue #4 is still open and whether the December 18 result has been superseded. If unresolved, take only section 10 task A, the non-device portion of M0C. Write lifecycle regression tests, trace foreground recovery separately from the live-session marker, make the smallest justified change and document remaining platform limits. Preserve independent default-off controls, intentional exit, Stop, errors, permissions and the fallback clock. If M0C has already been resolved, verify the evidence and identify the next unsatisfied acceptance criterion before changing code. Work with synthetic or public inputs only. No device operations, deployment, external delivery, household data or repository publication under this prompt. Return the change, evidence, failures, untested scope and exact next check.

For an independent reporting session, replace task A with task C, explicitly limiting the work to synthetic data and a local computer dashboard. For clock design, choose task B separately. Avoid combining lifecycle changes, report modeling and remote delivery in one patch.

### Engineering entry points and checks

1. Read [AGENTS.md](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/AGENTS.md), [CONTRIBUTING.md](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/CONTRIBUTING.md), [handoff](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/handoff.md), [architecture](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/architecture.md), [privacy](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/privacy.md) and [roadmap](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/roadmap.md). Follow the corresponding current files in the checkout. Verify [issues](https://github.com/qayshp/AmbientGuardian/issues), [pull requests](https://github.com/qayshp/AmbientGuardian/pulls), [builds](https://github.com/qayshp/AmbientGuardian/actions) and [releases](https://github.com/qayshp/AmbientGuardian/releases). Pinned links preserve what was reviewed here.
2. Inspect the checkout before switching branches or fetching. Verify the intended remote privately. Preserve uncommitted work and compare the local and upstream revisions. If offline, report the known local SHA and what could not be verified.
3. Use the smallest relevant checks from the current contributor guide. The commands below are reproduced for the reviewed revision, from the repository root. Use a fresh environment and disposable fixtures. None of the commands requires a physical device.
4. For a browser demo, follow [isolated dashboard instructions](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/CONTRIBUTING.md#isolated-dashboard) and the [two-room rehearsal](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/two-room-pilot.md). Use new settings, key, browser profile and history paths. Keep any real credentials, device IDs, addresses, images, logs, household maps and archives outside version control and shared prompts.
5. Before any future physical trial, follow [the device boundaries](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/CONTRIBUTING.md#physical-and-deployment-boundaries) and [clock setup guide](https://github.com/qayshp/AmbientGuardian/blob/3f251b81828f2c61bbb525ef4f0d5f69c24ca5c5/docs/orientation-clock-setup.md). Arrange the specific target, current consent, notice, duration, restoration and operator availability. Preserve Day Clock and its data, launchers, startup, package verification and connectivity. No deployment, installation, reboot, migration, special access or service change follows from this document.

**Host checks** with CPython 3.12 in an activated clean virtual environment

```sh
python -m pip install --only-binary=:all: -r hub/requirements.txt
python -m pip check
python -m unittest discover -s tests -v
```

**Android checks** with JDK 17, Android SDK Platform 35 and Build Tools 35.0.0. On Windows use `.\android\gradlew.bat` in place of `./android/gradlew`.

```sh
./android/gradlew -p android :clock:testDebugUnitTest :node:testDebugUnitTest :m0test:testDebugUnitTest :m0test:lintDebug :app:assembleDebug :clock:assembleDebug :node:assembleDebug :m0test:assembleDebug
```

**Leave the next person a usable record.** Update affected documentation alongside meaningful changes. Record the date, agent or author and model if known, exact revision tested, changed requirement IDs, decisions and reasons, failed approaches, evidence and its limits, tests run or skipped, remaining risks, and one specific next action with a pass condition. Link to existing records instead of copying the whole journal. Keep sensitive artifacts private. When a device result contradicts an earlier plan or a simulated pass, preserve both and make the operational conclusion unambiguous.

