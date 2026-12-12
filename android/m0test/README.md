# M0 install and boot test app

This debug app answers the M0 questions. It has no camera, no network and no account. It is not part of the household deployment.

- It installs a newer version of itself with the system `PackageInstaller` and one visible prompt.
- It records `BOOT_COMPLETED` and `MY_PACKAGE_REPLACED`.
- It starts a visible foreground service after boot when the toggle is on. A reboot test then needs no ADB.

The screen shows the installed version, the install permission, the last event and the last install result. All values stay in the app's private settings.

## Build two versions

Set `$adbTool` and `$serial` to the approved values outside the repository. Build the first version, then a second one with a higher `versionCode`.

~~~powershell
.\gradlew.bat :m0test:assembleDebug
Copy-Item m0test\build\outputs\apk\debug\m0test-debug.apk $env:TEMP\m0test-1.apk
.\gradlew.bat :m0test:assembleDebug "-Pm0VersionCode=2" "-Pm0VersionName=0.2"
Copy-Item m0test\build\outputs\apk\debug\m0test-debug.apk $env:TEMP\m0test-2.apk
~~~

A build without `-Pm0VersionCode` has `versionCode 1` and `versionName 0.1`.

## Install and update

~~~powershell
& $adbTool -s $serial install --force-uuid internal "$env:TEMP\m0test-1.apk"
& $adbTool -s $serial shell am start -n com.qayshp.ambientguardian.m0test/.MainActivity
& $adbTool -s $serial push "$env:TEMP\m0test-2.apk" /sdcard/Android/data/com.qayshp.ambientguardian.m0test/files/update.apk
~~~

On the device, open **M0 install test**. Press **Choose a newer APK and install**. When `update.apk` is in the app folder, the app uses that file. Otherwise it opens the file picker. If installs are blocked, press **Allow installs from this app** and record the exact setting screen.

Record these items:

- The system prompt and the app in it.
- The result line on the screen. It shows "succeeded" or a number and a message.
- The setting path, if the app had to open it.

The app rejects an APK for another package and an APK that is not newer. This is the same check that GuardianUpdater needs.

## Boot test

1. Leave **Start the test service after boot** on.
2. Stop the test service so the screen shows a stopped state.
3. Reboot the device. Unlock it once if the screen is locked.
4. Wait for the home screen. Do not connect ADB.
5. Look for the notification "M0 test service is running".
6. Open the app. It shows the last event, its time and the start time of the service.

Record whether the notification appeared and how long it took. `MY_PACKAGE_REPLACED` is recorded the same way after an update.

## Portal

Install the same APK by ADB. Run the same self-update test. Record the exact result, including a missing prompt or a blocked install. Then try the browser path in the M0 steps: download an APK in the Portal browser and record whether an installer appears.

## Clean up

~~~powershell
& $adbTool -s $serial uninstall com.qayshp.ambientguardian.m0test
~~~

Delete the copied APKs outside the repository. The app writes no images or audio.
