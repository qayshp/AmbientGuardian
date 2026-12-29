# Bringing the clock back into view

[SPIKE-1 · #11](https://github.com/qayshp/AmbientGuardian/issues/11) · [Recovery goal · #4](https://github.com/qayshp/AmbientGuardian/issues/4) · [Recorded setup](orientation-clock-setup.md) · [Physical result](experiments.md#december-18-2026--portal-recovery-trial)

**Recommendation, December 26, 2026 UTC.** Keep the existing Home apps and Day Clock fallback. Make a visible, user-initiated return the supported recovery path until a device demonstrates unaided recovery. Start with a camera-off displacement test on one approved clock. A foreground recovery trial cannot establish whether camera recovery is safe or working.

## What the implementation can do

At [362e80b](https://github.com/qayshp/AmbientGuardian/tree/362e80b) [GuardianClock](../android/clock/src/main/AndroidManifest.xml) is an ordinary launcher entry with a boot receiver. The name “GuardianClock Home” describes a distribution variant. The manifest does not offer an Android Home replacement. [Recovery](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/Recovery.java) schedules bounded attempts with an inexact, [non-waking elapsed-time alarm](https://developer.android.com/reference/android/app/AlarmManager#ELAPSED_REALTIME). Thirty seconds is a requested delay, not a display deadline. [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) arms the check in `onResume` and cancels it in `onStop`. A covering app that causes an orderly stop can therefore leave no retry pending. Abrupt process loss before that callback is a different case.

[Android restricts background launches from API 29](https://developer.android.com/guide/components/activities/background-starts). Permission to receive a boot event does not guarantee a visible activity. A running service, successful call to start an activity or an online tablet cannot confirm what is on screen. Fire OS 7 uses an earlier Android base. Its vendor behavior still needs measurement.

## What to expect by interruption

| Device and build family | Unexpected process loss | Reboot | Sleep and wake | Another app covers the clock |
| --- | --- | --- | --- | --- |
| Portal Go, API 29 | Three automatic attempts blocked in the recorded trial. Manual opening worked. | Three attempts blocked. A prior [Immortal 1.74](https://github.com/starbrightlab/immortal/blob/v1.74/app/src/main/java/com/immortal/launcher/BootReceiver.kt) setup requested its boot apps around five seconds and Home around nine seconds after the broadcast. An early clock flash is insufficient. | The screensaver can replace a released display. Return from it is unverified. | No verified automatic return. Observe the active Home or dream first. Reopen from the launcher if needed. |
| Fire 7 tablet 1, API 28 | Untested. Process loss differs from orderly exit or force-stop. | Earlier MacroDroid booted Day Clock. [Launch on Boot](https://f-droid.org/packages/news.androidtv.launchonboot/) passed only a foreground Test with Day Clock. GuardianClock boot unverified. | Wake option was off. No app return proven. | Untested. Use the ordinary launcher or recent apps. |
| Fire 7 tablet 2, API 28 | Untested independently. | The earlier roughly 26-second result was MacroDroid opening Day Clock. The replacement helper and GuardianClock still need a real boot check. | Wake option was off. Test independently. | Untested. Use the ordinary launcher or recent apps. |

These are separate historical configurations. Verify installed versions and the actual Home, boot list and screensaver before planning a trial. A short interval after a camera failure is insufficient evidence of an app switch. See the [separate camera interruption](experiments.md#december-25-2026--passage-review-and-portal-interruption).

## Options and reversal

- **Ordinary entry.** Use the launcher icon or recent apps. No special role. Count the user's action as manual. Exit deliberately or open Day Clock to reverse it.
- **Existing startup integration.** A supported launcher selector or boot helper could target an ordinary app if the operator approves a separate trial. Test selection, actual reboot and later displacement independently. Preserve all unrelated entries. Record and restore the prior target and wake choices. The observed Immortal Home request could displace a started app. Neither helper promises crash recovery.
- **Optional Home role.** Android's [Home role](https://developer.android.com/reference/android/app/role/RoleManager#ROLE_HOME) requires a qualifying Home activity and is available as a role API from level 29. Verify [availability](https://developer.android.com/reference/android/app/role/RoleManager#isRoleAvailable(java.lang.String)) and an operator-approved system chooser first. API 28 would require a vendor-supported default for [CATEGORY_HOME](https://developer.android.com/reference/android/content/Intent#CATEGORY_HOME). No such path is verified on either vendor. A launcher must provide an accessible exit and access to other apps. Demonstrate restoration of the original default on a disposable device before considering this change. A Home selection cannot itself prove crash recovery. Defer this option.

## Smallest reversible trial

With separate approval and an agreed fallback, use one idle device and keep the current launcher, startup and permissions. **Before even a manual open**, have the operator verify capture is off and camera auto-resume is disarmed. [Resuming the activity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) can start capture from a valid marker. If the state is uncertain, defer the trial. Record the existing display recovery setting separately.

Confirm the clock is advancing. Open another harmless app briefly, then return to the existing Home screen without explicitly exiting GuardianClock. Start an independent timer. Observe which screen wins after any launcher or dream transition. If the clock returns, observe it through **two consecutive minute changes** with no further input. Record elapsed time, interruptions, manual taps and whether it stayed visible. Treat a later takeover or a manual reopen as failing unaided recovery. Restore the prior screen. Record deliberate exit separately and respect Stop throughout.

A crash and reboot each require their own approved trial. No forced reboot, role selection, helper change, screen capture, camera check or physical experiment was performed for this desk review.
