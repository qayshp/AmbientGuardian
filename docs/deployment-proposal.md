# AmbientGuardian deployment plan

**December 26, 2026 · M0 in progress · Windows pilot host, long-term host selection open**

[Current pilot](architecture.md) · [Roadmap](roadmap.md) · [Product decisions AR-01–05](AmbientGuardian-Product-Handoff.md#8-devices-hub-and-offline-operation)

One local hub owns the household timeline. The computer serves today's pilot. A reused always-on computer and the Portal Go are both candidates for the first supported host. Choose one by measured recovery, workload and operating cost. A household hub may be a computer even when routine installation, monitoring and recovery no longer require a developer machine or Android Debug Bridge (ADB). A clock works independently of either host. This plan does not authorize releases, permission changes, device operations or migration.

Prioritize [M0C clock recovery](#clock-recovery). The camera-free installer lab and three-input comparison can proceed independently. Neither blocks local clock design or the synthetic morning report.

[Decisions](#design-decisions) · [Network and access](#network-and-access) · [Updates](#release-and-update-process) · [History](#moving-history-without-losing-events) · [Tests](#implementation-and-acceptance)

<a id="decisions-for-review"></a>

## Design decisions

[PR #3](https://github.com/qayshp/AmbientGuardian/pull/3), its [review](https://github.com/qayshp/AmbientGuardian/pull/3#pullrequestreview-6312244615) and the [release design](guardianclock-updates.md) informed the earlier Android-first proposal. The [December product review](AmbientGuardian-Product-Handoff.md#reconcile-with-the-existing-engineering-plan) relaxed that constraint. Retain the rollout checks for whichever host is chosen.

| Decision | Recommended starting point | When to reconsider |
| --- | --- | --- |
| Hub | Compare Portal and an existing computer with identical fixture deadlines, viewer and archive load. | Record the selection before M3. Test distributed inference where it improves freshness or privacy. |
| Network | Carry camera frames over authenticated home Wi-Fi. Use Tailscale for private caregiver access and diagnostics. | Compare a Tailscale-only route with fixtures. Require offline recovery and an acceptable traffic path before changing the default. |
| Installation | Publish one signed GuardianClock Home APK. Evaluate Obtainium on both manufacturers’ devices. | Build a separate camera-free GuardianUpdater only if the system installer works and existing tools cannot meet a specific requirement. |
| Release control | [Build after a reviewed merge](#updates-after-a-merge). Let the household computer manage compatible hub updates under local policy. Keep Android installation attended. | Consider a local APK cache if direct downloads are unsuitable. Keep publication independent of the home network. |
| Recovery | Restore a usable clock first. Default capture off and honor Stop and updates. | Test opt-in camera recovery separately with consent. |
| History | Preserve individual events, historical assignments and consent through migration. | Preserve the selected 15-day or annual format, with photos limited to 15 days. Agree on additional retention before adding holds. |

### Proposed data flow

```mermaid
flowchart TB
    subgraph Home["Home network · monitoring works without internet"]
        A["Clock or camera source"] -->|"Paired observations or newest frames"| H
        S["Non-imaging sensor"] -->|"Local adapter"| H
        H["One local hub on computer or Portal"] --> D["Timeline, coverage and reports"]
        D --> V["Authorized caregiver view"]
        T["Local update manager"] -.->|"Scheduled switch and health check"| D
        U["Attended updater on each Android device"]
    end
    D -.->|"Future approved notice only"| N["Selected recipient"]
    M["Reviewed merge to main"] --> B["Hosted build and tests"]
    B --> R["Authorized signed release"]
    R -.->|"Computer pulls verified hub bundle"| T
    R -.->|"Published Home APK"| U
```

This diagram includes future functions. The [current path](architecture.md#running-pilot) already saves [local morning reports](../hub/README.md#automatic-morning-reports). It has no non-imaging adapter, continuous coverage archive, automatic deployments or external delivery of reports. The optional viewer can send a [generic report link](../hub/README.md#iphone-morning-reminder). A hub can sample newest frames or ingest compact results from capable sources. A viewer needs no camera credential. Closing every browser must leave monitoring running. A release check sends no household observations to GitHub.

Keep Day Clock installed and preserve its data, launcher and startup configuration. Leave the existing pilot in place during validation. Installing software, granting special access, changing network policies and starting a live session are separate operator decisions.

### Evidence and limits

- In [separate one-minute live trials](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence), the Portal returned 30/30 usable results on its own feed. With its camera off and a computer relaying traffic, it returned 30/30 per Fire. The Fires analyzing locally returned 23/30 and 22/30. These counts measure timely, usable results. The scenes had no independent accuracy labels.
- [Direct Wi-Fi testing](benchmarks.md#sustained-fixture-results) exercised public images. The [three-clock run](experiments.md#three-device-guardianclock-30-minute-run) established clock and frame continuity. Running all three live inputs, the dashboard and storage together on the Portal remains untested.
- The [current pilot](two-room-pilot.md#pair-two-physical-sources) reads credentials with debug-only `run-as` and creates ADB forwards. A signed production build alone would break that startup path. Qualify pairing and reconnection before moving a live source.

## Network and access

### Local monitoring

For a Portal host keep its own input on-device. For a computer host treat the Portal like another remote source. Each clock can supply scene changes and newest frames. Use the [direct Wi-Fi experiment](../android/shared/java/com/qayshp/ambientguardian/transport/DirectLink.java) as a starting point for camera sources. Bind only the selected private Wi-Fi address, restrict the peer and leave the listener closed until an authorized session starts. A separate pairing listener may open briefly with the camera off.

1. **Pair locally.** Display the device certificate fingerprint, endpoint and a short-lived, high-entropy, single-use enrollment secret. Use an attended transfer such as a QR code or manual entry. Verify the fingerprint before sending any secret, confirm the intended hub on the device, rate-limit attempts and close enrollment on success or expiry. A verified private connection can assist with transfer.
2. **Keep each source distinct.** Replace the [single remote certificate and token](../android/direct_trial.py) with records keyed by stable source ID. Keep private keys in Android Keystore and credentials in app-private storage. [Android 9 external app folders](https://developer.android.com/training/data-storage/app-specific#external) can expose files to other storage-authorized apps. Never export a reusable camera token there.
3. **Verify every request.** Check the pinned certificate and validity before sending a source-specific bearer for a snapshot or still. Prefer reserved local addresses. Require authenticated rebinding after address changes, explicit certificate renewal and revocation at both ends. Never silently trust a replacement device at an old address. Stop closes the camera endpoint and clears transient frames.
4. **Contain failures.** Use one request in flight per source and discard stale work. At a two-second sampling interval, enforce the [two-second result age bound](../protocol/) including transfer and analysis. Distinguish a fresh frame, usable detection and unknown result. Darkness, stale data and disconnection cannot establish an empty room. Motion or lighting alone cannot update a person's last confirmed room.

Keep the clock, preview and local Stop responsive if the model, storage or network fails. A hub outage interrupts central detection, history and viewing. A newest-frame source loses superseded frames. [OF-01](AmbientGuardian-Product-Handoff.md#offline-is-several-distinct-cases) proposes bounded structured queues for capable sources. Preserve original times and session identity, deduplicate on replay, disclose overflow and unknown intervals, and never replay stale reminders. No image backlog. Event-only sources need declared availability semantics. A quiet sensor may be offline.

### Where Tailscale helps

Use the existing Tailscale clients to reach the **dashboard**, with remote access optional. Allow only approved viewers to the dashboard port and restrict diagnostics separately. Review the effective policy because [matching grants add together](https://tailscale.com/docs/features/access-control/grants/grants-explained). Test denial from another device. Keep raw camera endpoints private to the paired hub. No public forwarding, Funnel or remote camera-start action.

**Windows pilot.** The optional [private gateway](../hub/README.md#read-only-tailscale-viewer) uses the currently enrolled device and account. Editing routine times requires a separate per-device grant. The original dashboard keeps its local paired sessions. [Viewer checks](experiments.md#december-26-2026--private-windows-viewer) cover this limited arrangement. [#52](https://github.com/qayshp/AmbientGuardian/issues/52) still compares alternatives, revocation, individual caregiver permissions and access through outages.

| Situation | Required behavior |
| --- | --- |
| Home Wi-Fi works and internet is down | Local monitoring, archive and authorized local viewing continue. GitHub checks defer. A previously populated local cache can still offer verified packages. |
| An Android device restarts during that outage | Recover local pairing after Wi-Fi returns without ADB or an online sign-in. Respect the capture setting. Test this separately from unplugging internet during an established session. |
| Tailscale is unavailable | Report remote access separately. Never interrupt local detection or label the camera offline based only on Tailscale status. |
| Wi-Fi or the hub fails | Keep clocks usable. Expire unsupported room claims and report which sources were lost. A disconnected viewer must expire its own stale display. |

Tailscale can [maintain existing connections during coordination outages](https://tailscale.com/docs/reference/coordination-server-down). Its [network map caching documentation](https://tailscale.com/docs/reference/client-side-netmap-caching) currently excludes mobile clients, so offline restart is a distinct risk. An [encrypted relay](https://tailscale.com/docs/reference/derp-servers) can also carry traffic outside the home. Keep routine camera transfers on the LAN. Compare direct and relayed routes with public fixtures only. A successful ping from a computer does not establish the Fire-to-Portal route.

### Notices and remote review

Only the generic morning link has a delivery path. [NT-05](AmbientGuardian-Product-Handoff.md#who-gets-what) calls for remote notices without requiring a viewer VPN. Begin with silent rules and a simulated destination. Require an explicit [policy and access review](privacy.md#future-access-and-retention) before any additional delivery. Viewing reports and stills over Tailscale requires separate grants.

### Dashboard and permissions

Reuse the [web interface](../hub/web/) and preserve the existing API behavior. The [server](../hub/dashboard.py) currently accepts loopback traffic and [passkeys](../hub/viewer_auth.py) are tied to `localhost`. For browser access, test a stable private hostname with a trusted certificate, local name resolution during outages and renewal before expiry. Validate the intended host and origin. Enroll new passkeys for the [new relying party](https://www.w3.org/TR/webauthn-3/#relying-party-identifier). Keep explicit Lock, session expiry and authenticated still requests.

[MagicDNS and HTTPS](https://tailscale.com/docs/how-to/set-up-https-certificates) require separate setup. The [stock Android client has no supported CLI](https://tailscale.com/docs/reference/tailscale-cli), so this design cannot assume `tailscale serve` or `tailscale cert` on the Portal. First prove private HTTPS from a phone on Wi-Fi and then over Tailscale. If trusted browser access cannot be maintained, retain an on-device viewer and test a paired client with a pinned certificate. Never bypass a certificate warning.

Start with the owner account. Before sharing, enforce permissions in the application as well as on the network.

| Proposed role | Permitted access |
| --- | --- |
| Owner | Pair and revoke devices, configure rooms, manage viewers and retention, review history. Camera Start stays local. |
| Caregiver | Review room status and history. Still access requires a separate grant and source consent. |
| Limited viewer | Read current status only by default. No settings, images or raw feeds. |
| Hub | Fetch only paired sources during active sessions. No installer or release-signing authority. |

Add a **Network health** view showing display visibility and minute advancement, intended monitoring state, local reachability, remote access, last fresh frame, last usable result, archive status and installed version separately. Show “untested” when a route cannot be observed. A restricted health check should report the running build, model readiness, archive availability and sampling progress without images, tokens or room names. A stopped camera is an expected state. A dead hub needs an independent observer to report its own failure.

## Release and update process

### Updates after a merge

See the [release authority comparison](release-authority.md) for the approval options, repository checks and trust decisions that remain open.

**Goal.** A contributor using any computer, coding assistant or model opens a pull request. Once reviewed work merges to `main`, GitHub builds and tests the resulting commit. An enrolled household computer can automatically deploy eligible hub and dashboard changes, verify recovery and show the result. The contributor can close the laptop after merging. Use the always-on Windows pilot host as the first target. [Comparing future hubs](#capacity-experiment) remains independent.

**Today.** The [host candidate workflow and client](hub-candidates.md) extend the earlier tests with an isolated export, Windows executable smoke test and outbound discovery. Artifact checks cannot promote a release. At [59ad73f](https://github.com/qayshp/AmbientGuardian/commit/59ad73f) the [host workflow](../.github/workflows/guardianhub.yml) tests PRs and pushes to `main` on Windows and Linux. [Android CI](../.github/workflows/android.yml) runs on selected paths or manual dispatch. Neither workflow updates a household. The [Windows installation](experiments.md#december-25-2026--passage-review-and-portal-interruption) uses operator-verified exports and a private launcher. [Supervision](dashboard-supervision.md) recovers an installed version. A [separate timed task](experiments.md#december-27-2026--host-maintenance-rehearsal) can attempt one owner-approved local package after report and reminder checks. No automated build selection, distribution or standing deployment authority is enabled.

| Proposed responsibility | Required behavior |
| --- | --- |
| GitHub builds | Require a reviewed PR, [protected branch and required checks](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches). Recheck the exact merged commit, including shared protocol changes. A branch update alone is insufficient. Skip rollout for docs-only changes. Build once on hosted runners. Never run PR code on the household computer. |
| Separate release authority | Promote those same tested bytes. Bind the repository, approved workflow, full source revision, component, channel, increasing release number, expiry, dependency hashes, bundle digest and compatible versions to a signed manifest. Check [provenance](https://docs.github.com/en/actions/concepts/security/artifact-attestations) separately from permission to deploy. Hold failed, missing or superseded builds. Keep signing keys away from build scripts and the home. |
| Household update manager | Request releases over an outbound connection. Verify the pinned signer, provenance, freshness and local policy before staging. No inbound webhook, live Git checkout or [self-hosted CI runner](https://docs.github.com/en/actions/reference/security/secure-use#hardening-for-self-hosted-runners). Isolate the updater from camera credentials and private data. Expose controls only to the authorized local owner. Show installed, offered and last healthy versions, pending approvals, pause, retry and failure reasons locally. Keep working offline on the last healthy version. |
| Local supervisor | In an approved window check available space, baseline health and a tested backup. Defer during monitoring gaps or report generation. Stage the verified bundle and its dependencies while the current version runs. Preserve Stop through restarts. Transfer the writer lock once. Verify the running commit, authenticated dashboard, archive, reporting and advancing checks from previously healthy sources. A dark scene need not contain a detection. |
| Recovery | If verification fails, stop the candidate, restore the prior compatible software and verify it against the current archive. Never restore an older database over new events. Keep a failed version quarantined across reboots until an explicit retry. Block incompatible Android updates. Halt and report locally if recovery fails. Ignore duplicates and late older builds. Keep the viewer and clocks informed of gaps. |

**Enable in stages.** Review the [eligibility rehearsal](https://github.com/qayshp/AmbientGuardian/pull/60) for [DEV-8](https://github.com/qayshp/AmbientGuardian/issues/33) on invented evidence. Use the [managed computer record](operator-trials.md#managed-computer) to rehearse two distinct releases, interruption, a bad bundle and failed health checks on disposable data. Verify one writer, preserved event IDs and photo bytes, no repeated install and a working Stop with the laptop offline. Start real updates with explicit approval per version. Only a separately approved policy could later allow routine compatible updates automatically. Keep changes to the updater, signing trust, schema, permissions, privacy, retention or incompatible protocols attended. Hold unclassified changes for review.

**Android remains separate.** A merge can prepare a candidate. The host can track versions and offer verified packages after publication. Signing, release approval and Android installer prompts still apply. No remote camera Start. See the [Home release contract](guardianclock-updates.md#release-contract).

### Publish one Android package

The proposed GuardianClock Home embeds the node service. Include an Android hub role only if the Portal path is selected. Keep the standalone Node, Lab and installer experiment out of the household release. Use the [release contract and Obtainium settings](guardianclock-updates.md#release-contract) for exact names, filters and signing checks.

1. **Build a reviewed commit.** For the initial attended release, dispatch from protected `main`, record the full commit and associate it with a unique release tag. A future merge build must meet these same checks before promotion. Require an increasing [version code](https://developer.android.com/studio/publish/versioning), including test releases distributed in the field. Run read-only PR checks without signing secrets. Build and test a non-debuggable APK covering API 28 and 29 and both ARM architectures on hosted runners. Keep CI outside the home network.
2. **Approve and sign.** A separate protected job verifies the digest, package, version, permissions and reviewed source before signing. Use a dedicated Home key, isolated from project build scripts, and test restoration from encrypted offline backups. A sole maintainer can explicitly approve where policy permits. With [prevent self-review](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#required-reviewers) enabled, a different eligible reviewer must approve. If the required approval is unavailable, hold publication.
3. **Publish verified bytes.** Check the final signer with [apksigner](https://developer.android.com/tools/apksigner). Only the publishing job needs release write access. Record the file size, SHA-256, version, source commit, supported hub protocol and recovery instructions. Test one candidate before making those identical bytes stable. Check redistribution rights, including the Portal SDK. Keep credentials, configuration, captures and household information out of public assets.
4. **Install with a person present.** Verify the updater and Home signer fingerprints independently during setup. Use [Obtainium](https://github.com/ImranR98/Obtainium) with the stable release filter and expected signer. Start with manual checks. Enable periodic checks only by choice. A verified file transfer is the alternative if a browser or picker is unavailable. An ordinary [trusted installer](https://developer.android.com/reference/android/content/pm/PackageManager#canRequestPackageInstalls()) can still require [Android confirmation](https://developer.android.com/reference/android/content/pm/PackageInstaller.SessionParams#setRequireUserAction(int)). Count prompts per changed package. Never promise silent installation or a single tap across packages.

The [verified updater packages](guardianclock-updates.md#evidence-before-a-device-trial) meet the basic Android and processor requirements. A device-specific installer restriction remains possible. If a manufacturer blocks installation, keep its working build and record that device as an exception. A custom updater cannot grant itself system privileges.

### Roll out and recover

- **First enrollment.** Install `com.qayshp.ambientguardian.clock.home` beside the debug clock and [Day Clock](orientation-clock-setup.md). Different [signing certificates](https://developer.android.com/studio/publish/app-signing) prevent an ordinary in-place upgrade. Keep the existing pilot working until direct pairing and recovery pass. Run only one camera owner per device. Preserve existing launchers, startup settings and package verification.
- **Routine update.** Verify compatibility between old and new versions. Update one Fire, then the other, then the Portal when the mixed versions can interoperate. Otherwise hold the release for a compatible transition. Arrange a coverage gap, stop capture locally and confirm expiry of live evidence. On cancellation, check the old version still opens. On success verify the running build, a clock minute change, pairing, preview and fresh results after an agreed local Start. Updating the selected hub affects every room. If it runs on a computer, schedule its maintenance separately.
- **Failed update.** Halt further installs. Restore the orientation display with Day Clock and mark lost coverage. Repair with known-good code, compatible data migrations, the same signing identity and a higher version code. Avoid uninstalling or clearing data. Lost signing authority requires an explicit migration and new enrollment.
- **Power recovery.** Test clock startup independently from camera startup. Plan manual Start for the first Home release. Home currently inherits the experimental opt-in controls, which need separate validation or removal before inclusion; see [clock recovery](#clock-recovery). Stop cancels resume. An update or heartbeat cannot grant permission. Record unlocks and taps.

### Conditional alternatives

**Local software cache.** If internet-isolated clocks need updates, import the verified APK to the selected host from a phone or let an authorized host fetch it. A separate camera-free updater may fetch a signed catalog over pinned HTTPS. Bind the channel, package, version, minimum SDK, size and digest to the exact file. Reject unexpected paths, redirects, oversized files, wrong signers and replay. Keep the last good set during a failed sync. An offline check can only offer releases already present.

**Computer host.** Use the [separate hub release process](#updates-after-a-merge). An Android signature cannot authenticate Python code. Keep credentials and writable household state outside software directories. Let the existing data owner perform backups. A deployment account needs no archive access.

## Moving history without losing events

Run `python -m unittest discover -s tests -p test_archive_copy.py -v` in the [test environment](../CONTRIBUTING.md#host-baseline) first. These [three disposable checks](../tests/test_archive_copy.py) force SQLite write-ahead logging. They compare ordered rows, image bytes and settings. They also reject a missing source with no events or withdrawn image consent without modifying the copy. A database integrity check can succeed on an incomplete base file. Use a consistent SQLite snapshot and independent logical comparison. Matching counts and byte lengths alone are insufficient. The fixture covers only the archive database. The surrounding files and their retention and access policies require separate verification.

Keep one private archive on the selected host. Preserve the source [archive policy](../hub/README.md#one-year-event-history) and original timestamps subject to storage during rehearsal. If the computer remains the host, test backup and restoration without an unnecessary live transfer. The [desktop limits](privacy.md#what-remains-after-a-check) are 10 GiB with a 1 GiB reserve. A previous [Portal inventory](hardware.md) showed about 13 GiB free. Measure current free space and daily growth, allow for the OS, database maintenance and upgrades, and show projected as well as actual retention. Evict old images first and disclose gaps. Keep source image buffers short-lived and in memory.

1. Rehearse on synthetic data. Before a live transfer, agree on a cutoff, pause the archive writer and take a consistent private backup of the archive, source settings, room registry, aliases and authentication state. **Never pause by excluding a source or turning off still retention.** Either action can delete its saved photographs. Use a verified transfer and keep the original protected through acceptance.
2. Restore source IDs, room mappings and still consent **before opening the copied archive for normal use**. The [archive guard](../hub/README.md#archive-safety) rejects an incomplete roster. Older builds can purge images when a source is missing. Explicit exclusion or withdrawal still deletes images. If consent is uncertain, stop migration. Never revive a revoked permission.
3. Compare event IDs, timestamps, types, source and room IDs, plus hashes of stills eligible at the same cutoff. Verify paging, filters and individual sightings beneath grouped notices. A rename updates historical captions. A device move changes future events only. A room merge combines views while preserving original records.
4. Keep the original writer paused. Switch one source at a time and verify a hub restart, viewer re-enrollment and the first new events. If validation fails, stop the new writer and reconcile any new events by stable ID before reopening the original. Keep backups private and respect consent and expiry during cleanup.
5. Before retiring the old database, [repeat the comparison](experiments.md#december-26-2026--archive-comparison-and-update-readiness) against a fresh, consistent snapshot of the active host. Check integrity and compare every original event with its own still length and digest or an explicit indication that no still existed. Investigate differences, including expiry and consent changes, before disposal. Never restore withdrawn images. Confirm the owner's decision, keep the old writer disabled and verify that the intended copy alone was removed. The active archive continues to rotate.

## Implementation and acceptance

The milestones below preserve the [original D1–D14 checks](https://github.com/qayshp/AmbientGuardian/blob/8ae211e6902c4a235b4610655b252d923b7dfe44/docs/deepseek-v4.1-flash-fast-roadmap.md#acceptance-checks) with revised ordering. The rows are acceptance criteria. The [handoff](handoff.md) records progress. A build passing CI alone does not establish device readiness.

| Phase | Original checks | Evidence required to proceed |
| --- | --- | --- |
| M0 · Clock recovery, installer and capacity | D7, D12 and early D10–D11 investigation | Evaluate [M0C](#clock-recovery) first. For M0A build two increasing test versions in the same job using one test key. On Portal and both Fires, cancel, retry, upgrade and retain a setting. Exercise self-update and an updater installing a **different** harmless app. Record actual prompts and installed versions. Run the three-stream fixture trial independently. |
| M1 · Release identity | D1–D3, D8–D9 | Match the reviewed commit, version, signer and published hash. A wrong signer, package, corrupted file, unintended prerelease or non-increasing version cannot replace Home. Keep test secrets separate. |
| M2 · Direct pairing | D6 | Pair each remote camera source with capture off, including the Portal when using a computer hub. Test swapped endpoints, wrong pins, invalid tokens, replay, revocation and address changes. Send no bearer on pin mismatch. Restart from saved pairing without ADB. |
| M3 · Selected hub and archive | D4–D5, D14 | Record the M0B comparison, select one supported host and rehearse enrollment and archive restore. Verify the phone dashboard, access denial, history and restore. For a computer host also test a mismatched bundle, dependency failure and unhealthy running process across two sync cycles. |
| M4 · Attended rollout | D7, D12–D13 | Test candidate then stable delivery, mixed versions, storage pressure and higher-code repair. Pairing, consent, settings and history survive. Confirm GuardianClock and Day Clock both open on each device. |
| M5 · Outages and recovery | D6, D10–D11 | Test Tailscale loss, internet loss, cold start without internet, delayed Wi-Fi, screen lock and a separately approved physical reboot. Stop stays off. Measure clock and coverage recovery separately. Test any future opt-in resume in its own approved trial. |
| M6 · Sustained operation | D1–D14 | Run the combined trial below and a seven-day fixture soak. Record exceptions by device, maintenance gaps, recovery steps and an explicit decision on each fallback. |

The [reviewed M0 lab](../android/m0test/README.md) isolates the original experiment from production. It records installer requests, boot and package replacement separately. Verify that the actual system prompt is visible and the installed version advances. An emulator ADB upgrade or a test service starting on boot cannot establish OEM installer support or camera recovery.

### Clock recovery

Review the [device-by-interruption comparison](clock-return.md) before selecting a route. It distinguishes the ordinary launcher entry, existing startup integrations and a possible default Home role.

**[M0C](https://github.com/qayshp/AmbientGuardian/issues/4) is the first implementation task.** The [Portal incident](experiments.md#portal-clock-interruption) shows why a working camera endpoint or a running process alone cannot verify the display. Investigate the crash cause separately from restoring the clock.

1. Test opt-in recovery after boot, wake, process loss, launcher takeover and caregiver exit. Bound retries. Keep capture off unless an interrupted live session was opted in for recovery. A deliberate Stop must persist.
2. With approval, start on Portal Go with cameras off. Test an approved reboot separately from wake and accidental displacement. Verify the clock stays visible after the launcher settles and advances through two minute changes without a computer, hub or network connection. Record delay, interventions, build and failure reason if known. Preserve Day Clock and verify the operator can exit and return.
3. Count automatic recovery only when no operator action was needed. If blocked, document the required action and demonstrate a fallback. Report the limitation explicitly. A heartbeat, boot broadcast or foreground service alone cannot pass this test.

Record clock visibility and advancement separately from camera coverage and Wi-Fi or Tailscale health. When visibility cannot be established, report it as unknown. M5 retains fleet-wide outage, lock and delayed-network tests.

**Evidence through December 18.** Six simulated checks passed on the [opt-in prototype](../android/README.md#guardianclock-prototype). The [physical trial](experiments.md#december-18-2026--portal-recovery-trial) failed automatic foreground recovery after both crash and reboot. Manual reopening restored capture only after the crash. On reboot both settings survived but the live marker disappeared before launch. The [shared cleanup path](architecture.md#android-and-computer-components) needs tracing. No equivalent Fire trial.

Review the [test and research assignments](tasks.md) before changing lifecycle behavior. Preserve both default-off choices, prior live evidence, one-shot consumption, permission and installation checks, deliberate exit and both Stops. Test opted-in camera restoration separately with consent, a new stream, fresh dashboard results and a working Stop. Record each interruption as automatic, manual or unsupported per device. No foreground or permission bypass.

### Capacity experiment

**M0B is a characterization experiment.** Compare the Portal with an existing computer. Use [LabRunner](../android/app/src/debug/java/com/qayshp/ambientguardian/lab/LabRunner.java) as the baseline. It currently alternates up to two inputs and has no test archive or phone dashboard. The [Android build](../CONTRIBUTING.md#android-without-a-device) compiles the lab but runs JVM tests only in Clock, Node and M0. The [reference schedule](https://github.com/qayshp/AmbientGuardian/pull/70) defines the slot accounting. The [timed computer replay](../experiments/source-schedule.md#timed-computer-replay) runs three independent public fixtures with the host sampler and local viewer requests. Use both when comparing the Android runner. Match the workload before interpreting its counts. If added to `:app`, provide the test dependency and include `:app:testDebugUnitTest` in CI.

- **Without a device**, give each public fixture source its own production time, sequence and stream generation. Exercise normal rates, duplicate and stale deliveries, one stalled peer, recovery and an overrun at the last slot. Set both interval and maximum age to 2,000 ms. Require per-source scheduled slots to reconcile with attempted and skipped slots. Report unfinished attempts, usable results, stale or otherwise rejected results and deliveries separately. A stalled source must not suppress its peers or keep stale evidence current.
- **Boundary case found by code inspection.** Count deadlines in `[start, end)`. The current runner increments `schedule_skipped` after processing without limiting the count to that range. At a 2 s interval, a single poll finishing at 2.1 s during a 2 s trial can count the 2 s slot even though it lies outside the trial. Verify the denominator independently before interpreting existing or new reports. No measured historical count has been adjusted.
- **With an approved Portal session**, run three clocked inputs with the display active, a sample phone view and representative archive writes. Keep the computer out of the data path and block internet in an authorized test environment. Report the duration, on-time yield, longest gaps, clock continuity, viewer latency, resource use and archive growth. Close the investigation with a documented recommendation and unresolved limits. No separate numeric M0B capacity threshold has been agreed. The following 30-minute acceptance criteria belong to M6.
- **Compare hosts before M3.** Replay the same three clocked public inputs on an existing computer with identical deadlines, viewer requests, storage workload and outage conditions. Record version, fan-out, dropped work, power, heat, peak memory, growth, recovery after restart including login or unlock, update burden and recurring cost. Compare results per source. Keep the candidate host in the data path and remove developer assistance. State missing evidence rather than silently preferring either host.

### Combined trial

Start with public fixtures, then use separately agreed, attended live windows under the [privacy rules](privacy.md). Keep all three clocks visible, open the dashboard on a phone, enable test archive writes and remove ADB and developer relays from the path. Keep the chosen household hub running, including when it is a computer. Run for 30 minutes, then repeat with internet blocked and home Wi-Fi available.

- **Continuity.** Check every clock minute and all 180 fixed ten-second windows per source. Require at least one fresh, distinct result per window under normal load. Separately report usable detections out of 900 scheduled checks per source, stale results, duplicates, skipped checks, low contrast and longest gaps. Count deliberate outage intervals separately.
- **Capacity.** Record capture rate separately from sampling rate, age basis, request and inference latency, dashboard response, CPU, memory, thermal behavior and storage growth. Measure the impact of a slow peer. Use public fixtures to test 15-day photo expiry, both event lifetimes and eviction without waiting for real household history.
- **Decision.** If the selected host falls behind, compare staggering requests and local inference triggered by fresh frame publication. Compare the same inputs and deadlines. Shift work only when the alternative improves measured freshness without degrading the clocks. If storage alone fails, adjust still size or frequency with agreement before moving the archive.

This trial evaluates deployment reliability. [Room transitions, prolonged stillness, possible floor-level posture and caregiver notifications](roadmap.md) require separate validation. Keep audio, facial identification, continuous recording, cloud inference and activity-triggered external alerts out of this trial.
