# M0 installer and boot experiment

[Project handoff](../../docs/handoff.md) · [Deployment tests](../../docs/deployment-proposal.md#implementation-and-acceptance) · [Release design](../../docs/guardianclock-updates.md)

**Question.** Can an operator update an app from the device itself and keep its settings? Run an attended trial on Portal first, then each Fire. Record what each device actually permits. The lab is a disposable debug package, `com.qayshp.ambientguardian.m0test`, for API 28 and up. It has no camera, microphone, internet permission or account. It requests install-package access, boot receipt, foreground-service and notification permissions. It never updates a clock. Keep Day Clock, GuardianClock and all startup choices intact.

## Get a matching pair

Use **m0-install-test-pair** from one reviewed [Android workflow run](https://github.com/qayshp/AmbientGuardian/actions/workflows/android.yml). Both APKs use one debug key; a later run can use a different debug certificate. Never mix runs or substitute a clock APK. The artifact expires after five days. CI verifies the package, version codes, signer and absence of camera, audio and internet permissions. On the API 35 emulator it installs both versions with ADB and checks that a private file survives. Those checks leave the system confirmation screen, OEM policy and physical reboot untested.

Alternatively, from `android/` with JDK 17, Android SDK Platform 35 and Build Tools 35.0.0, build both versions on the same machine. Set `$pair` to the extracted folder if using CI.

```powershell
$pair = Join-Path ([System.IO.Path]::GetTempPath()) ("M0-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $pair | Out-Null
$apk = 'm0test\build\outputs\apk\debug\m0test-debug.apk'
.\gradlew.bat :m0test:testDebugUnitTest :m0test:lintDebug :m0test:assembleDebug
if ($LASTEXITCODE) { throw 'Version 1 build failed' }
Copy-Item -LiteralPath $apk -Destination (Join-Path $pair 'm0test-1.apk')
.\gradlew.bat :m0test:assembleDebug "-Pm0VersionCode=2" "-Pm0VersionName=0.2"
if ($LASTEXITCODE) { throw 'Version 2 build failed' }
Copy-Item -LiteralPath $apk -Destination (Join-Path $pair 'm0test-2.apk')
```

## Attended setup

Arrange a maintenance window. Record the current clock, permission state and storage choice. Check for existing M0 data before installation. If already installed, inspect its version and signer and plan a higher pair without deleting anything. Set `$adbTool` and `$serial` privately for one authorized device. For a fresh setup only, install version 1 and open the app.

```powershell
& $adbTool -s $serial install --force-uuid internal (Join-Path $pair 'm0test-1.apk')
if ($LASTEXITCODE) { throw 'Check installation before proceeding' }
& $adbTool -s $serial shell am start -n com.qayshp.ambientguardian.m0test/.MainActivity
```

Verify **Installed** shows **0.1 (1)**. Make version 2 available through an approved local file handler. If the picker is missing, record that separately. To isolate installer behavior, stage only the test APK during setup after checking that the destination is empty.

```powershell
& $adbTool -s $serial push (Join-Path $pair 'm0test-2.apk') /sdcard/Android/data/com.qayshp.ambientguardian.m0test/files/update.apk
```

The staged file takes precedence over the picker. Record which path you used. A staged file does not demonstrate independent delivery from GitHub. Disconnect ADB for the actual update.

## Cancel, retry and verify

1. Leave **Start the test service after boot** off. Start and stop the test service once to create a dated event in private settings. Record that value and both counters. If notifications are denied, record the result. The app should wait for a new user action.
2. Check **Install permission**. Opening **Allow installs from this app** may lead to a special access setting. Obtain explicit approval before changing it. Record a missing settings screen or a block and keep package verification enabled.
3. Tap **Choose a newer APK and install**. Pick version 2 if asked. The lab copies at most 8 MiB into its private cache and requires its own package, a higher version code and the same single current signing certificate. Android performs the install. On API 31 and newer, the lab keeps the system confirmation requirement.
4. Record the actual confirmation screen, app name and tap count. **Confirmation requested** only means the app asked Android to open a screen. A missing screen is an unresolved result. Cancel once, verify version 1 remains and wait for the result before retrying.
5. Retry and confirm. Reopen **M0 install test**. Check **0.2 (2)**, the retained service event and separate boot and replacement counts. Record the final callback or its absence. A replacement should never start the service or increment the boot counter. Offering version 2 again should fail before installation.

## Optional reboot check

A physical reboot needs its own approval and a clock recovery plan. Test the off state first. **Stop the test service** also clears boot opt-in. After an approved reboot and unlock, check that the boot count advanced and the service stayed off. For a separately approved positive trial, enable **Start the test service after boot** after stopping, then reboot. Observe the notification and compare the new start time and boot count. A recorded service event describes the past. Verify the current notification separately.

Finish with **Stop the test service**. Restore any approved permission changes and the previous clock. **Clear the recorded log** erases measurements and leaves the boot setting alone. Remove only disposable M0 data or the lab itself with authorization.

## Record the outcome

Keep detailed observations private. Add sanitized results to [experiments](../../docs/experiments.md) with a row for each trial.

| Device class and API | Build pair and storage | Delivery and settings | Prompt observed, cancel, retry | Installed version and retained event | Boot and replacement counts | Clock gap and restoration |
| --- | --- | --- | --- | --- | --- | --- |
| Pending | | | | | | |

M0 also requires a **separate updater** installing a different harmless app without ADB. Test that path independently, including discovery and download. Self-update and a foreground service cannot establish that an updater, GuardianClock or a camera will recover after reboot.
