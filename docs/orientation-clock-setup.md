# Orientation clock setup and recovery

This is the operating baseline for the two 2019 Fire 7 tablets and the Meta Portal Go. The December 1, 2026 snapshot was checked over TCP ADB before changing the Fire startup app.

## Devices and display

| Device | Firmware at snapshot | Display and power settings | Home |
|---|---|---|---|
| Fire 7 tablet 1 | KFMUWI / mustang, Fire OS 7.3.3.1 (PS7331/4494), Android 9 API 28 | Auto-rotate on, rotation preference 1, manual brightness 82/255, timeout 2147483647 ms, stay-on while plugged in 7 | Amazon Fire Home |
| Fire 7 tablet 2 | KFMUWI / mustang, Fire OS 7.3.3.1 (PS7331/4463), Android 9 API 28 | Auto-rotate on, rotation preference 1, manual brightness 92/255, timeout 2147483647 ms, stay-on while plugged in 7 | Amazon Fire Home |
| Meta Portal Go | PortalGo / terry, Android 10 API 29, build 5051355900018050 | Auto-rotate on, rotation preference 0, manual brightness 255/255, timeout 30 seconds, stay-on while plugged in 0 | Immortal Home |

The lock screen was disabled on all three devices. Both Fire tablets recorded the built-in Desk Clock as the system screensaver, with activation on dock and sleep activation off. The clock we use day to day is Day Clock, which was in the foreground on all three devices at the snapshot.

## Day Clock

