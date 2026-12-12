# Deployment process: signed releases and pinned frame transport

**Status:** proposal for review. No code is changed yet.

This document is the design behind the [deployment roadmap](deepseek-v4.1-flash-fast-roadmap.md). It covers the build, signing, hub, frame transport, device update and recovery process. It does not change the camera or monitoring logic, except for the setup and boot hooks named in M2 and M5.

## 1. Terms

| Term | Meaning |
| --- | --- |
| Release | A Git tag `vX.Y.Z` and the signed files built from it. |
| Build | The GitHub job that compiles the APKs and runs checks. |
| Sign | The GitHub job that adds the release signature and publishes the files. |
| Sync | The hub timer that downloads, verifies, stages and deploys a release. |
| Stage | Copy the signed files to the hub update directory. |
| Deploy | Stop the hub, switch to the new release, start it and check health. |
| Offer | The device sees a new version in GuardianUpdater. |
| Install | The user confirms the system installer. |
| Activate | The new app starts and capture resumes. |
| Pair | Exchange the device certificate, token and hub address once. |
| Rollback | Return to the previous hub release, or install a rebuild of the previous app tag with a higher `versionCode`. |

## 2. Why no app store

The devices do not share a usable app store.

| Option | Fits? | Reason |
| --- | --- | --- |
| Google Play | No | Not installed on Fire OS or Portal. No Google Mobile Services. |
| Amazon Appstore, public listing | No | The app would be public. Review is required. The Portal has no Amazon Appstore. |
| Amazon Live App Testing | No | It supports Fire devices. It sends invitations to testers. It needs an app listing and review. It is a test channel for an app that will go live, not a permanent private deployment. It does not cover the Portal. |
| Meta Portal store | No | Meta does not offer a public store for Portal apps. Installation is by ADB. |
| F-Droid | No | It needs a reproducible build from free software only. The source is public, so source is not the blocker. The clock uses a Portal SDK, and the build is not reproducible today. |
| Obtainium | Partial | It can track the public GitHub releases with no token. It cannot install silently. It cannot help the Portal if in-app install is blocked. It is a fallback for the Fires only. |
| Device owner or MDM | No | It needs provisioning and a factory reset. Fire and Portal do not support standard Android Enterprise. The project rejects device owner. |
| Amazon Appstore Beta Hub | No | It is for Fire TV testers, not Fire tablets or Portal. |

Conclusion: no store gives automatic deployment across both vendors on these devices without making the app public. The practical intermediary is the hub computer plus a small updater app. The updater is the intermediary app. The hub update server is the household store, and it stays on the LAN.

The repository is public, so the release files are public. That does not weaken the update path: the system installer accepts only a build signed with the release key. Obtainium can track the public releases with no token. It is the lowest-code fallback for the Fires. It removes the custom updater but keeps the one tap, and it does not cover the Portal. This proposal does not choose it.

## 3. Architecture

```
Git tag v0.2.0
      |
      v
GitHub-hosted build job: build unsigned clock + node APKs, run tests
      |  workflow artifact
      v
GitHub-hosted sign job: environment `release`, required reviewer
      |  sign, verify the signer, publish
      +--> GitHub Release (public APKs, SHA256SUMS, update.json)
      |
      v
guardian-sync.timer on the hub: poll, verify, stage, deploy, health check
      |
      v
Hub update directory (stable/)
      |
      +--> guardian-updates.service (LAN TLS, pinned by device)
      |          |
      |          v
      |    GuardianUpdater on Fire/Portal
      |          |
      |          v
      |    PackageInstaller (one tap) --> GuardianClock
      |
      +--> guardian-dashboard.service (dashboard on loopback, archive outside Git)
                 ^
                 |  TLS 1.2, device certificate pinned by hub, bearer token
                 |
          GuardianClock on Fire/Portal
          (direct listener on port 18778)
```

Boot path:

```
Power on -> Android boot -> BOOT_COMPLETED (opt-in)
          -> CaptureService (foreground, camera)
          -> direct TLS listener
          -> GuardianClock visible if it is the default home
Update    -> MY_PACKAGE_REPLACED (opt-in)
          -> CaptureService restarts
```

There are three independent trusts:

1. The hub trusts each device certificate for frames.
2. Each device trusts the hub update certificate for updates.
3. Each device trusts the release signing certificate for app code.

Do not combine them. A hub update certificate is not a code-signing key. A device frame certificate is not a hub identity.

Components:

| Component | Runs on | Job |
| --- | --- | --- |
| `release.yml` build job | GitHub-hosted runner | Build unsigned APKs from the tag. Run tests. Upload artifacts. |
| `release.yml` sign job | GitHub-hosted runner in the `release` environment | Verify artifacts. Sign. Verify the signature. Publish the GitHub Release. |
| `guardian-sync.timer` | Hub | Poll the public release. Verify the checksums and the signer. Stage, deploy and health-check. Roll back on failure. |
| `guardian-dashboard.service` | Hub | Dashboard and inference. Loopback only. Polls direct device links. |
| `guardian-updates.service` | Hub | Serve `update.json` and APKs on the LAN with TLS. |
| `GuardianUpdater` | Each Android device | Check, download, verify and start the installer. |
| `GuardianClock` | Each Android device | Clock, camera, capture and direct TLS listener. |
| `GuardianNode` | Optional | Capture-only app for diagnostics. |

## 4. Release identity

### 4.1 Tag rules

