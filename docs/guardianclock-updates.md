# Updating GuardianClock without a developer computer

**Release design notes for the two Fire 7 tablets and Portal Go.** Start with the [deployment plan](deployment-proposal.md) for the selected design, network policy, rollout order and acceptance tests. This document provides the [release contract](#release-contract) and [Obtainium configuration](#enrollment-and-the-update-experience). No release channel or device changes are enabled by this document.

## Decision

Publish one signed **GuardianClock Home** APK from a reviewed GitHub commit. Install an existing updater, [Obtainium](https://github.com/ImranR98/Obtainium), once on each device. Have it find public releases and offer the update locally. The release owner can approve publishing from a phone. A caregiver then visits each clock, taps **Update**, confirms Android’s installer and reopens the clock. No developer computer is needed for this proposed update flow. A computer hosting the household dashboard still needs to run. The clocks need no GitHub credentials. CI needs no access to the home network.

Start with a manual **Check for updates**. Offer periodic checks only by opt-in after measuring their effect on the clocks. Allow deferral indefinitely. Keep a separate path for homes without internet. An authorized person can carry the same verified APK on a phone and transfer it locally using an already approved file handler. Test that handler on each device before relying on it.

| Goal | Planned behavior |
| --- | --- |
| Install a GitHub build without ADB after setup | On-device download and user-confirmed installation, independent of the hub. |
| Install with nobody in the room | Outside this first version. Test managed-device capabilities separately only if the owner wants unattended installation. |
| Restart monitoring without ADB | A separate pairing and transport change below. It must work before moving a live source to the release build. |
| Choose a hub independently of APK updates | Compare a reused computer and Portal under the [same workload](deployment-proposal.md#capacity-experiment). One household timeline remains authoritative. |

Begin with the [M0 installer lab](../android/m0test/README.md). Test browser downloads separately if a browser is available. Obtainium adds release selection and an expected signing certificate without giving a camera app installer privileges. If either OEM blocks the installer or the updater cannot run reliably, keep the current clock in service. A custom installer would face the same Android policy. Only build one if we need a dedicated caregiver interface or stricter release selection after proving the install path.

<a id="preferred-deployment-on-android"></a>

## Android update scope

Each Android device obtains its own update. Local operation should survive an internet outage. Update one Fire at a time and the Portal last when versions can communicate. A Portal update interrupts every room only if the Portal is the hub. A computer host has a [separate release path](deployment-proposal.md#conditional-alternatives). Follow the [maintenance and recovery plan](deployment-proposal.md#roll-out-and-recover).

### Deciding whether the Portal can carry the workload

The [one-minute results](benchmarks.md#live-capture-and-person-detection-at-a-two-second-cadence) were separate tests. Follow the [combined trial](deployment-proposal.md#combined-trial) and [history migration checks](deployment-proposal.md#moving-history-without-losing-events) before any change of host.

## Why the current builds need a transition

- The [Android job](../.github/workflows/android.yml) produces five-day debug artifacts and exercises an API 35 emulator. The [clock module](../android/clock/build.gradle) embeds the node service, targets API 35 and supports API 28. Its non-debuggable **GuardianClock Home** release variant builds with package `com.qayshp.ambientguardian.clock.home`, a distinct label and icon, and `homeVersionCode`/`homeVersionName` inputs that default to 1 and 0.1.0. The debug clock keeps package `com.qayshp.ambientguardian.clock` and version 1/0.1. The existing [lab prerelease](https://github.com/qayshp/AmbientGuardian/releases/tag/v0.1.0-lab) supplies separate Node and Lab APKs. Neither is an update for the clock.
- None of the four app modules declares a signing config. The Home release build is always unsigned; a separate helper outside Gradle can validate a dedicated Home key and sign an approved unsigned APK, see [Home signing key](#home-signing-key). No Home signing key is stored in the repository; no release workflow or published Home release exists yet. Lab, Node and the debug Clock fix `versionCode` 1 and `versionName` 0.1; M0 accepts `-Pm0VersionCode` and `-Pm0VersionName`, and only M0 disables its release build type. Android CI builds only debug APKs with a debug key. It checks that the two M0 APKs from one job share a signer, not that a later job or local build uses the same certificate.
- Home uses the same `:clock` code as the debug prototype, so it inherits the experimental opt-in recovery controls. The proposed first Home release plans manual Start on first install, upgrade and reboot. Decide whether to remove or validate those controls before household use; see [clock recovery](deployment-proposal.md#clock-recovery).
- The [Fire tablets](hardware.md) run API 28 with 32-bit app support. Portal runs API 29 and supports arm64. Android compares [signing certificates](https://developer.android.com/studio/publish/app-signing) on update and enforces [version ordering](https://developer.android.com/studio/publish/versioning). A signed debug APK does not establish a shared, durable production signer. Check the installed package, certificate and version privately on each device during enrollment.
- An ordinary installer must be a [trusted install source](https://developer.android.com/reference/android/content/pm/PackageManager#canRequestPackageInstalls()). Plan for [system confirmation](https://developer.android.com/reference/android/content/pm/PackageInstaller). The newer [user-action opt-out](https://developer.android.com/reference/android/content/pm/PackageInstaller.SessionParams#setRequireUserAction(int)) begins at API 31 and has additional conditions. Targeting API 35 cannot add that facility to API 28 or 29. Existing Portal launcher or admin privileges do not establish device ownership or silent installation rights for another app.
- The [pilot](two-room-pilot.md#pair-two-physical-sources) reads a token with debug-only `run-as` and forwards loopback port 18774 on startup. A non-debuggable build breaks that bootstrap even with a matching signer. Keep the old pilot working while testing the new path with fixtures.

## Release contract

1. **Build without secrets.** Leave PR checks read-only. Manually dispatch a workflow restricted to protected `main`. Build exactly its reviewed commit SHA. Reject other refs and arbitrary source overrides. Run the Android tests, lint, host protocol tests and an upgrade test on API 28 and 29 for that exact commit. Assemble a non-debuggable home variant of `:clock`. Use a single APK for both architectures. If native dependencies appear, verify both `armeabi-v7a` and `arm64-v8a`. Exclude test instrumentation, standalone Node and Lab.
2. **Give Home a durable identity.** Default to `com.qayshp.ambientguardian.clock.home` with a distinct label and icon. Home is an ordinary launcher entry and leaves the default launcher untouched. Keep debug GuardianClock and Day Clock installed. This avoids deleting app data or promoting a debug key. Home receives its own permissions, pairing and settings. Only consider an in-place cutover if a trusted production key already matches. Never uninstall to fix a signer mismatch.
3. **Order releases.** Store an increasing positive `versionCode` in the reviewed commit. Set `versionName` to a three-part version, tag `v1.2.3`, release title `GuardianClock Home 1.2.3`, file `GuardianClock-Home.apk` (example). Serialize releases. Reject reused tags, version names or codes and values lower than any prior Home build, including field trials. Record the minimum compatible hub protocol. Keep the current protocol through the transition so a mixed fleet works.
4. **Sign only the reviewed artifact.** A separate [protected environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) requires approval of the SHA, artifact digest and version. For a single maintainer, use explicit owner approval from the protected branch. GitHub’s prevent-self-review option requires a second eligible reviewer if the owner starts the run. If a separate reviewer is required but unavailable, hold the release. Pin actions by commit. Use an isolated signing job with no project build scripts, PR code or shared cache. Check the input digest, package, version, SDK levels, permission changes and debug flags independently. Sign with a dedicated, backed-up Home key, never the Android debug key. Hold it in a restricted signer or protected secret, keep a tested encrypted recovery copy offline and record the public certificate fingerprint independently. See [Home signing key](#home-signing-key) for the standalone local helper, storage, encrypted backup and fingerprint checks. [Verify the final APK](https://developer.android.com/tools/apksigner) for API 28 onward and compare the signer to the expected fingerprint. Never expose a key to a test job.
5. **Test then publish the same bytes.** Only the publishing job needs release write access. Stage a draft, attach the signed APK, its SHA-256 and release notes with source SHA, version code, compatibility and recovery advice. For a pilot, publish as a prerelease with the final title and tag. An operator selects it explicitly on one test device with the certificate pinned. The default channel excludes prereleases. After acceptance promote those exact bytes to stable, rechecking the hash. If [release immutability](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases) or another policy prevents that transition, use a private test distribution of the draft bytes and publish stable once. Never overwrite a released APK. A failed trial consumes its version.
6. **Minimize published data.** This repository’s release assets are currently public. Only ship redistributable components after a license and artifact review, including the Portal SDK. Exclude household configuration, credentials, device addresses, photographs, rooms, events and telemetry. GitHub can see ordinary download metadata such as IP and time. Keep checks off on internet-isolated installations. If distribution becomes private, use approved offline transfer or an authenticated local cache. Never embed a repository token in an APK.

## Home signing key

Gradle never reads the Home signing key or the `AG_HOME_*` variables. `:clock:assembleRelease` always produces an unsigned `clock-release-unsigned.apk`, and debug tests and unsigned assembly work without signing material or with stray placeholder values. After an operator approves the input digest, package, version, permissions, SDK levels and non-debuggable flag, a separate helper, [sign_home_release.py](../tools/home-signing/sign_home_release.py), validates a dedicated Home key and signs that exact APK outside Gradle. No production key is created by this repository or exposed to PR CI. The helper requires JDK 17 (`JAVA_HOME` or `java` on `PATH`) and Android Build Tools 35.0.0 (`ANDROID_HOME` or `--build-tools`). It needs no Android device.

The helper reads five environment variables. It stops without writing a signed output when a variable is missing or empty, the keystore is inside the repository, the Android debug keystore or certificate is supplied, a password is wrong, the alias is not a private key with an X.509 certificate, the certificate does not match the recorded SHA-256, the approved digest or identity differs, or the final signer differs.

| Variable | Value |
| --- | --- |
| `AG_HOME_KEYSTORE` | Path to the Home keystore outside the repository. |
| `AG_HOME_KEY_ALIAS` | Alias of the Home private key, for example `guardianclock-home`. |
| `AG_HOME_STORE_PASSWORD` | Password for the keystore. |
| `AG_HOME_KEY_PASSWORD` | Password for the private key. A PKCS12 keystore normally uses the same password for both. |
| `AG_HOME_CERT_SHA256` | SHA-256 of the Home certificate from the independent enrollment record. Colons, spaces, letter case and a leading `SHA256:` label are ignored. |

Keep passwords out of Git, the checkout, `gradle.properties`, build files, command-line arguments, `-P` properties, shell history, logs, issues and chat. Set them only in a private signing shell and clear them when finished. The helper passes passwords to its tools by environment variable name, never as values on the command line, and it does not print password values. Do not treat all signing output as secret-free: standard `keytool` and `apksigner` reports and errors can include the keystore path, key alias and public certificate fingerprints. Those are not passwords, but review any output before sharing it.

### Storage and creation

Create one dedicated Home key on an owner-controlled computer. Keep it outside every Git checkout in a folder that only the owner can access. On POSIX systems, set the folder mode to `700` and the key file mode to `600`. On Windows, use an owner-only folder or file permissions. Do not use a shared folder, a cloud-synced folder or the Android debug key. Do not keep a copy inside the repository, even in an ignored folder. The commands below use POSIX shell syntax; on Windows use equivalent private paths and owner-only file permissions.

This POSIX example creates a PKCS12 key with RSA 4096 and a long validity. The command prompts for the passwords.

~~~sh
install -d -m 700 "$HOME/private/guardianclock-home"
keytool -genkeypair -keystore "$HOME/private/guardianclock-home/guardianclock-home.p12" \
  -storetype PKCS12 -alias guardianclock-home -keyalg RSA -keysize 4096 -validity 10000
chmod 600 "$HOME/private/guardianclock-home/guardianclock-home.p12"
~~~

Use the same JDK 17 `keytool` that builds the APK. Record the alias, creation date and certificate SHA-256 in the private enrollment record that Obtainium setup uses. It is a public value, but keep the record independent of the keystore. Read the SHA-256 from the keystore with:

~~~sh
keytool -list -v -keystore "$HOME/private/guardianclock-home/guardianclock-home.p12" -alias guardianclock-home
~~~

Record the 64 hex characters from the `SHA256:` line without the label. Set `AG_HOME_CERT_SHA256` from that record. The helper fails when the keystore certificate does not match it.

### Encrypted offline backup and recovery

Keep an encrypted backup of the keystore on at least two offline media in separate locations. Use a backup passphrase that is different from the keystore passwords. Store the backup passphrase, store password and key password in protected places separate from the media, for example a password manager or a paper record. Do not put the encrypted backup in Git, cloud sync, email or chat. A plain ZIP or plain USB copy is not sufficient. For example, create an encrypted backup outside the repository with GnuPG, then copy it to each offline medium:

~~~sh
gpg --symmetric --cipher-algo AES256 \
  --output "$HOME/private/guardianclock-home-backup.p12.gpg" \
  "$HOME/private/guardianclock-home/guardianclock-home.p12"
chmod 600 "$HOME/private/guardianclock-home-backup.p12.gpg"
~~~

Test recovery before you rely on a backup. Test each medium separately with the original keystore unavailable, for example moved or renamed on the original computer or restored on a different computer. Use only the records kept off the media. Recovery needs three separate secrets: the backup passphrase decrypts the archive, the store password opens the keystore, and the key password unlocks the private key. Losing any one of them loses the key. Repeat these checks after moving a backup or changing media, and record the date and result privately.

1. Retrieve the backup passphrase from its protected record. Copy the encrypted backup from one medium into a new owner-only folder outside the repository. Decrypt it with GnuPG into a new owner-only folder while the original keystore is unavailable:

   ~~~sh
   install -d -m 700 "$HOME/private/guardianclock-home-restore"
   (umask 077; gpg --output "$HOME/private/guardianclock-home-restore/guardianclock-home.p12" \
     --decrypt "$HOME/private/guardianclock-home-backup.p12.gpg")
   chmod 600 "$HOME/private/guardianclock-home-restore/guardianclock-home.p12"
   ~~~

   A wrong or missing backup passphrase must stop here.
2. Retrieve the store password and key password from their protected records. In a private shell, point the helper at the restored keystore and run the key-only check. Do not run Gradle with a restored production key.

   ~~~sh
   export AG_HOME_KEYSTORE="$HOME/private/guardianclock-home-restore/guardianclock-home.p12"
   export AG_HOME_KEY_ALIAS=guardianclock-home
   # Set AG_HOME_STORE_PASSWORD and AG_HOME_KEY_PASSWORD from their records.
   # Set AG_HOME_CERT_SHA256 from the independent enrollment record.
   python tools/home-signing/sign_home_release.py --check-key
   ~~~

   The check fails if the store password is wrong, the alias is not a private key with an X.509 certificate, the key password is wrong, or the certificate SHA-256 differs from the record. This tests the store password and key password against the restored file.
3. To prove the restored key can sign, run the helper on an already-built local unsigned APK and check its output. Use the restored key only in this isolated step, never through Gradle. Delete the signed output and the decrypted restore copy when the test ends. A full two-version signing rehearsal uses disposable test material only.
4. Repeat steps 1–3 for each medium. A backup that has not restored successfully is not a backup.

### Signing an approved APK

1. Build the unsigned release with `./android/gradlew -p android :clock:assembleRelease` (`.\gradlew.bat` on Windows). Record its SHA-256, package `com.qayshp.ambientguardian.clock.home`, version, minSdk 28, targetSdk 35, permission set and non-debuggable flag for approval. Keep the approved input unchanged.
2. In a private signing shell, set the five `AG_HOME_*` variables from the protected records and run the helper from the repository root:

   ~~~sh
   python tools/home-signing/sign_home_release.py \
     --input android/clock/build/outputs/apk/release/clock-release-unsigned.apk \
     --output android/clock/build/outputs/apk/release/clock-release.apk \
     --expected-sha256 <64 hex characters from the approval record> \
     --expected-version-code 7 \
     --expected-version-name 1.2.3
   ~~~

   The output path must not exist. The helper checks the key and its passwords, requires the input to be unsigned and to match the approved digest, package, version, SDK levels, permission set and non-debuggable flag, then signs it with `apksigner` outside Gradle. It verifies the final APK for API 28 onward, requires exactly one signer whose SHA-256 matches `AG_HOME_CERT_SHA256`, rechecks the package, version, SDK levels, permissions and debug flag, and only then writes the output. Any failed check stops the step and removes partial output.
3. Clear the `AG_HOME_*` variables from the private shell when finished.

### Certificate fingerprint checks

1. Before signing, set `AG_HOME_CERT_SHA256` from the independent record. The helper fails when the keystore certificate does not match it.
2. After signing, verify the output independently and compare its signer to the record:

   ~~~sh
   "$ANDROID_HOME/build-tools/35.0.0/apksigner" verify --min-sdk-version 28 --verbose --print-certs \
     android/clock/build/outputs/apk/release/clock-release.apk
   ~~~

   The output must contain exactly one signer, and its `Signer #1 certificate SHA-256 digest` must equal the recorded Home SHA-256. The debug certificate and a test key have different values and must fail this check. Also check package `com.qayshp.ambientguardian.clock.home` and the expected version with `aapt2 dump badging`.
3. In Obtainium setup, enter the same SHA-256 in [Allowed signing certificate hashes](#enrollment-and-the-update-experience). On each device enrollment, check the installed package signer privately before use.

The protected release workflow must repeat these checks independently. Until that workflow exists, keep locally signed APKs off devices unless the operator explicitly approves a limited test and completes the checks above.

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

The proposed release pipeline enforces package and version order. Filters select candidates. The expected signing certificate and Android’s package checks establish trust. A checksum next to a download alone cannot establish who signed it. The direct file fallback must have an independently verified package, signer, version and digest before installation. If verification is unavailable, defer.

1. Check for an update while a caregiver is present. Confirm the expected version and package. Leave the clock running if offline, low on storage, on unstable power or if the hub is incompatible. Request no credentials to resolve an HTTP error.
2. Update one room at a time. Agree on the coverage gap, stop the active camera locally and confirm the hub expires its evidence. Open Day Clock if the update must wait. Android’s installer temporarily occupies the screen. A third-party updater cannot enforce a camera-stop check, so keep installation attended.
3. Confirm **Install**. On cancellation or failure, check the installed version and reopen the previous clock. On success, tap **Open**, check the new version in **About**, watch a minute change and verify the local Stop control. Do not assume automatic relaunch. Plan manual Start on first install, upgrade and reboot for this proposed initial Home release. Home inherits the experimental opt-in recovery controls from the shared clock code; remove or validate them before household use ([android/README](../android/README.md#guardianclock-home-release-build)).
4. With renewed agreement, use **Start camera** and check fresh frames from the expected source, room and timestamp. Historical events and opted-in stills stay on the same hub. If the clock fails, open [Day Clock](orientation-clock-setup.md) immediately, mark coverage unavailable and halt rollout. Recover by releasing the last good code with a **higher** version code and compatible data migrations. Losing the signing key requires a new identity and enrollment.

## Remove the remaining ADB dependency

An installed APK can still depend on a computer for pairing. Implement [camera-off enrollment and revocation](deployment-proposal.md#local-monitoring) in [GuardianClock](../android/clock/src/main/java/com/qayshp/ambientguardian/clock/ClockActivity.java) using the existing [direct transport](../android/shared/java/com/qayshp/ambientguardian/transport/DirectLink.java). For a [Python hub](../hub/core.py), add per-source certificate verification **before** sending any bearer for snapshots or stills. Changing the URL alone cannot establish trust. Test a cold start from saved credentials without an automatic ADB fallback.

## Optional local distribution

Use the [conditional alternatives](deployment-proposal.md#conditional-alternatives) for a private APK cache or a separately authenticated computer build. An Android signature covers only the APK. Keep any Python rollout manual until the bundle and rollback tests pass.

## Evidence before a device trial

- The public GitHub API listed the two lab APKs, and anonymous requests to both download links returned HTTP 200. This checks reachability from a computer only.
- In [Android run 48958600602](https://github.com/qayshp/AmbientGuardian/actions/runs/48958600602), the clock APK and a local debug build had the same package and version code 1. Their signing certificates differed. The installed devices’ certificates were not inspected.
- For [Obtainium v1.7.5](https://github.com/ImranR98/Obtainium/releases/tag/v1.7.5), the upstream `app-armeabi-v7a-release.apk` and `app-arm64-v8a-release.apk` matched the release API’s SHA-256 digests. Both declared `dev.imranr.obtainium`, minimum API 26 and the indicated native architecture. Android Build Tools 35.0.0 `apksigner verify --min-sdk-version 28 --max-sdk-version 29 --verbose --print-certs` passed on both with the [upstream signing fingerprint](https://github.com/ImranR98/Obtainium#installation). These checks establish file identity and basic compatibility. They leave installation, permission screens, networking and update behavior on each device untested.

## Acceptance and rollout order

| Test | Pass condition |
| --- | --- |
| Release rehearsal | A test key signs two increasing versions. API 28 and 29 upgrade in place and preserve a sentinel setting. Debug, lab, wrong signer, wrong package, corrupt download, old version and unintended prerelease never replace Home. No release secrets reach PR jobs. |
| OEM installation | Use a harmless camera-free test package first. On Portal, then one Fire, then the other, without developer assistance or ADB after enrollment and with any household hub still running, discover N+1, cancel once, retry, confirm installation and reopen. Record installed version, number of taps, time off the clock and any OEM block. Test adopted storage on the Fires. |
| Resilience | Simulate no internet, interrupted download, GitHub failure, low storage and restart. The running clock remains usable. No grant or install prompt occurs in the background. Rehearse Day Clock recovery and a higher-code repair before widening rollout. |
| Pairing and history | With ADB unavailable, pair a fixture, restart both ends and exercise detection, still retrieval, expiry and revocation. Wrong pin, wrong token and stale address fail closed. Compare original event IDs, timestamps, rooms and still references before and after cutover. |
| Attended field gate | Test Home on one device at a time. Confirm clock, preview, return to clock, a new stream generation on restart, increasing frame sequences and fresh dashboard evidence after local Start. Repeat a 30-minute three-device run on the isolated LAN. Separately test an approved physical reboot and report any required taps. |

Record [the two-version rehearsal](../android/m0test/README.md) separately from an updater installing another app. Use the [milestone table](deployment-proposal.md#implementation-and-acceptance) for the order of work. Do not switch live monitoring to Home until pairing and recovery pass. A successful CI run alone cannot establish that the Portal or Fire installer allows this workflow.