All three run [Day Clock 5.02](https://play.google.com/store/apps/details?id=net.salisburys.dayclock), package `net.salisburys.dayclock`, activity `.MainActivity`. The Fire tablets were installed through Google Play. The Portal copy was sideloaded during setup. Use the existing app and its settings if rebuilding only startup behavior.

Keep **Keep screen on always** enabled. The current English landscape layout is pale text on black with “It is now”, weekday, the day-period label, and full date with year and 12-hour time. The optional last line is hidden. The Fire backups contain the custom timestamp format `MMMM d, yyyy - h:mm a`. On the Fire tablets, auto-rotate permits either landscape direction and may rotate to portrait out of the stand.

| Device | Intro | Weekday | Day period | Date and time |
|---|---:|---:|---:|---:|
| Both Fire tablets | 32 | 136 | 104 | 52 |
| Portal Go | 65 | 200 | 187 | 72 |

The Portal weekday fit is intentional. Size 235 made Wednesday wrap. Size 200 with the date/time at 72 was verified on-screen, with all English weekday names checked for width. [Before-and-after comparison](https://github.com/peterthevicar/dementiadayclock/issues/4#issuecomment-7176877396)

### Settings backup and restore

In Day Clock, open **More options → Save/Restore settings → Save Settings**. The file is `DayClock/DayClockPrefs.dat` in shared storage. If prompted, allow file access for the save, then repeat **Save Settings**. Keep a separate copy for each device. The local snapshot folder is `Documents/Codex/2026-12-01/orientation-clock-setup/backups/` on the Windows computer. The nearby local inventory maps device labels to hardware IDs and current connections. Both Fire files were copied, checked against their device hashes, and confirmed byte-for-byte identical. The Portal’s Save Settings dialog reported a write failure. Its display settings above provide the manual recovery reference.

To roll back Day Clock settings, first save the settings that are on the device now. Copy the chosen device’s `DayClockPrefs.dat` into the same shared-storage folder, then tap **Restore Settings** in Day Clock. Restore replaces the current settings. Recheck the weekday, period, full date/time, and Keep screen on always. Recheck any day periods limited to particular weekdays, since the restore code may skip saved weekday selections. [Settings-transfer notes](https://github.com/peterthevicar/dementiadayclock/pull/6) · [Weekday restore issue](https://github.com/peterthevicar/dementiadayclock/issues/3)

## Original Fire startup setup and rollback

Each Fire originally used MacroDroid 6.1.5 (`com.arlosoft.macrodroid`) with one enabled rule, **Device Boot → Launch Application → Day Clock**, with no constraints. Earlier physical reboot checks confirmed it launched Day Clock on both. The launch took about 26 seconds on tablet 2. MacroDroid free days can expire even with one rule, so verify active free days or a Pro entitlement if restoring this setup.

The plan is to replace the startup rule with the free, MIT-licensed [Launch on Boot 1.1.3 from F-Droid](https://f-droid.org/en/packages/news.androidtv.launchonboot/) (`news.androidtv.launchonboot`, version code 12). Set **Enabled** on, select **Day Clock**, and leave **Launch when device wakes up?** off. The app’s **Test** button can check the selected app without rebooting. A physical reboot separately tests whether Fire OS delivers the startup event.

For rollback, turn off **Enabled** in Launch on Boot and re-enable the existing MacroDroid package. This brings back its preserved rule and settings. If the tablet app settings do not expose an enable control, select the verified ADB transport and use the Android package manager.

```powershell
& $adb -s $verifiedTransport shell pm enable --user 0 com.arlosoft.macrodroid
```

Open MacroDroid and check that its global switch and boot rule are enabled. If rebuilding the rule, select **Device Boot**, **Launch Application**, and **Day Clock**. Leave the app data in place when swapping startup helpers.

## Portal Go

- [Immortal 1.74](https://github.com/starbrightlab/immortal/releases/tag/v1.74), package `com.immortal.launcher`, is Home (`.HomeActivity`). Its `.DigitalClockDreamService` is both the selected and default Android screensaver. Activation on sleep and dock is on. The previously verified Immortal clock face was **Bold / Large** with date enabled. The 30-second timeout lets it appear when the foreground app releases its keep-awake setting.
- The earlier verified **Start on boot** list included Day Clock and retained the Music Assistant entry. Immortal opens boot apps and returns to Home roughly nine seconds later. Expect the Immortal clock to provide the automatic idle display. Opening Day Clock gives the detailed orientation view. [Immortal provisioning guide](https://starbrightlab.github.io/immortal/provisioning/) · [Boot behavior](https://github.com/starbrightlab/immortal/issues/275)
- Fleet was opted in and tested previously. Keep its device enrollment and tokens in the existing private configuration. Fleet manages Immortal and can transfer shared files. Day Clock settings still require its own import or a local UI interaction.
- The observed Android grants include storage, camera, microphone, calendar, log access, and secure settings. Immortal is an active device admin for screen-off controls. Overlay and install access were part of initial setup. Keep the existing enrollment and provisioning decisions if restoring an individual setting.
- [Shizuku 13.6.0](https://github.com/RikkaApps/Shizuku/releases/tag/v13.6.0) is installed. Its automatic startup was never verified.
- The Portal’s existing TCP ADB setup has previously survived a reboot without USB. The observed firmware has two OTA components disabled. The firmware and Immortal configuration should be treated as one tested baseline. If rebuilding, confirm that Home, the screensaver, and network access work on the installed firmware.

## Network access

All three run [Tailscale 1.104.7](https://dl.tailscale.com/stable/#android). Match the live Tailscale device names and IPs to the local inventory. TCP ADB uses port 5555. Confirm the hardware serial over the selected transport before issuing commands. Multiple transports can represent the same physical device.

On Android 9 Fire tablets, authorized USB debugging is the recovery path when TCP ADB disappears after a restart. With only the target selected, issue the standard Android TCP ADB command and verify its serial again over Wi-Fi. [Android ADB documentation](https://developer.android.com/tools/adb#connect-to-a-device-over-wi-fi)

```powershell
& $adb -s $usbSerial tcpip 5555
& $adb connect "${tabletIp}:5555"
& $adb -s "${tabletIp}:5555" shell getprop ro.serialno
```

## Next controlled Fire reboot test

1. Start with one Fire tablet. Match its identity and make sure it is plugged into stable power. Have USB access available if the TCP connection drops.
2. Reboot the Fire once after the approved test window starts. Leave Home and Day Clock untouched during boot. Wait up to 60 seconds after the Fire Home screen appears.
3. Confirm Day Clock opens on its own, the weekday, period, date and time fit, and the screen remains awake. Record the Fire build, whether any taps were necessary, and the elapsed time.
4. Restore TCP ADB over USB if needed and confirm the serial. Check Tailscale separately. Repeat with the second Fire after the first passes.
5. If the launch fails, open Day Clock manually so the display returns to service, then use the prior startup setup in the rollback section if needed. Keep Portal reboot behavior outside this test.

## Related upstream work

- [Day Clock fitting and screenshots](https://github.com/peterthevicar/dementiadayclock/issues/4) and [settings-transfer documentation](https://github.com/peterthevicar/dementiadayclock/pull/6)
- [Immortal foreground app after boot](https://github.com/starbrightlab/immortal/issues/275) and [orientation clock layout](https://github.com/starbrightlab/immortal/issues/276)
- [Kiosk Satellite Portal permission correction](https://github.com/jxlarrea/kiosk-satellite/issues/1607) and [Fire Toolbox reports](https://xdaforums.com/t/windows-linux-tool-fire-toolbox-v46-0.3889604/post-90833314)