- A release tag has the form `vMAJOR.MINOR.PATCH`, for example `v0.2.0`.
- Each new tag must be greater than the last tag.
- Do not reuse a tag.
- Do not use pre-release suffixes for device builds. A suffix would break the version mapping.
- A rollback is a new build from an old tag with a higher `versionCode`. It is not a lower version.

### 4.2 Version mapping

```
versionCode = major * 1,000,000 + minor * 1,000 + patch
versionName = tag without "v"
```

Examples: `v0.2.0` gives 2,000. `v0.2.1` gives 2,001. `v1.0.0` gives 1,000,000.

Limits: major 0 to 2099, minor 0 to 999, patch 0 to 999. The result must be at or below 2,100,000,000. The build checks the final value. It fails if the tag does not match the pattern.

The current debug builds use `versionCode 1`. The first signed release is higher. A debug build cannot update a release build because the signer differs. This is intended. The first signed release needs one uninstall on each device. See section 11.3.

### 4.3 Release key

- Generate one RSA 4096-bit key with a 25-year validity.
- Use one alias, for example `ambientguardian-release`.
- Build the keystore once on an offline machine.
- Store it as a base64 value in the GitHub Environment secret `AG_KEYSTORE_B64`. The environment is `release`.
- Store the store password and the key password in the same environment as `AG_KS_PASS` and `AG_KEY_PASS`.
- Keep two offline backups of the keystore and its passwords. One stays in the house. One stays outside the house.
- Do not put the keystore or its passwords in Git, in chat, in a workflow file or in logs.
- Record the certificate SHA-256 in this document when the key is created. The digest is public. GuardianUpdater pins it.
- Test a restore from the offline backup before the first release. A lost key means an uninstall and a new pairing on every device.
- Check that the secret reaches only the sign job. A job must name the environment to read it.

~~~sh
keytool -genkeypair -keystore release.jks -alias ambientguardian-release \
  -keyalg RSA -keysize 4096 -validity 9125 -dname "CN=AmbientGuardian Release"
~~~

Encode the file as base64. Paste the value into the secret. Delete the local file.

Keep one copy of the certificate digest in the repository and one in the updater source. CI compares them. The digest is public.

Why the key lives in GitHub:

- A self-hosted runner on a public repository is unsafe. Anyone who can get a workflow onto the runner can read its files, and the runner can reach the key.
- The key is available only to a job that names the protected environment and passes its rules.
- The GitHub-hosted machine is disposable. It is destroyed after the job.

Limit: a GitHub account or organization compromise is now part of the key risk. Controls: 2FA, tag protection, required reviewers, prevent self-review and an environment limited to `v*` tags. The offline backups are the recovery path if the secret is lost or exposed. Rotate the key if it is exposed. See section 9.

Key rotation is a migration, not a routine step. The updater pins the release key. A new key needs a new updater signed by the old key, or a manual install on every device. Plan it before it is urgent.

### 4.4 Build and sign steps

1. The build job checks out the tag. It sets `-PversionCode` and `-PversionName`.
2. It runs `:clock:assembleRelease`, `:node:assembleRelease` and `:updater:assembleRelease` with no signing config. The APKs are unsigned.
3. It runs unit tests and lint. It records the SHA-256 of each unsigned APK in `build-info.json`.
4. It uploads the unsigned APKs and `build-info.json` as a workflow artifact with a 7-day retention.
5. The sign job names the `release` environment. It waits for the required reviewer.
6. It downloads the artifact. It checks the SHA-256 values.
7. It decodes the keystore from the secret to a temporary file.
8. It aligns and signs each of the three APKs with `zipalign` and `apksigner`.
9. It runs `apksigner verify --print-certs`. It stops if the signer digest is not the pinned digest.
10. It computes the signed SHA-256 values.
11. It writes `update.json` and `SHA256SUMS`.
12. It creates the GitHub Release and uploads the three signed APKs, `SHA256SUMS` and `update.json`.
13. It deletes the keystore and any password file in an `always()` step.

Use `--ks-pass env:AG_KS_PASS` and `--key-pass env:AG_KEY_PASS`. Do not put a password on the command line. Clear temporary files in a `trap` or an `always()` step.

The hub is not part of this job:

- The hub can be off or asleep when a release is published.
- The sign job needs no access to the household network.
- The hub picks up the release on its next sync. No host needs to be online at publish time.

Limit: the release files are public. Anyone can download them. Only a build signed with the release key installs as an update. Do not put household data in a release note, a file name or an asset.

### 4.5 Update manifest

`update.json` is the only file the updater reads for version information.

```json
{
  "schema": 1,
  "channel": "stable",
  "generated": "2026-12-12T12:00:00Z",
  "tag": "v0.2.0",
  "apps": {
    "com.qayshp.ambientguardian.clock": {
      "versionCode": 2000,
      "versionName": "0.2.0",
      "file": "GuardianClock-0.2.0.apk",
      "sha256": "REPLACE",
      "size": 1234567,
      "minSdk": 28
    },
    "com.qayshp.ambientguardian.node": {
      "versionCode": 2000,
      "versionName": "0.2.0",
      "file": "GuardianNode-0.2.0.apk",
      "sha256": "REPLACE",
      "size": 1234567,
      "minSdk": 24
    },
    "com.qayshp.ambientguardian.updater": {
      "versionCode": 2000,
      "versionName": "0.2.0",
      "file": "GuardianUpdater-0.2.0.apk",
      "sha256": "REPLACE",
      "size": 123456,
      "minSdk": 24
    }
  }
}
```

Rules:

