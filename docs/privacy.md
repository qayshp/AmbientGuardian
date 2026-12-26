# Data, consent and shutdown

## Who can see a frame

The default deployment is the existing clock, with monitoring stopped. New installs default to camera off. With [opt-in recovery](deployment-proposal.md#clock-recovery), even a manual reopening after interruption can resume capture. Agree on unattended restarts in advance and use Stop before maintenance or changes in consent. Before choosing **Start camera**, agree with everyone who may be in view on the camera's field of view, the purpose of monitoring, which device will analyze the images, and who may see a preview or result. A supervised framing check also requires agreement to view the image. Revisit that agreement when a visitor enters or the camera moves. **Back to clock** keeps capture running. **Stop camera** on the control screen or foreground notification ends it. [Framing procedure](roadmap.md)

| Inference location | Where the image goes |
| --- | --- |
| Same Fire or Portal | The camera app holds the latest JPEG in memory. A separate Android lab app fetches it over authenticated device loopback and runs the bundled model on the CPU. The caregiver preview can show the frame on that tablet. |
| Paired Portal or computer | The computer pilot or a separate Portal lab trial receives the JPEG and processes it in memory. A party operating a computer relay is also trusted with the image passing through that computer. The optional direct private Wi-Fi experiment uses standalone Node and the Android lab. GuardianClock uses forwarded loopback in the pilot. |

The default listener binds to loopback and requires a random per-install bearer token. Lab pairing uses an authorized, encrypted ADB connection. On the optional direct Wi-Fi route, the source binds its selected private address and restricts the connecting peer by address. The paired Android hub pins the source certificate before sending the bearer over TLS. Android Keystore holds the TLS private key. Reserve the trusted ADB host for setup and testing. Capture and lab apps have separate package data and permissions. [Transport and pairing](../android/#direct-wi-fi-experiment)

## What remains after a check

The capture service replaces the current JPEG as new frames arrive. A preview or authorized request holds a frame while using it. The configured dashboard keeps event types, timestamps, source IDs, device and room labels, and any opted-in stills in a private SQLite archive on the hub computer. The rolling retention period is 15 days for both metadata and images. The hub checks expiry on startup and while running. Pairing credentials and settings persist separately. Demo events stay in memory unless the operator supplies an archive path. Demo settings, viewer key and passkey enrollment can persist across runs and ports. Use [isolated settings](../CONTRIBUTING.md#isolated-dashboard).

**Keep event stills** is a per-device choice, off by default for real devices. When enabled, the paired hub can keep one JPEG from the frame that produced a detection or confirmed a scene change. While the hub requests evidence, the source can hold up to four recent scene-event JPEGs (2 MiB total) for up to ten seconds. The hub targets a 10 GiB archive budget and a 1 GiB free-space reserve. Under storage pressure it removes the oldest stills first. Event records can remain visible after their images have been evicted. Turning stills off or excluding the device removes that source’s retained images. Locking the browser clears the tab. The archive survives hub restarts.

Even a sequence of room labels and times can reveal someone's routine. The default computer display shows metadata. Terminal output, `--json`, and Android's `-e show true` can become an activity record if redirected or logged. Keep routine live checks transient. For an agreed QA run, retain only what answers the test, such as aggregate counts of fresh positives, usable negatives and unknowns. Benchmark checkpoints deliberately written to disk persist until deleted. Keep private addresses, pairing files, diagnostic logs, real room names and individual timelines out of Git. [Observation fields](../protocol/) · [Attended tests](experiments.md)

## Room awareness and notifications

The local browser dashboard receives room and device labels, evidence status, the most recent unambiguous sighting time and timeline records. **View still** requests one retained image through the paired connection. The server requests no browser caching. A caregiver with access could still take a screenshot. The dashboard key grants access to observations, retained stills, device settings and passkey enrollment. Share it only with caregivers who should have those permissions. Device credentials stay on the hub and devices.

The dashboard gives a signed-in browser a session cookie, so refreshing keeps it unlocked. **Lock dashboard** revokes that browser session across tabs. Sessions expire after 12 hours or when the hub restarts. Closing a viewer leaves the hub running. With a passkey, the browser connects the caregiver to their authenticator, and the hub stores the public verification credential. The authenticator handles the private key and any local PIN or biometric check. Rotating the viewer key and restarting the hub invalidates earlier passkey enrollments. [Local dashboard](../hub/#local-room-dashboard)

Today a usable frame can yield a person detection or a usable negative. Stale input and frames that fail the image-quality check yield unknown. The computer's optional `--activity` keeps detector changes per camera and can time a visible detection with little scene change. Loss of fresh input breaks continuity. A visible person can move without triggering the scene-change threshold. Physical stillness, floor position, room-to-room movement and the need for help remain unverified. The Android foreground notification already provides camera status and Stop. The prototype sends no automatic caregiver or emergency messages. [Current implementation](architecture.md)

For a future opt-in household pilot, choose each room and feature separately. A possible move between neighboring rooms would require fresh observations in distinct physical rooms. Room aliases instead represent multiple names for the same room. Overlapping views, missing coverage or multiple people can leave that transition uncertain. A stillness timer or a possible person-on-floor state would need its own validation, including recovery from poor light and missing frames. A visual prompt should describe what was observed and ask for a human check.

Agree on the rooms, access and image retention before enabling a household timeline. Use a directory accessible only to the hub operator, outside the repository and shared or synced folders. The SQLite file can be read directly by accounts with filesystem access. The viewer key protects access through the dashboard. External notices would also need explicit recipients and a choice of delivery method.

## Morning snapshots

[Automatic morning reports](../hub/README.md#automatic-morning-reports) require explicit opt-in. Plain text includes times, room names and grouped observations. With a [passage profile](../hub/README.md#experimental-passage-review) it can also expose the home layout, inferred routes and intervals between sightings. Keep the profile private alongside the other settings. Keep the index and files in the private archive directory, outside source control and cloud sync. They inherit host storage protection. No images, audio, identifying device fields, credentials or automatic external delivery. Room names can still be sensitive. Every paired viewer can read these reports.

While enabled, the host checks at startup and periodically, expiring managed reports when their first window boundary reaches the 15-day cutoff. Downloads check expiry independently. Stopping the hub or disabling export stops on-disk rotation. An operator must review leftover files when retiring the host, changing retention or removing consent. Downloaded copies, backups and manually modified files need their own deletion plan. Locking the dashboard cannot retract a copy.

## Future access and retention

[Product goals PV-01–05 and IN-01–02](AmbientGuardian-Product-Handoff.md#7-privacy-and-incident-review) do not expand pilot permissions. Keep reporting useful without photographs. Use non-imaging sensing inside bathrooms. Treat room histories, derived estimates, caregiver notes and exports as sensitive. A future testing mode needs visible status and automatic expiry.

- **Retention.** Set separate limits for observations, estimates, statistics, images, backups and exports. Decide how expiry, deletion, revocation and storage pressure affect derived data before adding incident holds. Start with manual selection of existing authorized evidence, including metadata alone. Never restore revoked material or grant image rights through synchronization.
- **Access.** The present viewer has broad rights. Before sharing selectively, implement and test independent revocable grants for dashboard, live view, images, preservation and export. Remote viewing is separate from receiving a notice.
- **Delivery.** Remote summaries and notifications are [core goals](AmbientGuardian-Product-Handoff.md#who-gets-what). Use simulations only under current rules. Before external delivery revise the policy explicitly, review provider metadata exposure and bystanders, authorize each recipient, channel and payload, and verify cancellation, expiry, failure and acknowledgement. No automatic attachments. Provider acceptance does not show that a person saw the message. Audio, biometric recognition and automatic emergency action remain outside the pilot.

## Morning notice proposal

**Design only.** The pilot keeps [daily text](../hub/README.md#automatic-morning-reports) local. The [optional brief](../hub/README.md#private-morning-brief) is a private copy. No provider is configured. The initial delivery experiment should use a simulated recipient and invented reports.

- Use the verified, indexed snapshot for the intended ending morning. A ready notice can say “Your morning report is ready.” If the correct file cannot be verified, distinguish a missing report from an uneventful night. Do not substitute yesterday's file. A delivery failure must not block collection or remove a local report.
- Authorize the recipient, channel, local delivery time, quiet hours and expiration separately. Test duplicates across restart, withdrawal, late files, clock changes, ambiguous provider responses and bounded retries. Record provider acceptance separately from actual receipt. Avoid names, observations, report contents, photos and credentials in notices and logs.
- Treat viewing as a separate grant. A proposed read-only report page could use [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) with restricted tailnet access and an explicit revocable viewer grant. Test access denial and revocation. Do not expose the archive directory or full dashboard. The [current listener](../hub/dashboard.py) expects a local host and origin. A phone cannot use another device's localhost URL. No public sharing or keys in links.

| Candidate | What to evaluate |
| --- | --- |
| Phone notification | [Pushover](https://pushover.net/pricing) needs a receiving app. Evaluate [optional mobile encryption](https://pushover.net/api), lock-screen previews, provider metadata and revocation. |
| Email | A dedicated sender using the [Gmail send-only scope](https://developers.google.com/workspace/gmail/api/auth/scopes) can avoid inbox access. Review credentials, forwarding and retention. |
| SMS | Check [number, message, carrier and registration costs](https://www.twilio.com/en-us/sms/pricing/us) for the recipient's region. Assume a lock-screen preview may be seen by others. |

A notice-only approach minimizes disclosure. Sending an actual summary, attachment or evidence needs its own explicit decision under [future access and retention](#future-access-and-retention).

## Verify offline operation and stop

The installed model runs locally. The three-device tests used private transports, including computer-assisted relays. To verify a WAN-independent installation, first pair the intended devices, then test on an isolated LAN with internet egress blocked while local connectivity remains available. Use public fixtures to check inference, loss and recovery of a source, and which peers receive traffic. Repeat the local notification check if that feature is implemented. Record whether the clock advances and results continue. This acceptance check is still pending for a complete household deployment. [Measured topologies](benchmarks.md)

Stop each enabled camera and confirm its preview clears, its endpoint stops serving frames and the clock is visible. On Portal, verify that the saved OEM framing was restored. The stock camera client can remain active. End the hub session and remove its temporary relay mappings and pairing files. To retire a deployment, remove the app-private pairing data on each side and any consented diagnostic exports or checkpoints. Uninstall only project packages selected for removal. Preserve the original Day Clock, its data, launcher and boot settings. [Stop and rollback commands](../android/#stop-and-roll-back)
