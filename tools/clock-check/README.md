# Day Clock display acceptance tests

Three offline JVM tests run Day Clock's real release activity and view resources under Robolectric API 28. They inspect the weekday and formatted time/date fields after a scheduled tick crosses midnight and New Year, after switching from Los Angeles to Tokyo, and immediately after a stopped activity resumes a day later. All time changes occur inside the test JVM. The custom full-date preference is a test setting. Neither the sample preference nor the test APK is installed on either device.

Use JDK 17, Android SDK Platform 35 and Build Tools 35.0.0, and the project's Gradle wrapper. This is a standalone Gradle build, separate from `android/settings.gradle`. From the repository root in PowerShell, with `JAVA_HOME` and `ANDROID_HOME` set, run

```powershell
git clone --depth 1 --branch v5.02 https://github.com/peterthevicar/dementiadayclock "$env:TEMP/GuardianClock-v5.02"
$source = (Resolve-Path "$env:TEMP/GuardianClock-v5.02").Path
.\android\gradlew.bat -p tools/clock-check "-PdayClockSource=$source" testDebugUnitTest
```

Use a fresh destination for the first clone, or reuse an existing checkout of commit `fe77dd242a44b6db6f33d1077d1424ee9a30004d`. The upstream code remains in that checkout under its GPLv3 license. The harness builds no deployable clock for this project. It exercises software time handling. Physical foreground checks and responsiveness under device load are documented separately. [Upstream release](https://github.com/peterthevicar/dementiadayclock/releases/tag/v5.02)