- The updater updates only a package that is already installed.
- It compares `versionCode` with the installed value. It requires a higher value.
- It checks the package name, the file size and the SHA-256.
- It checks the APK signer certificate against the pinned digest.
- It ignores unknown fields.
- It rejects a `schema` value it does not know.
- It does not follow redirects to another host.
- It limits the download to the declared size plus a small margin.

The manifest is not signed. The APK signature is the gate. TLS pinning protects the manifest in transit. A forged manifest can cause a failed install or a false prompt. It cannot install code signed by another key. A signed manifest is possible later. It is not needed for this threat model.

### 4.6 Rollback build

Android does not install a lower `versionCode`. To roll back an app:

1. Check out the previous tag.
2. Build it with a `versionCode` higher than the current one. Use a `workflow_dispatch` input `source_tag`, `tag` and `version_code`.
3. Sign it with the same key.
4. Publish it as a normal release, for example `v0.2.2`, with release notes that say "rollback to the 0.2.0 code".
5. Let the updater offer it. The user installs it.

Uninstall and re-pair is the fallback. It loses the token, the direct certificate and the room assignment.

## 5. GitHub workflow

Trigger:

- `push` on tags `v*`.
- `workflow_dispatch` with `tag` and optional `version_code` for a rollback build.

Permissions:

- Build job: `contents: read`.
- Sign job: `contents: write` for the release.
- No `id-token` unless attestations are used.

Build job steps:

1. Check out the tag with `persist-credentials: false`.
2. Set up JDK 17 and Android SDK 35.
3. Build unsigned release APKs with the version properties.
4. Run unit tests and lint.
5. Verify the expected package names and `minSdk` values.
6. Write `build-info.json` with tag, commit, version and SHA-256.
7. Upload the artifact.

Sign job steps:

1. Run on `ubuntu-latest`.
2. Set `environment: release`. The job waits for the required reviewer.
3. Download the artifact.
4. Verify the SHA-256 and the tag.
5. Decode the keystore. Sign and verify.
6. Write `update.json` and `SHA256SUMS`.
7. Create the release and upload the signed files with `gh release create`.
8. Delete the keystore in an `always()` step.

The hub is not a workflow runner. It runs `guardian-sync` (section 6.6).

Concurrency: one sign job at a time. Use `concurrency: group: release, cancel-in-progress: false`.

Approval:

- The repository is public. On GitHub Free, environments, environment secrets, required reviewers and prevent self-review work on public repositories. They do not work on private repositories on Free.
- In Settings > Environments, create `release`. Add a required reviewer and turn on prevent self-review.
- Limit deployment branches and tags to `v*`. A branch or a pull request cannot sign.
- Do not deploy every green build. A release is a decision.
- If the settings page does not offer required reviewers, do not put the key in GitHub. Sign on an offline machine and upload the files by hand.
- Do not rely on a manual second dispatch. The environment approval is the gate. The hub sync is automatic after the release.

Failure handling:

- Build fails: no artifact, no release.
- Sign fails: no release, no stage.
- Stage fails: the previous update directory stays.
- Hub health fails: restore the previous release and report failure.
- Release upload fails: retry the sign job. Do not mark the release complete until the assets are present.
- Hub sync fails: the old hub release keeps running. The timer retries. No partial deploy.

Supply chain:

- Protect the tag and the default branch where the plan allows.
- Require review for changes to `.github/workflows/`.
- A pull request from a fork cannot read an environment secret. It can run the build job only, which has no secret and `contents: read`.
- The environment is limited to `v*` tags. A branch cannot sign.
- The sign job reads the key only after the approval. Read the workflow diff before you approve.
- Prefer a reusable sign workflow on the protected default branch. The tag job passes only the tag and the artifact.
- The build job has no access to the release key.
- Do not add a self-hosted runner. The repository is public.

## 6. Hub computer

### 6.1 Hardware and OS

- Small x86_64 mini PC. Wired Ethernet. 8 GB RAM or more. 128 GB SSD or more.
- Linux with systemd. Debian or Ubuntu LTS.
- BIOS: restore power after a power loss. Auto-start.
- DHCP reservation for the LAN address.
- UPS optional but useful.
- The current Windows laptop is not the target. It sleeps, moves and needs a different service manager. Windows is a fallback only.

### 6.2 Users and directories

```
guardian          # runs the hub and update server
guardian-deploy   # runs the sync timer and the deploy script
```

```
/srv/ambientguardian/releases/hub/<tag>/   # hub code and a per-release venv
/srv/ambientguardian/app -> releases/hub/<tag>
/srv/ambientguardian/updates/stable/       # update.json, signed APKs
/srv/ambientguardian/updates/previous/     # last good set
/srv/ambientguardian/staging/              # downloaded release files, cleared after a deploy
/etc/ambientguardian/nodes.json            # source config
/etc/ambientguardian/settings.json         # device names, rooms and pilot inclusion
/etc/ambientguardian/tls/                  # update server certificate and key
/var/lib/ambientguardian/history.sqlite3   # archive
```

Do not put settings, keys, certificates or the archive under the Git worktree.

Use a per-release virtual environment. A dependency change must not break the running old release. The cost is disk space. The benefit is a clean rollback.

### 6.3 Services

`guardian-dashboard.service`:

This service runs `hub.dashboard`. The terminal client is `hub.guardianhub`; it is not the service.

- Runs `python -m hub.dashboard --config /etc/ambientguardian/nodes.json --settings /etc/ambientguardian/settings.json --viewer-token-file /etc/ambientguardian/viewer-key --history /var/lib/ambientguardian/history.sqlite3`.
- Binds the dashboard to `127.0.0.1:8765`. Keep it on localhost. The passkey setup uses `rp_id=localhost`; a new hostname would invalidate passkeys.
- Restarts on failure.
- Runs as `guardian`.
- Reads the version from a file written by the deploy script, or from an environment variable.

