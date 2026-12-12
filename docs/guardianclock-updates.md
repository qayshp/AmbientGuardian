# Updating GuardianClock without a developer computer

**Proposal for the two Fire 7 tablets and Portal Go.** No release channel or device changes are enabled by this document.

## Decision

Publish one signed **GuardianClock Home** APK from a reviewed GitHub commit. Install an existing updater, [Obtainium](https://github.com/ImranR98/Obtainium), once on each device. Have it find public releases and offer the update locally. The release owner can approve publishing from a phone. A caregiver then visits each clock, taps **Update**, confirms Android’s installer and reopens the clock. Personal computers can stay off. The clocks need no GitHub credentials. CI needs no access to the home network.

Start with a manual **Check for updates**. Offer periodic checks only by opt-in after measuring their effect on the clocks. Allow deferral indefinitely. Keep a separate path for homes without internet. An authorized person can carry the same verified APK on a phone and transfer it locally using an already approved file handler. Test that handler on each device before relying on it.

| Goal | What the proposal delivers |
| --- | --- |
| Install a GitHub build without ADB after setup | On-device download and user-confirmed installation, independent of the hub. |
| Install with nobody in the room | Outside this first version. Test managed-device capabilities separately only if the owner wants unattended installation. |
| Restart monitoring without ADB | A separate pairing and transport change below. It must work before moving a live source to the release build. |
| Turn off personal computers during monitoring | Target the Portal Go for GuardianHub, inference, the web dashboard and history. Qualify the combined workload before moving the live archive. |

A direct download in the device browser is the simplest first experiment. Obtainium adds release selection and an expected signing certificate without giving a camera app installer privileges. If either OEM blocks the installer or the updater cannot run reliably, keep the current clock in service. A custom installer would face the same Android policy. Only build one if we need a dedicated caregiver interface or stricter release selection after proving the install path.

## Preferred deployment on Android

The target is routine operation with **only the three Android devices and the home network**. GitHub builds releases. The updater on each Android device obtains them when requested. Monitoring must still work with internet access blocked. A phone or laptop is an optional dashboard viewer and can disconnect at any time.

| Device | Proposed work |
| --- | --- |
| Both Fire tablets | Display the clock, capture when enabled, detect motion and light changes locally, and serve fresh frames to the paired Portal over private HTTPS. |
| Portal Go | Keep its own clock and camera controls responsive. Process its own feed and both Fire feeds, combine room evidence, serve the dashboard and maintain the local event archive. |
| Each device | Check for signed updates independently. Update the Portal last in a compatible rollout. A Portal restart interrupts the household dashboard and central detection, so plan that gap separately. |

Make the hub an optional role of the Android release. Keep inference and storage work off the clock UI thread. Isolate a slow or disconnected source, discard stale work and show unknown coverage when fresh evidence runs out. Keep the Fire clocks and their local Stop controls available even when the Portal is offline. A shared power or network outage still interrupts monitoring. Do not imply that missing events can be recovered from the brief source journals.

Reuse the [web interface](../hub/web/) and test the Android implementation against the existing dashboard API. The [Python server](../hub/dashboard.py) currently accepts loopback connections and [passkeys](../hub/viewer_auth.py) use `localhost`. For a phone browser, plan a stable, trusted private HTTPS address, authenticated pairing and new passkey enrollment for that address. Keep the camera endpoints separate. Verify that a paired phone can open the timeline without ADB or a desktop tunnel and that an unpaired viewer cannot read it.

Keep a single authoritative archive on the Portal in app-private storage. Preserve the 15-day target, individual observations, room IDs, aliases and per-device still consent. Measure free space and bytes per day before committing to a still retention period. The [desktop policy](../hub/history.py) allows up to 10 GiB, about 683 MiB per day over 15 days. The [Portal snapshot](hardware.md) had about 13 GiB free. Reserve space for Android and upgrades, evict older stills before events under pressure and show the actual date range. Rehearse migration on a copy, compare event IDs and still references, and retain the original privately until the handover is verified.

### Deciding whether the Portal can carry the workload

In [separate one-minute trials](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) the Portal returned 30 of 30 usable results on its own feed, then 30 of 30 per Fire over a computer relay with its own camera off. Those results justify trying the combined workload. They do not measure it.

1. Start with three timed public fixture streams, the dashboard open on a phone and archive writes enabled. Test slow and disconnected peers. Verify that the clock advances and stale evidence expires.
2. After an attended trial is agreed, repeat for 30 minutes with all three live inputs at a two-second cadence, no ADB and no desktop services. Record fresh results and gaps per source, clock ticks, dashboard response, memory, thermal behavior and archive growth. Repeat with internet access blocked. Require a fresh result from every healthy source in each ten-second window and report individual missed two-second checks separately.
3. If processing falls behind, first test distributing detection to the Fires while the Portal retains the dashboard and history. If storage is the constraint, measure a smaller still budget separately. Validate the chosen design over multiple days, including an approved restart and recovery. Only then consider moving the specific workload that cannot meet the target to an existing local computer. No new hardware is assumed.

## Why the current builds need a transition

- The [Android job](../.github/workflows/android.yml) produces five-day debug artifacts and exercises an API 35 emulator. The [clock module](../android/clock/build.gradle) embeds the node service, targets API 35, supports API 28 and currently fixes `versionCode` at 1. The existing [lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) supplies separate Node and Lab APKs. Neither is an update for the clock.
- The [Fire tablets](hardware.md) run API 28 with 32-bit app support. Portal runs API 29 and supports arm64. Android compares [signing certificates](https://developer.android.com/studio/publish/app-signing) on update and enforces [version ordering](https://developer.android.com/studio/publish/versioning). A signed debug APK does not establish a shared, durable production signer. Check the installed package, certificate and version privately on each device during enrollment.
- An ordinary installer must be a [trusted install source](https://developer.android.com/reference/android/content/pm/PackageManager#canRequestPackageInstalls()). Plan for [system confirmation](https://developer.android.com/reference/android/content/pm/PackageInstaller). The newer [user-action opt-out](https://developer.android.com/reference/android/content/pm/PackageInstaller.SessionParams#setRequireUserAction(int)) begins at API 31 and has additional conditions. Targeting API 35 cannot add that facility to API 28 or 29. Existing Portal launcher or admin privileges do not establish device ownership or silent installation rights for another app.
- The [pilot](two-room-pilot.md#pair-two-physical-sources) reads a token with debug-only `run-as` and forwards loopback port 18774 on startup. A non-debuggable build breaks that bootstrap even with a matching signer. Keep the old pilot working while testing the new path with fixtures.

## Release contract

1. **Build without secrets.** Leave PR checks read-only. Manually dispatch a workflow restricted to protected `main`. Build exactly its reviewed commit SHA. Reject other refs and arbitrary source overrides. Run the Android tests, lint, host protocol tests and an upgrade test on API 28 and 29 for that exact commit. Assemble a non-debuggable home variant of `:clock`. Use a single APK for both architectures. If native dependencies appear, verify both `armeabi-v7a` and `arm64-v8a`. Exclude test instrumentation, standalone Node and Lab.
2. **Give Home a durable identity.** Default to `com.qayshp.ambientguardian.clock.home` with a distinct label and icon. Home is an ordinary launcher entry and leaves the default launcher untouched. Keep debug GuardianClock and Day Clock installed. This avoids deleting app data or promoting a debug key. Home receives its own permissions, pairing and settings. Only consider an in-place cutover if a trusted production key already matches. Never uninstall to fix a signer mismatch.
3. **Order releases.** Store an increasing positive `versionCode` in the reviewed commit. Set `versionName` to a three-part version, tag `v1.2.3`, release title `GuardianClock Home 1.2.3`, file `GuardianClock-Home.apk` (example). Serialize releases. Reject reused tags, version names or codes and values lower than any prior Home build, including field trials. Record the minimum compatible hub protocol. Keep the current protocol through the transition so a mixed fleet works.
4. **Sign only the reviewed artifact.** A separate [protected environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) requires approval of the SHA, artifact digest and version. For a single maintainer, use explicit owner approval from the protected branch. GitHub’s prevent-self-review option requires a second eligible reviewer if the owner starts the run. If a separate reviewer is required but unavailable, hold the release. Pin actions by commit. Use an isolated signing job with no project build scripts, PR code or shared cache. Check the input digest, package, version, SDK levels, permission changes and debug flags independently. Sign with a dedicated, backed-up Home key, never the Android debug key. Hold it in a restricted signer or protected secret, keep a tested encrypted recovery copy offline and record the public certificate fingerprint independently. [Verify the final APK](https://developer.android.com/tools/apksigner) for API 28 onward and compare the signer to the expected fingerprint. Never expose a key to a test job.
5. **Test then publish the same bytes.** Only the publishing job needs release write access. Stage a draft, attach the signed APK, its SHA-256 and release notes with source SHA, version code, compatibility and recovery advice. For a pilot, publish as a prerelease with the final title and tag. An operator selects it explicitly on one test device with the certificate pinned. The default channel excludes prereleases. After acceptance promote those exact bytes to stable, rechecking the hash. If [release immutability](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases) or another policy prevents that transition, use a private test distribution of the draft bytes and publish stable once. Never overwrite a released APK. A failed trial consumes its version.
6. **Minimize published data.** This repository’s release assets are currently public. Only ship redistributable components after a license and artifact review, including the Portal SDK. Exclude household configuration, credentials, device addresses, photographs, rooms, events and telemetry. GitHub can see ordinary download metadata such as IP and time. Keep checks off on internet-isolated installations. If distribution becomes private, use approved offline transfer or an authenticated local cache. Never embed a repository token in an APK.

## Enrollment and the update experience

Install a verified updater once with the owner present. If the OEM has no usable browser or file picker, the initial setup may use an already authorized ADB connection. Check the [updater’s own signing fingerprint](https://github.com/ImranR98/Obtainium#installation). Use the regular Android installer and obtain explicit approval before granting install-source access to the updater. Keep package verification, launcher, startup and Day Clock settings intact. Do not enable a remote shell, root, accessibility automation or device management.

Proposed Obtainium profile for the public repository, based on [v1.7.5 source](https://github.com/ImranR98/Obtainium/blob/v1.7.5/android/app/build.gradle.kts#L60) (minimum API 26). Verify it on both manufacturers’ devices before distributing a profile.

| Setting | Value |
| --- | --- |
| Source | GitHub · `https://github.com/qayshp/AmbientGuardian` |
| [Release selection](https://github.com/ImranR98/Obtainium/blob/v1.7.5/lib/app_sources/github.dart#L650-L739) | Exclude drafts and prereleases. Filter titles with `^GuardianClock Home [0-9]+\.[0-9]+\.[0-9]+$`. |
| [APK filename](https://github.com/ImranR98/Obtainium/blob/v1.7.5/lib/services/apk_filter_service.dart#L58-L71) | `^GuardianClock-Home\.apk$` only. No ZIP or automatic fallback to another APK. |
| [Allowed signing certificate hashes](https://github.com/ImranR98/Obtainium/blob/v1.7.5/lib/providers/apps_provider_install.dart#L1443-L1504) | Enter the Home signer SHA-256 from the independent enrollment record before the first install. Reject a missing or different signer. The APK file hash changes every release. |
| Installation | Stock installer, manual confirmation. No login, beta subscription, silent mode or automatic camera restart. |

The release pipeline enforces package and version order. Filters select candidates. The expected signing certificate and Android’s package checks establish trust. A checksum next to a download alone cannot establish who signed it. The direct file fallback must have an independently verified package, signer, version and digest before installation. If verification is unavailable, defer.

1. Check for an update while a caregiver is present. Confirm the expected version and package. Leave the clock running if offline, low on storage, on unstable power or if the hub is incompatible. Request no credentials to resolve an HTTP error.
2. Update one room at a time. Agree on the coverage gap, stop the active camera locally and confirm the hub expires its evidence. Open Day Clock if the update must wait. Android’s installer temporarily occupies the screen. A third-party updater cannot enforce a camera-stop check, so keep installation attended.
3. Confirm **Install**. On cancellation or failure, check the installed version and reopen the previous clock. On success, tap **Open**, check the new version in **About**, watch a minute change and verify the local Stop control. Do not assume automatic relaunch. A first install, upgrade or reboot must never start capture on its own.
4. With renewed agreement, use **Start camera** and check fresh frames from the expected source, room and timestamp. Historical events and opted-in stills stay on the same hub. If the clock fails, open [Day Clock](orientation-clock-setup.md) immediately, mark coverage unavailable and halt rollout. Recover by releasing the last good code with a **higher** version code and compatible data migrations. Losing the signing key requires a new identity and enrollment.

## Remove the remaining ADB dependency

Implement this independently from release delivery. Keep the hub local and the viewer on its existing authenticated connection. An updater has no reason to see a camera token.

- Add a camera-off, time-limited **Pair hub** flow in Home. Show a one-time QR or manually transferable enrollment record containing the source public certificate fingerprint, endpoint and a high-entropy one-use secret. Transfer it to an authorized local hub, verify the fingerprint before exchanging the secret over TLS, confirm the intended hub on the device and issue a per-source revocable credential. Expire unused pairings, consume once, rate-limit failures and close the pairing listener. Keep the reusable token in internal storage. [Android 9 external app folders](https://developer.android.com/training/data-storage/app-specific#external) can be read by other apps with storage permissions. Never place credentials in URLs, logs or GitHub. Pairing grants no power to start capture.
- Extend the existing [direct Wi-Fi implementation](../android/shared/java/com/qayshp/ambientguardian/transport/DirectLink.java) into [ClockActivity](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java). Bind only the selected private Wi-Fi address, restrict the paired peer and keep loopback as the safe default. [Python’s reader](../hub/core.py) currently uses standard HTTPS trust. Add per-source certificate verification **before** sending any bearer, for snapshots and stills alike. A self-signed node certificate will not work by editing the URL alone. Never globally relax TLS verification.
- Store credentials outside the checkout. Reuse each existing source ID and preserve room IDs, aliases, retention choices and archive. Revoke the old binding at cutover. Address changes require authenticated rebinding, and an expired or changed certificate requires explicit renewal. Restart the hub from saved pairing records without `adb forward`, `run-as` or an automatic ADB fallback. Stop must shut down the camera endpoint. Keep developer instrumentation separate.

## Optional local distribution

If the clocks must never contact GitHub, first try a local APK cache on the Portal populated by verified file transfer from a phone. Keep the last good version available during internet outages. The client must authenticate the host, verify package identity and signer independently and require a higher version. Use a dedicated camera-free client only if the existing updater cannot enforce those requirements. Never dismiss a TLS warning to enroll a device.

The Android hub role updates with its signed APK. If a computer-hosted Python hub is needed as a fallback, keep its deployment manual initially. Before automating it, publish a separately authenticated bundle with a signed manifest covering the exact hub bytes, dependency hashes, protocol version, source commit and release number. Pin its verification key independently of GitHub. Prepare and test the new environment while the old hub runs. Back up and restore-test the archive, settings, viewer credentials and passkeys privately. Change versions only inside a maintenance window, check the running commit and polling health, and restore the old service on failure. Hold failed releases for explicit retry. An Android signature covers only the APK.

## Evidence before a device trial

- The public GitHub API listed the two lab APKs, and anonymous requests to both download links returned HTTP 200. This checks reachability from a computer only.
- In [Android run 48958600602](https://github.com/qayshp/AmbientGuardian/actions/runs/48958600602), the clock APK and a local debug build had the same package and version code 1. Their signing certificates differed. The installed devices’ certificates were not inspected.
- For [Obtainium v1.7.5](https://github.com/ImranR98/Obtainium/releases/tag/v1.7.5), the upstream `app-armeabi-v7a-release.apk` and `app-arm64-v8a-release.apk` matched the release API’s SHA-256 digests. Both declared `dev.imranr.obtainium`, minimum API 26 and the indicated native architecture. Android Build Tools 35.0.0 `apksigner verify --min-sdk-version 28 --max-sdk-version 29 --verbose --print-certs` passed on both with the [upstream signing fingerprint](https://github.com/ImranR98/Obtainium#installation). These checks establish file identity and basic compatibility. They leave installation, permission screens, networking and update behavior on each device untested.

## Acceptance and rollout order

| Test | Pass condition |
| --- | --- |
| Release rehearsal | A test key signs two increasing versions. API 28 and 29 upgrade in place and preserve a sentinel setting. Debug, lab, wrong signer, wrong package, corrupt download, old version and unintended prerelease never replace Home. No release secrets reach PR jobs. |
| OEM installation | Use a harmless camera-free test package first. On Portal, then one Fire, then the other, with personal computers off after enrollment, discover N+1, cancel once, retry, confirm installation and reopen. Record installed version, number of taps, time off the clock and any OEM block. Test adopted storage on the Fires. |
| Resilience | Simulate no internet, interrupted download, GitHub failure, low storage and restart. The running clock remains usable. No grant or install prompt occurs in the background. Rehearse Day Clock recovery and a higher-code repair before widening rollout. |
| Pairing and history | With ADB unavailable, pair a fixture, restart both ends and exercise detection, still retrieval, expiry and revocation. Wrong pin, wrong token and stale address fail closed. Compare original event IDs, timestamps, rooms and still references before and after cutover. |
| Attended field gate | Test Home on one device at a time. Confirm clock, preview, return to clock, a new stream generation on restart, increasing frame sequences and fresh dashboard evidence after local Start. Repeat a 30-minute three-device run on the isolated LAN. Separately test an approved physical reboot and report any required taps. |

The first deliverable is a two-version installer rehearsal, independent of camera access. Do not switch live monitoring to Home until pairing and recovery pass. A successful CI run alone cannot establish that the Portal or Fire installer allows this workflow.
