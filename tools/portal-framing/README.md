# Portal Go fixed-width framing probe

This temporary Android instrumentation package requests a centered fixed crop at Meta Smart Camera's widest sample setting. A camera app such as GuardianNode can stay in the foreground throughout. The probe reads the OEM framing mode, crop rectangle and full-field aspect ratio. It opens no camera or microphone, receives no images and has no network permission. It declares two public SDK permissions, `com.facebook.portal.permission.SMART_CAMERA_CONTROL` and `com.facebook.portal.permission.SMART_CAMERA_METADATA`. The reference Portal Go grants both as normal install-time permissions. [Meta SDK 1.4.0](https://repo.maven.apache.org/maven2/com/facebook/portal/smartcamera/1.4.0/) · [Meta's framing example](https://github.com/fbsamples/portal-sdk-samples/blob/main/app/src/main/java/com/meta/portal/sdk/app/smartcamera/FixedModeUtil.java)

## Build and run

Use JDK 17, Android SDK Platform 35 and Build Tools 35.0.0. This is a standalone Gradle build, separate from `android/settings.gradle`. From the repository root in PowerShell, set `$PortalSerial` to the selected device's ADB serial. Run the instrumentation in its own terminal. Use a supervised camera session for a comparison with live imagery.

```powershell
.\android\gradlew.bat -p tools/portal-framing assembleDebug
adb -s $PortalSerial install tools/portal-framing/build/outputs/apk/debug/PortalWideProbe-debug.apk
adb -s $PortalSerial shell am instrument -w -r -e seconds 45 com.qayshp.ambientguardian.wideprobe/.WideRunner
```

On macOS or Linux, use `./android/gradlew -p tools/portal-framing assembleDebug`. The hold defaults to 45 seconds and accepts 3–120 seconds. It starts when the fixed-mode request returns. Each SDK connection and the wait for control availability has its own eight-second timeout.

## Verify the framing

Use the complete 1280 × 720 fixed-width preview as the default for Portal alignment checks. Display every edge of the frame while the operator adjusts the camera. If the pose model also analyzes smaller regions, draw their accepted landmarks back onto the full image. For a seated check, allow the operator to choose a frame with the hips and knees in view.

1. `BASELINE` records the current mode. The helper saves the complete SDK mode object for restoration. `FIXED_REQUESTED` marks the request for center (0.5, 0.5) and scale 1.0.
2. `FIXED_CONFIRMED` means the service reported those three mode parameters. Check the `detail` field in successive one-second status blocks. For `crop=[left,top][right,bottom]`, the normalized horizontal coverage is `right - left`. Wait for coverage to reach 1.0 and stay there on successive readings before comparing views. If crop metadata is unavailable, report the actual width as unknown.
3. On the reference Meta Portal Go (Android 10, API 29), the service confirmed fixed mode before the measured crop reached 100% horizontal width. It subsequently restored `DefaultAuto`. The reported width applies to the OEM framing coordinates. The SDK supplies neither an optical angle nor a frame ID that pairs this reading with a particular GuardianNode JPEG.

## Release and remove

Let the hold expire or end it early from a second terminal using the same serial.

```powershell
adb -s $PortalSerial shell run-as com.qayshp.ambientguardian.wideprobe touch files/release
```

Wait for `RESTORED` and `RELEASED` in the first terminal. The helper reapplies the saved mode, polls for equality for up to 1.8 seconds, then closes its control session and both SDK connections. `RESTORE_FAILED` and `RESTORE_UNCONFIRMED` leave restoration unverified. If either occurs, check the Portal's framing against the pre-test mode before continuing. Force-stopping the helper during its hold prevents this readback. Once the normal release finishes, remove the temporary package. Stop any separate camera session through its owning app and return the display to its prior activity.

```powershell
adb -s $PortalSerial uninstall com.qayshp.ambientguardian.wideprobe
```