`guardian-updates.service`:

- Runs a small static HTTPS server.
- Binds the LAN address on port 18780. Or binds the Tailscale address if used.
- Serves only `/srv/ambientguardian/updates/stable/`.
- Disables directory listing.
- Uses a self-signed certificate with a 10-year validity. GuardianUpdater pins the certificate SHA-256.
- Keeps the TLS private key mode 600, owned by `guardian`.
- Runs as `guardian`.
- Does not expose the dashboard.

`guardian-sync.service` and `guardian-sync.timer`:

- Run as `guardian-deploy`.
- The timer starts the service 5 minutes after boot and every 15 minutes after that. Set `Persistent=true`.
- The service runs one sync script. The script asks the GitHub API for the newest published release.
- It downloads the asset files and the tag source archive over public HTTPS. It needs no GitHub token.
- It checks the tag, the SHA-256 values and the signer digest before it stages anything.
- It refuses a release older than the running one.
- It calls the deploy script when the release is new and valid.
- It records the last result in `/var/lib/ambientguardian/sync.json` for the operator.
- It has no listening port.

Firewall:

- Allow 18780 from the LAN or Tailscale only.
- Do not allow 8765 from the LAN.
- Allow SSH from the admin VLAN or Tailscale only.
- Allow outbound HTTPS from the sync service to `api.github.com`, `github.com` and the release asset host.
- No inbound port for GitHub. No runner.

### 6.4 Health endpoint

`GET /healthz` on loopback returns JSON:

```json
{"status":"ok","version":"0.2.0","commit":"abc1234","uptime_s":123,"sources":3,"last_poll_age_s":1.2,"model":"nanodet","archive":"open"}
```

Do not include addresses, room names or tokens. The dashboard footer shows the version and commit. The endpoint must return a non-200 status when the model is not loaded, the archive cannot be opened, or the newest poll is older than three sampling intervals. A process that starts but cannot poll is not healthy. The deploy script uses this result. A separate heartbeat is still needed to report a dead hub. This proposal does not add one.

### 6.5 Deploy script

Steps:

1. Check the tag and the current release.
2. Back up the archive to a private path outside the checkout. Use the SQLite backup API or the `sqlite3` CLI.
3. Stop `guardian-dashboard.service`.
4. Download the tag source archive from the public repository. Copy only tracked files to `/srv/ambientguardian/releases/hub/<tag>/`. Exclude `.git`, `.private`, `runs` and local data.
5. Create the per-release venv and install the pinned requirements.
6. Switch the `/srv/ambientguardian/app` symlink.
7. Start `guardian-dashboard.service`.
8. Poll `/healthz` for up to 30 seconds.
9. If healthy, record the release and keep the last two.
10. If not healthy, switch the symlink back, start, and check again.
11. Report the result to the workflow.

The update server is not restarted for a hub code deploy. It serves the staged APKs. A release that changes the archive schema needs a migration and a backup. Do not deploy it unattended.

### 6.6 Why the hub syncs instead of running a runner

- The repository is public. GitHub does not recommend self-hosted runners on public repositories. Anyone who can get a workflow onto the runner can run code there. That code can read the key and the household network.
- The hub needs no inbound connection, no runner and no GitHub credential.
- The hub pulls public files over HTTPS. The release is public, so it needs no token.
- The signature check is the trust gate. The hub verifies the checksums and the signer digest before it stages a file.

Sync hardening:

- Dedicated `guardian-deploy` user.
- The script reads only the release assets and the tag archive.
- It checks the tag, the checksums and the signer digest before staging.
- It rejects a release that is older than the running one.
- A narrow sudoers rule for the symlink switch and the service restart. No full sudo.
- The timer retries. A failed sync leaves the running release in place.
- Keep the last two releases for rollback.

## 7. Frame transport without recurring ADB

This section removes the ADB forward from the monitoring path. Today, the developer flow uses `adb forward` or an SSH forward to reach the device loopback endpoint. That forward does not survive a reboot. The direct path does.

### 7.1 What exists today

- `DirectLink` creates a TLS 1.2 listener on a selected private Wi-Fi address and port 18778.
- It creates an AndroidKeyStore RSA key and a self-signed certificate with a 2-year validity.
- It writes the public certificate to the app's private `node-public.der`.
- `FrameSource` accepts that listener and an allowed peer address. It rejects other peers.
- `CaptureService` reads `wifi_bind` and `wifi_allow` extras.
- The standalone GuardianNode settings screen can set those extras.
- GuardianClock excludes `SettingsActivity`. It cannot enable direct mode today.
- The Python hub uses `HTTPSConnection` with the system trust store. It cannot pin the self-signed device certificate today.

### 7.2 Target design

Device side:

- GuardianClock gets a small network setup screen. It lists the current private Wi-Fi IPv4 addresses. The operator selects one and enters the hub's Wi-Fi IPv4 address.
- It stores the values in the app's private settings.
- Start passes `wifi_bind` and `wifi_allow` to the capture service.
- The service starts the `DirectLink` listener and the `FrameSource` with the allowed peer.
- The setup screen ensures the token and certificate exist. It shows their SHA-256 values. It can write a pairing file to the app's external files directory for a one-time USB copy. The token is a secret. Delete the export file after the hub imports it.
- The certificate validity becomes 10 years. A 2-year certificate would force a re-pair during the pilot.

