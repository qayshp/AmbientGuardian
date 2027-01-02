# Can GuardianClock recover a saved Wi-Fi connection on its own?

[SPIKE-11 · #161](https://github.com/qayshp/AmbientGuardian/issues/161) · [Simulation](wifi_recovery.py) · [Offline tests](../tests/test_wifi_recovery.py) · [Passive warning #159](https://github.com/qayshp/AmbientGuardian/issues/159) · [Quick Settings #160](https://github.com/qayshp/AmbientGuardian/issues/160) · [Clock recovery #4](https://github.com/qayshp/AmbientGuardian/issues/4)

**Scope and date.** Offline source review and simulation only, January 2, 2027, based on `main` at [`d2d9944`](https://github.com/qayshp/AmbientGuardian/commit/d2d9944d53ecaa9edc711d1a00a57d65968efb3a) plus this change. GuardianClock is unchanged (min SDK 28, target 35, no new manifest permissions). No privilege was granted, no device or network was touched and no settings or production behavior changed. The passive warning in #159 stands alone. This investigation does not convert it into a radio switch.

## Recommendation: manual-only

**Go** for a recorded manual fallback that opens system Wi-Fi settings or the Android 10+ Wi-Fi settings panel only after an explicit caregiver tap. The person chooses the saved network and enters any credentials in system UI. The app stores no saved-network identifier, scans nothing and starts no retry loop.

**No-go** for unattended automatic reconnection or radio cycling in production on all three configurations. Reasons, in order:

1. **Android 10 and newer, target 35, ordinary app.** Every old reassociation, saved-network selection and radio-toggle method returns `false` for an ordinary app. Modern APIs do not reselect the saved network: `WifiNetworkSpecifier` requests an app-owned connection after a user dialog, and `WifiNetworkSuggestion` adds an auto-connect candidate rather than forcing a reconnect. They also require network credentials or identifiers, which are out of scope.
2. **Android 9, ordinary app.** Adding `CHANGE_WIFI_STATE` would let the app request `reconnect()`, `reassociate()` and a radio toggle (outside airplane mode and SoftAp). It still cannot reselect a saved network that Settings created, and it cannot establish whether a failure was an authentication error, a deliberate disconnect or unknown intent. A successful call return is not proof of recovery. The issue's starting observation is that a toggle can leave an authentication error on screen while manual reselection restores service.
3. **Privileged roles are disproportionate and do not remove the evidence gap.** Ordinary device admin grants no Wi-Fi exemption. Device owner or profile owner provisioning requires managed provisioning or a reset-like workflow, changes device ownership and still cannot reliably distinguish user intent. A system app needs platform signing or a privileged ROM install. None is justified by this spike or known to exist on these Fire OS and Portal builds.
4. **Radio-off interruption is an unacceptable risk.** If the app dies after turning Wi-Fi off, or cannot prove re-enable, the radio can remain off and the only remote management path is gone. No reliable restoration was shown, so unattended cycling is rejected on every configuration.

The rest of this page records the evidence, the simulated policy, the hard limits and the attended lab checklist that would be required before reconsidering any automatic path.

## Capability table for the existing app

GuardianClock currently declares `INTERNET`, camera and notification permissions, but neither `ACCESS_NETWORK_STATE`, `ACCESS_WIFI_STATE` nor `CHANGE_WIFI_STATE`. `INTERNET` alone does not permit observing Wi-Fi state. Target SDK is 35; the OS version on each device controls which platform checks exist.

| Action | Android 9 · API 28, Fire OS 7 base | Android 10 · API 29, Portal Go | Android 13 / 15+ · current, target 35 | Minimum extra access for this action |
| --- | --- | --- | --- | --- |
| **Passive observation** of Wi-Fi enabled state and association | `getWifiState()` requires `ACCESS_WIFI_STATE`; `ConnectivityManager` callbacks require `ACCESS_NETWORK_STATE`. Both are normal install-time permissions. | Same. SSID/BSSID and scan details additionally require `ACCESS_FINE_LOCATION` when targeting Q+. Do not read them. | Same. On API 33+, nearby Wi-Fi permission replaces fine location for listed nearby Wi-Fi APIs; association state still needs no SSID. | `ACCESS_NETWORK_STATE` and/or `ACCESS_WIFI_STATE`; normal permissions, no runtime prompt. Not in the current manifest. |
| **Request reassociation**: `reconnect()`, `reassociate()` | Allowed with `CHANGE_WIFI_STATE`. Returns `true` when the service accepts a supplicant command. It targets the current/active access point; behaviour after a failed join is **unverified** and may retry the same failing authentication. | Ordinary app targeting Q+ receives `false`. AOSP Q allows privileged, system and DO/PO callers through its common target-SDK check; the current reference also lists DO/PO/system exemptions for `reconnect()` but omits them for `reassociate()`. Do not rely on it. | Same as Android 10. AOSP Android 13/15 checks `isAdmin` = DO/PO (or OEM privileged admin), **not ordinary device admin**. | `CHANGE_WIFI_STATE` on Android 9 only. DO/PO or system privilege on Android 10+. |
| **Reselect an existing saved network**: `enableNetwork(netId, true)` | Requires `CHANGE_WIFI_STATE`, but Android 9 `WifiConfigManager` allows enabling only a network the caller created (or DO / `NETWORK_SETTINGS`). A household network created by Settings is not app-created. Reading `netId` from `getConfiguredNetworks()` exposes saved SSIDs/BSSIDs. | Ordinary app receives `false`; `getConfiguredNetworks()` returns empty. DO/PO/system callers get the full list and are exempt from the target-Q check. Reference requires `ACCESS_FINE_LOCATION` and `ACCESS_WIFI_STATE` for the configuration list. | Same; DO/PO/system exemption remains. Requires the saved-network identifier and location/nearby access. | Android 9: network ownership, DO or `NETWORK_SETTINGS`. Android 10+: CHANGE_WIFI_STATE plus DO/PO/system and location/nearby as documented. Storing identifiers is prohibited here. |
| **Cycle the radio**: `setWifiEnabled(false/true)` | Ordinary app with `CHANGE_WIFI_STATE` is allowed, except in airplane mode or while SoftAp is active, where only Settings/`NETWORK_SETTINGS` may toggle. Target 35 does not add a Q check because API 28 has none. | Ordinary app targeting Q+ receives `false`. AOSP API 29 permits only privileged callers or target SDK below Q; **DO/PO is not exempt in that method**. Android 10 privacy guidance says apps targeting 10+ cannot enable or disable Wi-Fi. | Ordinary app false. `WifiManager` reference lists DO/PO/system exemptions, matching Android 11+ AOSP. Airplane mode remains privileged-only. On API 33+, `DISALLOW_CHANGE_WIFI_STATE` lets DO/PO restrict toggling to DO/PO. | `CHANGE_WIFI_STATE`. Android 10+ additionally needs system privilege (DO/PO toggle only from Android 11+; API 29 DO/PO still returns false). |
| **Open settings for a person** | `Settings.ACTION_WIFI_SETTINGS` (API 1). No permission. `Settings.Panel` does not exist. | `Settings.Panel.ACTION_WIFI` (API 29) or `ACTION_WIFI_SETTINGS`; no permission. Must be a foreground caregiver action: Android 10 restricts background activity starts. | Same panel action. Android 14 adds `PendingIntent` background-launch opt-in; a direct foreground tap satisfies it. Handle `ActivityNotFoundException`; matching activity is not guaranteed. | None. Explicit caregiver action only. Vendor Settings/panel availability on Fire OS and Portal is **unverified**. |

**Modern alternatives on Android 10+.** `WifiNetworkSpecifier` in a `NetworkRequest` asks the system to open an app-owned connection after user approval; it does not select or preserve the saved network. `WifiNetworkSuggestion` adds a suggestion to the system auto-connect candidate list after user approval; it does not force an immediate reconnect of an existing saved network. Both would require SSID/passphrase or other identifiers and password handling, which the spike prohibits. `DevicePolicyManager.setGlobalSetting(..., WIFI_ON, ...)` is not a workaround: the reference states that setting has had no effect since Android 6 and points to `WifiManager.setWifiEnabled()`.

**Android retry is a separate path.** The platform already retries saved networks. Android 9 also has an OS setting, *Turn on Wi-Fi automatically*, that can re-enable Wi-Fi near a saved high-signal network. That is system behavior, not an app capability. A later association cannot be attributed to an app call; the journal would have to record it as an observed sequence.

## Roles and privileges

| Role or permission | Wi-Fi effect | Consequences and limits |
| --- | --- | --- |
| Ordinary app | Passive observation after adding normal state permissions. No reassociation, saved-network selection or radio toggle on Android 10+ target 35. | Default, reversible, no provisioning. Cannot distinguish authentication failure from deliberate disconnect or unknown state. |
| Ordinary app + `CHANGE_WIFI_STATE` | Android 9 only: can request `reconnect()`/`reassociate()` and radio toggle (airplane/SoftAp blocked). Still cannot enable a Settings-created saved network. Android 10+ target 35: no effect on the old APIs. | Normal install-time permission, no user prompt, but overriding user intent and radio-off risk remain. Not a solution by itself. |
| Ordinary **device admin** | **No Wi-Fi exemption.** Device admin is a different role from device owner/profile owner. AOSP's check uses DO/PO (`isAdmin`), not general admin. | Grants no reassociation, saved-network or radio power. Do not confuse the two roles. |
| **Device owner (DO)** | Bypasses target-Q restrictions for deprecated Wi-Fi methods; full configured-network list; may call `enableNetwork()`. Radio toggle exemption is present in Android 11+ AOSP, not Android 10; airplane mode still blocks non-privileged toggling. Android 13+ `DISALLOW_CHANGE_WIFI_STATE` restricts toggling to DO/PO. | Requires device-owner provisioning (managed setup or factory-reset-like path), changes device ownership, affects the whole device, needs CHANGE_WIFI_STATE and typically location/nearby access for the list. Provisioning and behaviour on Fire OS/Portal are unverified. Still cannot prove user intent. |
| **Profile owner (PO)** | Similar exemption where the package is profile owner (organization-owned device); current reference and Android 11+ AOSP treat DO/PO together for the deprecated methods and radio toggle. Android 10 AOSP radio toggle excludes DO/PO. | Requires managed profile/organization ownership; device-wide Wi-Fi effects and vendor support are unverified. Still cannot prove user intent or preserve a manual-only boundary without extra evidence. |
| **System / privileged app** | Permitted on all versions; `NETWORK_SETTINGS` or platform privilege can also toggle in airplane mode. Full configured-network list and deprecated selection methods. | Requires platform signing or privileged ROM placement, not a sideloadable app. Would change the update and trust model and is not available on these vendor devices without separate platform work. |

## Why reconnect, reselect and toggle are not equivalent

- **Automatic Android retry** can restore association without any app call. The app must wait through a grace period and cancel if association returns, or it would add an outage during healthy operation.
- **Reassociation (`reconnect()`/`reassociate()`)** asks for a link to the current/active access point. It does not choose a different saved network, does not repair wrong credentials, and returning `true` only means a command was accepted. Whether a supplicant retries after an authentication failure is unverified here.
- **Reselecting the saved network** uses `enableNetwork(netId, true)` (or the person tapping it in Settings). This is the path the issue says can restore service after a toggle leaves an authentication error. It needs the saved-network identifier and ownership/privilege; the ordinary app must not store identifiers or handle passwords.
- **Cycling the radio** turns Wi-Fi off and on once. It interrupts every network on the device, can strand the radio off if the app process dies or re-enable fails, and can still end with the same authentication error. It is a destructive action used to recover a convenience link, not a safe recovery primitive.

## Simulated opt-in state machine

Run `python -m experiments.wifi_recovery` from the project root, then `python -m unittest discover -s tests -p test_wifi_recovery.py -v`. The simulation uses a fake monotonic clock, a scripted fake network and no Android, radio, file or real network. It validates bounds and sequences only.

**Policy rules.**

1. **Default off.** Opt-in is explicit, persisted separately, and off by default. `Stop` or withdrawal cancels a pending grace or reconnect attempt. If a radio off/on cycle is already in flight, the machine completes only the single restore-enable attempt and then stops, because cancelling would leave the radio off.
2. **Trigger only on evidence.** Only an explicit failed-join/association-loss observation while Wi-Fi is enabled, airplane mode is off and the incident is not deliberate or unknown starts a grace period. User-disabled Wi-Fi, airplane mode, deliberate disconnect and unknown state go directly to the manual path. A caller-supplied cause is required because public Android APIs do not expose this distinction; this is one reason the production recommendation is manual-only.
3. **Grace period** (default 20 s) lets Android retry and absorbs brief handoffs. Association returning cancels the incident with no action. A new loss during cooldown goes to the manual path.
4. **One reconnect attempt** after grace, followed by a bounded wait (default 15 s). Accepted, refused and unsupported are separate results; only an observed association return confirms recovery, and it is recorded as an observed sequence, not proof of cause.
5. **One radio cycle at most, only when explicitly configured.** After a refused, unsupported or inconclusive reconnect, request off once, wait up to 8 s for `DISABLED`, then request on once and wait up to 30 s for `ENABLED` plus association. No second cycle and no retry after timeout or refusal.
6. **Cooldown** (default 600 s) follows each incident. A new loss inside cooldown is suppressed. **Hard per-incident caps** are one reconnect and one radio cycle; configuration cannot raise them.
7. **Risk handling.** Re-enable failure, never-enabled timeout, and app death while the radio is off are terminal risks. On process recreation, any in-flight incident restores to manual without auto-resuming; a persisted snapshot keeps cooldown and contains no SSID, BSSID, netId or password. A phone app cannot fix a radio left off after process death, so this is explicitly a rejected configuration risk.
8. **Manual fallback.** `manual_fallback_action(28)` returns `Settings.ACTION_WIFI_SETTINGS`; API 29+ returns `Settings.Panel.ACTION_WIFI` when available, otherwise `ACTION_WIFI_SETTINGS`. The caller must invoke it only from an explicit caregiver tap in the foreground, tolerate a missing activity, and never scan, store identifiers, request passwords or retry. It does not hide Quick Settings or use lock task. Lock task keeps Quick Settings disabled even with `LOCK_TASK_FEATURE_NOTIFICATIONS`, so a future kiosk mode must not suppress that access (#160). Consent, the clock face, Stop and intentional exit (#4) stay unchanged.

**Simulation results.** All 24 tests pass offline; the command above prints the scenario table. Key rows (times in seconds; `calls` are fake operations):

| Scenario | Outcome | Risks | Fake calls |
| --- | --- | --- | --- |
| Default off | `ignored_opt_out` | — | none |
| Android retry returns within grace | `recovered_without_action` | — | none |
| Deliberate disconnect / unknown intent / Wi-Fi disabled / airplane mode | `manual_*` | — | none |
| Reconnect accepted, association returns | `recovered_after_reconnect` | — | 20 reconnect accepted |
| Reconnect accepted, no association (inconclusive) | `manual_reconnect_inconclusive` | — | 20 reconnect accepted |
| Refused reconnect, then one bounded radio cycle succeeds | `recovered_after_radio_cycle` | — | 20 reconnect refused; 20 off accepted; 21 on accepted |
| Reconnect inconclusive, radio cycle leaves authentication error | `association_not_restored_after_cycle` | `auth_error_after_cycle` | 20 reconnect accepted; 35 off; 36 on |
| Manual reselect after that error | association returns, no new app call | unchanged | still 3 calls after 10,000 s |
| APIs unsupported / refused | `manual_radio_unsupported` / `manual_radio_refused` | — | at most reconnect + off |
| Off accepted but never completes | `manual_radio_off_timeout` | — | reconnect + off; no on |
| Re-enable refused or never completes | `failed_to_reenable` | `failed_to_reenable`, `wifi_left_off`, `remote_path_lost` | reconnect + off + on |
| App death after off request, before re-enable | `interrupted_recovery` after recreation | `app_death_while_radio_off`, `wifi_left_off`, `remote_path_lost` | 2 calls; no resume or repeat |
| Recreation during cooldown | `manual_cooldown` | — | none; cooldown preserved |
| New incident after cooldown expires | one bounded reconnect | — | 1 call |
| Opt-in withdrawn in grace | `cancelled_opt_in_withdrawn` | — | none |
| Opt-in withdrawn during radio-off | single restore-enable, then off | — | reconnect + off + on |

Outcomes cover successful, refused, unsupported and inconclusive paths. There is no infinite repeat, no new outage while associated and no radio action from user-disabled, airplane, deliberate, unknown or opt-in-withdrawn state.

## Attended lab checklist proposal (not authorized or executed)

This is a proposal for a separately authorized, attended trial only. No device was accessed and no network was changed for this spike. Local observing code cannot establish successful hub ingestion.

**Preconditions and rollback.**

- Separate written approval for the device, window, disposable network name and operator. Two people attend: one at the device and one at an independent recovery path (authorized USB/ADB laptop or wired host where supported; physical access and power control if Wi-Fi is the only link). Confirm the independent path works before changing anything.
- Cameras off and recording stopped. Keep Day Clock, launcher, consent, clock face, Stop and intentional exit untouched. Do not disable Quick Settings.
- Use one fictitious saved disposable network, not a household network. Record the original Wi-Fi, airplane, saved-network, launcher and app state; agree a rollback that restores them, forgets only the disposable network and stops the trial if the independent path is lost.
- Start with default off and no new production permission. If comparing a candidate API, the privilege and build must be separately approved and listed before the trial.

**Separate measurements.** Measure these independently, not one combined success:

1. Time to Wi-Fi association.
2. Time to local connectivity (address and local reachability).
3. Time to restored transport (existing transport endpoint or heartbeat).
4. Time to fresh hub observation (new hub record/sequence; no new protocol added).

Record screen/API return values separately from observed state. A true return is not recovery; an association after a call is a sequence, not proof of cause.

**Scenarios.** For each device and OS/config separately: initial healthy run; automatic Android retry with no app action; authentication failure (change disposable AP passphrase or reject association) comparing (a) OS retry, (b) one bounded reconnect or off/on cycle, (c) a person opening Wi-Fi settings and tapping the saved network; association loss without credential change; deliberate disconnect and user-disabled Wi-Fi as negative controls; opt-in withdrawal and Stop during grace; process death after a radio-off request only with independent recovery ready; failed re-enable with rollback ready. Stop and roll back if the radio stays off, the independent path drops, the clock/Stop degrades or any household network is affected. Do not force an outage on a real archive.

**Decision rule.** Production follow-up is justified only if an authorized supported path can reselect the saved network after an authentication error, respect deliberate disconnects/user-disabled Wi-Fi/unknown intent, keep the radio recoverable across app death and re-enable failure, and pass the separate measurements on each target build. Otherwise keep the manual-only path. Current evidence already supports manual-only for the ordinary app.

## Evidence, limits and next step

**Primary sources reviewed (January 2, 2027).**

- Android reference: [`WifiManager`](https://developer.android.com/reference/android/net/wifi/WifiManager), [`WifiNetworkSpecifier`](https://developer.android.com/reference/android/net/wifi/WifiNetworkSpecifier), [`WifiNetworkSuggestion`](https://developer.android.com/reference/android/net/wifi/WifiNetworkSuggestion), [`ConnectivityManager.registerDefaultNetworkCallback`](https://developer.android.com/reference/android/net/ConnectivityManager#registerDefaultNetworkCallback(android.net.ConnectivityManager.NetworkCallback)), [`Settings.Panel`](https://developer.android.com/reference/android/provider/Settings.Panel), [`Settings.ACTION_WIFI_SETTINGS`](https://developer.android.com/reference/android/provider/Settings#ACTION_WIFI_SETTINGS), [`DevicePolicyManager`](https://developer.android.com/reference/android/app/admin/DevicePolicyManager).
- Android guidance: [Android 10 privacy changes](https://developer.android.com/about/versions/10/privacy/changes), [Android 10 features and settings panels](https://developer.android.com/about/versions/10/features#settings-panels), [reading network state](https://developer.android.com/develop/connectivity/network-ops/reading-network-state), [nearby Wi-Fi permission](https://developer.android.com/develop/connectivity/wifi/wifi-permissions), [Android 13 behavior changes](https://developer.android.com/about/versions/13/behavior-changes-13), [background activity starts](https://developer.android.com/guide/components/activities/background-starts), [Android 14 background-start opt-in](https://developer.android.com/about/versions/14/behavior-changes-14), [lock task mode](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode).
- AOSP source: Pie `WifiServiceImpl` and `WifiConfigManager` ([`pie-release`](https://android.googlesource.com/platform/frameworks/opt/net/wifi/+/refs/heads/pie-release/service/java/com/android/server/wifi/WifiServiceImpl.java)), API 29 `WifiServiceImpl` ([`android10-release`](https://android.googlesource.com/platform/frameworks/opt/net/wifi/+/refs/heads/android10-release/service/java/com/android/server/wifi/WifiServiceImpl.java)), Android 11 ([`android-11.0.0_r1`](https://android.googlesource.com/platform/frameworks/opt/net/wifi/+/refs/tags/android-11.0.0_r1/service/java/com/android/server/wifi/WifiServiceImpl.java)), Android 13, 15 and main ([`android15-release`](https://android.googlesource.com/platform/packages/modules/Wifi/+/refs/heads/android15-release/service/java/com/android/server/wifi/WifiServiceImpl.java), [`main`](https://android.googlesource.com/platform/packages/modules/Wifi/+/refs/heads/main/service/java/com/android/server/wifi/WifiServiceImpl.java), [`WifiPermissionsUtil`](https://android.googlesource.com/platform/packages/modules/Wifi/+/refs/heads/android15-release/service/java/com/android/server/wifi/util/WifiPermissionsUtil.java)).
- Android 9 OS Wi-Fi infrastructure: [Wi-Fi infrastructure features](https://source.android.com/docs/core/connect/wifi-infrastructure).

**What was checked.** Source review and the 24-case offline simulation. The simulation is deterministic Python using only the standard library; no Android build or physical device was used.

**Limits and unverified hardware.** Fire OS 7 and Portal Go firmware were not inspected. Actual Settings/panel availability, permission dialogs, vendor retry timing, supplicant behavior after authentication failure, mainline Wi-Fi module updates, DO/PO provisioning and lock-task behavior remain **unverified**. The simulation's "failed join" input is an assumption that public Android APIs cannot currently supply, which is itself evidence against automatic production behavior. Recheck guidance if Android changes these APIs.

**Next step.** Review this record against #159, #160 and #4. Keep the manual-only recommendation unless a separately approved attended lab trial and an explicit operator decision justify a production follow-up; any follow-up needs its own task, privilege review and rollback plan. Acceptance check for this spike: the simulation command and `python tools/check_docs.py` pass; the PR changes no manifest, production code, permissions or device state.