Hub side:

- Each source config gets a `ca_file` that holds the device certificate.
- The hub creates one `ssl.SSLContext` per source:
  - `PROTOCOL_TLS_CLIENT`.
  - `check_hostname = False`, because the address is not in the certificate.
  - `verify_mode = CERT_REQUIRED`.
  - `load_verify_locations(cafile=device_cert)`.
- `HTTPSConnection` receives that context.
- The source URL is `https://<device-ip>:18778/v1/frame`.
- The bearer token comes from an environment variable named in the config.
- The hub treats the pinned certificate as the device identity. The IP is only the current address.
- A local Python test accepted a self-signed `CA:FALSE` certificate as the trust anchor with `CERT_REQUIRED`. If a target OpenSSL build rejects it, complete the handshake with `CERT_NONE` and compare `connection.sock.getpeercert(binary_form=True)` with the stored DER before sending the token. Do not send the token before the comparison.
- Measure the TLS handshake and frame request time on each device. The dashboard currently passes its 2-second sampling interval as the request timeout. The terminal client defaults to 3 seconds. Make the per-source timeout configurable and set it from the measured value.

The current config loader returns a 3-tuple `(alias, url, token)`. `Camera` has no `ca_file`, and `pull` uses the default trust store. The M2 contract is:

- Add a `Source` value with `id`, `url`, `token` and optional `ca_file`.
- `hub/guardianhub.py:read_config` returns `Source` values.
- `hub/dashboard.py:Dashboard.sample` constructs `Camera` from the `Source` fields.
- `hub/core.py:Camera` accepts the `ca_file`, builds the pinned context and stores the pinned DER.
- `hub/core.py:pull` uses `HTTPSConnection(..., context=ctx)`.
- An HTTPS source without `ca_file` is rejected. A loopback HTTP source has no `ca_file`.
- The token is sent only after TLS verification. With the DER fallback, compare the peer certificate before `request`.

This is the contract for M2. This proposal does not change code.

Config example:

```json
{"sources":[
  {"id":"clock-a","url":"https://192.168.x.y:18778/v1/frame",
   "token_env":"AG_CLOCK_A_TOKEN","ca_file":"/etc/ambientguardian/devices/clock-a.pem"}
]}
```

Do not put real addresses or tokens in Git. The example uses placeholders.

### 7.3 Pairing

For the pilot, use a one-time copy of the device certificate and token. The setup screen exports a pairing file to the app's external files directory. The operator copies that file over USB or reads the values on screen. This is the only cable use after the first install. Delete the export file after the hub imports it.

Hub-side import:

1. Save the device certificate as `/etc/ambientguardian/devices/<id>.pem`.
2. Add `AG_<ID>_TOKEN=...` to `/etc/ambientguardian/tokens.env`, mode 600, owned by `guardian`.
3. Add the source to `nodes.json` with `ca_file` and `token_env`.
4. Add `EnvironmentFile=-/etc/ambientguardian/tokens.env` to `guardian-dashboard.service`.
5. Restart the service and check the source state.
6. Delete the pairing file from the device.

Future work, not in M2: on-screen pairing.

1. The device shows a 6-digit code and its certificate fingerprint.
2. The hub's setup page accepts the code and the device address.
3. The device and hub exchange certificates over a short-lived TLS connection.
4. The hub pins the device certificate. The device stores the hub address and token.

On-screen pairing is a later improvement. The roadmap requires no recurring ADB, not zero ADB at first setup.

### 7.4 Address stability

The direct link is address-based. The device allows only the hub's address. The hub polls the device's address.

- Give the hub and each device a DHCP reservation.
- If the router cannot reserve, set a static address outside the DHCP pool on each device.
- Do not use a guest Wi-Fi with client isolation.
- The direct link is LAN-only. It does not traverse Tailscale. Remote viewing uses the hub dashboard through SSH or Tailscale.
- Record the addresses outside Git.

A changed address is a pairing update, not a re-install. Change the device's `wifi_allow` and the hub's source URL.

### 7.5 Certificate lifetime and recovery

- The device certificate is valid for 10 years after the M2 change.
- The hub update certificate is valid for 10 years.
- The release signing key is valid for 25 years.
- The device certificate and token are regenerated when the app data is cleared or the app is uninstalled. The hub must then re-pair that device.
- The hub update certificate is backed up with its key. If it is lost, generate a new one and re-pin each device.
- Record the expiry dates outside Git. Add a calendar reminder before each expiry.

### 7.6 What the direct path does not protect

- A compromised device can send false frames. The hub trusts the paired device.
- A compromised hub can read all frames. The hub is trusted for inference.
- A stolen device can be used on the LAN until its token is revoked. Revoke the token on the hub and re-pair.
- A LAN attacker can block traffic. TLS does not prevent denial of service.

## 8. Device updates

### 8.1 Apps

- `GuardianClock`: the clock and camera. It is the deployed app on all three devices.
- `GuardianUpdater`: the small update client. It has no camera. It can update GuardianClock, GuardianNode and itself.
- `GuardianNode`: optional. Use it only for diagnostics. The clock embeds the same capture service.
- `M0 test`: debug only. It answers the M0 install and boot questions. It has no camera and no network. Do not deploy it to households.
- `GuardianHub Lab`: developer only. Do not deploy it to households.

### 8.2 First install

- Install GuardianClock and GuardianUpdater with ADB once per device. This is the only planned ADB install on the Fires. The Portal may need ADB per release if its in-app install test fails.
- Alternatively, install them from the hub download page in Silk on a Fire.
- On the Portal, use ADB. The Portal has no app store.
- Pair the device with the hub for frames. Set the direct listener and the hub source entry.
- Set the updater's hub address, port, certificate pin and channel. A setup screen shows the values.
- Allow "Install unknown apps" for GuardianUpdater on each Fire. The updater opens the exact setting.
- On the Portal, run the M0 test. If in-app install works, allow it. If not, do not promise Portal updates.

### 8.3 Update check

- On boot and once a day, GuardianUpdater fetches `https://<hub>:18780/stable/update.json`.
- The updater registers its own boot hook: a persisted `JobScheduler` job or a `RECEIVE_BOOT_COMPLETED` receiver that schedules the check. The clock's boot receiver is separate.
- It uses a pinned certificate. It rejects a wrong pin. It reuses the pinned-client pattern from `DirectLink.open`.
- It compares the installed `versionCode` for GuardianClock, GuardianNode and GuardianUpdater.
- If a newer version exists, it downloads the APK to app cache.
- It verifies the size, SHA-256 and signer certificate.
- It shows a notification: "Update 0.2.1 is ready."
- The operator opens the updater and taps "Install".
- The updater starts a `PackageInstaller` session with the default user-action flow.
- To update itself, the updater starts the same session for its own package. Android stops the old process during install. The new version starts.
- The updater screen shows the package name and version. The system installer shows the app and its permissions. The operator taps "Install".
- The updater receives the result. It deletes the temporary file after success.
- GuardianClock receives `MY_PACKAGE_REPLACED` and restarts capture if auto-resume is on.

The updater does not install while the device is in use without a prompt. It does not use a silent session. It does not use device owner.

If the updater cannot replace itself, use the hub download page in Silk or a one-time ADB install.

### 8.4 Verification before install

- Package name must match.
- `versionCode` must be higher than the installed value.
- The file size must match the manifest and be below a fixed limit.
- The SHA-256 must match.
- The signer certificate SHA-256 must match the pinned digest.
- `minSdk` must be at or below the device API.
- Read `PackageInfo` from the downloaded APK. Compare its package name, `versionCode`, `minSdk` and signer with the manifest and the installed package. Reject a mismatch.
- Reject a `file` value with an absolute path, a path separator or `..`.
- If any check fails, stop and show the reason. Do not start the installer.

On API 28 and later, read the signing certificate from `PackageInfo.signingInfo.apkContentsSigners`. On API 24 to 27, use `PackageInfo.signatures`. The target devices are API 28 and 29, but the updater keeps the fallback for the declared `minSdk`.

The system installer repeats the signature check. This is the final gate.

### 8.5 Boot recovery

- Add `RECEIVE_BOOT_COMPLETED`.
- Add a receiver for `BOOT_COMPLETED` and `MY_PACKAGE_REPLACED`.
- Add a stored setting: "Resume monitoring after restart". Default off.
- Clear the setting on Stop. A deliberate stop must stay stopped after a reboot.
- If the setting is on, start the capture foreground service with the stored direct-link settings.
- Do not start the camera without the existing consent and permission. The service still needs the camera grant. If the grant is missing, show a notification and keep the clock.
- If GuardianClock is the default home, the clock appears after boot. If not, the launcher appears. Capture still runs.
- A locked screen needs one unlock. Record this limit. Do not claim a fully unattended boot on a locked device.
- Test after a normal reboot, a power loss and an app update.

### 8.6 Portal

- Meta supports ADB sideloading. The Portal has no Google Play.
- In-app install is not documented. Test it in M0.
- If it works, use the same updater. The Portal may still need a one-time ADB install of the updater.
- If it fails, keep the Portal on the current build. Update it by ADB during a maintenance window, or leave it fixed for the pilot.
- Do not use `adb tcpip` as a permanent path. It does not survive a restart on the Fires, and it is not a deployment method.

### 8.7 Fire

- Fire OS 7 supports per-app "Install unknown apps".
- The updater opens the setting with `Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES`.
- If the setting is missing, show the path: Settings > Apps & Notifications > Special App Access > Install Unknown Apps > GuardianUpdater > Allow from this source. The exact path varies.
- Silk fallback: the hub serves a simple download page on the LAN. The operator opens it in Silk, downloads the APK and installs it. This is a manual fallback, not the main path.
- Silk shows a certificate warning for the self-signed update server. Accept it only on the private LAN, or serve the download page over plain HTTP and rely on the APK signature.
- Do not rely on USB debugging after a restart. The goal is no cable.

## 9. Security model

### 9.1 Trust boundaries

- GitHub: source, build, workflow, release pages and the release key in an environment secret. Public repository. Protect the tag and the default branch. Use 2FA.
- Hub: release staging, update server, direct frame connections and archive. Trusted. Physical access matters. The hub holds no release key.
- LAN: transport. Two pinned TLS links. No public endpoint.
- Devices: app sandbox, pinned signer, pinned hub certificate, pinned device certificate on the hub side.
- Release key: the root of trust for app code. It lives in the GitHub `release` environment. An offline copy is for recovery only.

### 9.2 Threats and controls

| Threat | Control |
| --- | --- |
| Malicious APK on the LAN | APK signer pin. The installer rejects a wrong key. |
| Forged update manifest | TLS pin. The APK signer is the final gate. A forged manifest can cause a failed install, not code execution. |
| Replay of an old APK | Require a higher `versionCode`. Android also blocks a downgrade. |
| Unknown device on the frame port | The hub pins the device TLS server certificate. The device allows only the hub address. Every request needs the bearer token. |
| Wrong device certificate | The hub trusts only the configured `ca_file`. A different certificate fails the TLS check. |
| Stolen device | The app data is private. The token is per install. Revoke the token on the hub and re-pair. |
| Stolen hub | The key and archive are exposed. Use disk encryption, a locked room and offline backups. |
| Compromised GitHub repository | An attacker can change the build. Tag and branch protection, required reviews and 2FA reduce this. The key is in a protected environment, so a changed build cannot sign without approval. |
| Compromised GitHub account | The attacker can sign code if the environment approves it. Tag and branch protection, required reviewers, prevent self-review, 2FA and a `v*`-only environment reduce this. |
| Changed release workflow | The reviewer sees the diff. The environment allows only tags. The build job has no secret. |
| Public release files | Anyone can download an APK. Only a build signed with the release key installs as an update. Do not put household data in a release. |
| Sync timer stops | The hub keeps the running release. Check the timer. Run the sync by hand. |
| Wrong certificate pin after a hub rebuild | Updates stop. Re-pin with the setup screen. Keep the certificate and key backup. |
| Denial of service on the hub | Monitoring stops. A separate heartbeat is needed. This proposal does not add one. |

### 9.3 Secrets

- The keystore and passwords live in the GitHub `release` environment. Offline backups exist.
- The hub holds no release key and no GitHub token.
- The viewer key and device tokens stay outside Git.
- The TLS private keys stay on the hub and devices.
- Logs must not contain tokens, keystores, passwords or private addresses.
- A certificate SHA-256 is not a secret.

## 10. Failure modes and recovery

| Symptom | Likely cause | Action |
| --- | --- | --- |
| No frames after reboot | Wi-Fi, auto-resume off, address change, certificate expiry or a failed listener bind | Check the clock notification. Check the Wi-Fi address. Check the setting. Check the hub source state. |
| No update offered | Hub URL, TLS pin, network or no newer version | Open GuardianUpdater. Check the last error. Check the hub URL and certificate. Check `update.json`. |
| "Wrong signer" | APK signed with another key, or the pin is wrong | Do not install. Check the signer digest. Rebuild with the release key. |
| "Downgrade blocked" | `versionCode` is not higher | Build a rollback with a higher code. |
| Installer does not open | "Install unknown apps" is off, or the Portal blocks it | Open the setting. On the Portal, use the manual path. |
| Install fails | Corrupt download, wrong package, storage full | Check the SHA-256. Free space. Retry. |
| Capture does not resume after update | Auto-resume is off, camera grant is missing, or the receiver failed | Open GuardianClock and press Start. Check the setting. Check the log. |
| Capture does not resume after reboot | Auto-resume is off, the device is locked, or Fire blocked the start | Unlock. Press Start. Record the result. |
| Hub dashboard is down | Service failed, port conflict or bad release | Check `systemctl status guardian-dashboard`. Check `/healthz`. Run the rollback. |
| Hub update failed | Build, dependency or health check | The script restores the previous release. Check the workflow log. |
| Hub or device address changed | DHCP lease | Set a reservation. Update the device `wifi_allow` and the hub source URL. |
| Update server certificate expired | Cert lifetime | Renew, restart, re-pin the devices. |
| Device certificate expired | 2-year lifetime before M2 | Re-pair with a new certificate after the 10-year change. |
| Disk full | Archive or releases | Check free space. Retention. Remove old releases. |
| Sync timer failed | Hub off, network or timer error | Check `systemctl status guardian-sync.timer`. Check `sync.json`. Run `systemctl start guardian-sync.service`. |
| Power loss | No BIOS restore or service not enabled | Enable BIOS restore. Enable services. Test. |

## 11. Operator runbook

### 11.1 One-time setup

1. Connect the device by USB. Use the explicit serial in a local variable.
2. Install GuardianClock and GuardianUpdater.
3. Pair the device with the hub for frames. Set the direct listener and the hub source entry.
4. Set the updater's hub URL, port and certificate pin.
5. Allow "Install unknown apps" for GuardianUpdater.
6. Stop monitoring and remove the USB cable.
7. Reboot the device. Confirm fresh frames reach the hub with no ADB.
8. Record the versions, the certificate digests and the expiry dates outside Git.

### 11.2 Normal release

1. Agree a maintenance window. Stop monitoring on each device. Confirm the clock is visible.
2. Create and push the tag:
   ```sh
   git tag v0.2.1
   git push origin v0.2.1
   ```
3. Wait for the build job. Check the artifact and `build-info.json`.
4. Approve the sign job in the `release` environment.
5. Check the release page. Confirm the three APKs, `SHA256SUMS` and `update.json`.
6. Wait for `guardian-sync.timer`, or run `sudo systemctl start guardian-sync.service` on the hub.
7. Check `/healthz` and the dashboard version. Check the archive is present.
8. On each Fire, open GuardianUpdater. Tap "Check now" if needed.
9. Tap "Install". Confirm the app in the system installer. Check the version in the updater.
10. Open GuardianClock. Confirm the clock and, if agreed, start monitoring.
11. Record the result: tag, device, version, time, gaps, errors. Keep private data out of Git.
12. If a device fails, stop the rollout. Keep the previous version on the other devices.

### 11.3 Migration from debug builds

The first signed release is a migration.

1. Confirm the signed APK and the release key.
2. Stop monitoring on all devices.
3. Record the hub settings and room assignments. The room assignment is by source ID and stays on the hub.
4. Uninstall the debug GuardianClock and GuardianNode on each device. This removes the token, the direct certificate and the app settings.
5. Install the signed GuardianClock and GuardianUpdater.
6. Pair each device again. Update the hub's token environment and device certificate file.
7. Set the direct link and the updater configuration.
8. Run D6 and D7. Later signed releases keep the token and the direct pairing.

Do not use a debug-signed build as a release key. The debug key is not secret. A debug key would let anyone sign an update.

### 11.4 Hub rollback

1. Run the rollback script on the hub as `guardian-deploy`. It needs no GitHub access.
2. Select the previous tag.
3. The script stops the hub, switches the symlink, starts the hub and checks health.
4. Confirm `/healthz` and the dashboard.
5. Record the reason.

### 11.5 App rollback

1. Check out the previous tag.
2. Build with a `versionCode` higher than the current one.
3. Sign with the release key.
4. Publish and stage.
5. Update the device. The token and direct pairing remain.
6. If the install fails, uninstall and reinstall. Re-pair the device. This is the last resort.

### 11.6 Re-pair after uninstall

1. Install the app.
2. Start the direct listener and read the new certificate and token.
3. Update the hub source config and token environment.
4. Confirm fresh frames.
5. Update the updater only if the hub certificate changed.

## 12. Test procedures

### D1 Tag build

- Push the tag.
- Check the workflow run.
- Download the artifact.
- Run `sha256sum -c SHA256SUMS`.
- Open the release page. Check the three APKs and the manifest.

### D2 Signer

- Run `apksigner verify --print-certs GuardianClock-0.2.0.apk`.
- Compare the SHA-256 with the pinned digest.
- Repeat for GuardianNode and GuardianUpdater.

### D3 Version

- Run `aapt2 dump badging` or open the updater screen.
- Check `versionName` and `versionCode`.

### D4 Hub deploy

- Approve the sign job.
- Wait for the release and the hub sync, or start `guardian-sync.service`.
- Run `curl --fail http://127.0.0.1:8765/healthz`.
- Open the dashboard through the SSH tunnel.
- Check the version, the health fields and the pre-deploy backup. Confirm prior events remain.

### D5 Hub rollback

- Use a test release with a health check that fails. For example, set a test flag that makes `/healthz` return 500 for 60 seconds.
- Confirm the script restores the previous release.
- Remove the test flag.

### D6 Direct frame path

- Clear all ADB forwards and reverses before the run.
- Enable auto-resume. Start a 30-minute run on all three devices.
- Reboot one Fire in the middle.
- Confirm fresh frames arrive from each device over the direct link.
- Confirm `adb forward --list` stays empty.
- Confirm the rebooted Fire recovers without ADB.
- Serve a wrong device certificate and a wrong token.
- Confirm both are rejected with a clear error.

### D7 Fire update

- Start on `v0.2.0`.
- Deploy `v0.2.1`.
- Open GuardianUpdater. Tap "Install" for GuardianUpdater first, then for GuardianClock.
- Confirm the token and room assignment. Confirm capture resumes.

### D8 Wrong signer

- Serve a debug-signed APK with a valid `update.json` on a test channel.
- Try to update.
- Confirm the updater stops before the installer.

### D9 Lower version

- Serve an APK with a `versionCode` lower than the installed value.
- Try to update.
- Confirm the updater stops.

### D10 Reboot

- Enable auto-resume. Reboot an unlocked Fire.
- Wait for the hub to show fresh frames over the direct link.
- Do not use ADB.
- Confirm the clock is visible or one Home press away.

### D11 Offline

- Block internet egress at the router.
- Keep the LAN and hub up.
- Run a short check.
- Confirm the clock, direct frames and updater check work.

### D12 Portal

- Install the M0 test app (`android/m0test/`) by ADB.
- Use its `PackageInstaller` session to install a newer version.
- Record the result.
- If blocked, record the manual path.

### D13 Rollback drill

- Rebuild the previous tag with a higher `versionCode`.
- Publish and install.
- Confirm the token survives.

### D14 Debug migration

- Uninstall the debug build on one device.
- Install the signed build. Pair again.
- Update to the next signed release.
- Confirm the later update keeps the token and the direct pairing.

## 13. Open questions

The roadmap owns the decisions. The deployment-specific questions are:

1. Does the `release` environment show required reviewers in Settings > Environments? It does on GitHub Free for a public repository. If it does not, sign offline and upload by hand.
2. Is a DHCP reservation possible? If not, use static addresses outside the pool.
3. Should the updater check daily or only on demand? Daily is proposed.
4. Is a one-time USB pairing acceptable for the pilot? Proposed yes.
5. What is the sync interval? 15 minutes is proposed.

## 14. What stays manual

- The first install on each device.
- Pairing and the first "Install unknown apps" grant.
- One install tap per Fire per release.
- The Portal install if in-app install is blocked.
- The release approval.
- Running the hub sync by hand if the timer fails.
- Starting and stopping monitoring.
- Key backup and restore.
- A locked screen unlock after reboot.

## 15. Limits

- No self-report of a dead hub.
- No signed manifest. The APK signature is the gate.
- The release files are public. Anyone can download and inspect an APK. They cannot install it as an update without the release key.
- The release key lives in a GitHub environment secret. A GitHub account compromise is part of the key risk.
- No support for a Fire OS change that blocks sideloading.
- No support for a lost release key without uninstall and re-pair.
- If the updater cannot update itself, a one-time ADB install is needed.
- The direct frame path is LAN-only. It does not traverse Tailscale.
- The hub is a single point of failure. A dead hub stops inference and the dashboard.
- A locked device needs one unlock after a reboot.
