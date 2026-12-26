# Orientation clock setup and recovery

This is a historical operating baseline for the two 2019 Fire 7 tablets and the Meta Portal Go. The December 1, 2026 snapshot was checked over TCP ADB before changing the Fire startup app.

For GuardianClock use the [current recovery controls](../android/README.md#guardianclock-prototype) and [December 18 result](experiments.md#december-18-2026--portal-recovery-trial). Legacy Day Clock startup, GuardianClock foreground recovery and VPN recovery each need their own verification. Confirm consent before reopening an opted-in clock.

## Devices and display

| Device | Firmware at snapshot | Display and power settings | Home |
|---|---|---|---|
| Fire 7 tablet 1 | KFMUWI / mustang, Fire OS 7.3.3.1 (PS7331/4494), Android 9 API 28 | Auto-rotate on, rotation preference 1, manual brightness 82/255, timeout 2147483647 ms, stay-on while plugged in 7 | Amazon Fire Home |
| Fire 7 tablet 2 | KFMUWI / mustang, Fire OS 7.3.3.1 (PS7331/4463), Android 9 API 28 | Auto-rotate on, rotation preference 1, manual brightness 92/255, timeout 2147483647 ms, stay-on while plugged in 7 | Amazon Fire Home |
| Meta Portal Go | PortalGo / terry, Android 10 API 29, build 5051355900018050 | Auto-rotate on, rotation preference 0, manual brightness 255/255, timeout 30 seconds, stay-on while plugged in 0 | Immortal Home |

The lock screen was disabled on all three devices. Both Fire tablets recorded the built-in Desk Clock as the system screensaver, with activation on dock and sleep activation off. The clock we use day to day is Day Clock, which was in the foreground on all three devices at the snapshot.

## Day Clock

All three run [Day Clock 5.02](https://play.google.com/store/apps/details?id=net.salisburys.dayclock), package `net.salisburys.dayclock`, activity `.MainActivity`. The Fire tablets were installed through Google Play. The Portal copy was sideloaded during setup. Use the existing app and its settings if rebuilding only startup behavior.

Keep **Keep screen on always** enabled. The English landscape layout shows “It is now”, weekday, the day-period label, and full date with year and 12-hour time. On the Fire tablets the assigned background and text colors can vary by day period. The optional last line is hidden. The Fire backups contain the custom timestamp format `MMMM d, yyyy - h:mm a`. On the Fire tablets, auto-rotate permits either landscape direction and may rotate to portrait out of the stand.

| Device | Intro | Weekday | Day period | Date and time |
|---|---:|---:|---:|---:|
| Both Fire tablets | 32 | 136 | 104 | 52 |
| Portal Go | 65 | 200 | 187 | 72 |

The two Fire backups also match on period starts. Early hours starts at 00:00, Morning at 08:00, Afternoon at 12:00, Tea time at 16:15, Evening at 18:00, and Night at 22:00. Each runs every day until the next period.

The Portal weekday fit is intentional. Size 235 made Wednesday wrap. Size 200 with the date/time at 72 was verified on-screen, with all English weekday names checked for width. [Before-and-after comparison](https://github.com/peterthevicar/dementiadayclock/issues/4#issuecomment-7176877396)

### Settings backup and restore

In Day Clock, open **More options → Save/Restore settings → Save Settings**. The file is `DayClock/DayClockPrefs.dat` in shared storage. If prompted, allow file access for the save, then repeat **Save Settings**. Keep a separate copy for each device. Ask the operator privately for the December 1 per-device backup and matching inventory if recovery is authorized. Keep the hardware mapping, settings files and checksums in operator-controlled storage outside the repository. Both Fire files were copied, checked against their device hashes, and confirmed byte-for-byte identical. The Portal’s Save Settings dialog reported a write failure at `/storage/emulated/0/DayClock/DayClockPrefs.dat` even with temporary file permissions granted. Its display settings above provide the manual recovery reference. The OS-level permissions were returned to their original access state after exporting or testing export.

Restore only with approval. First save the current settings or document them manually if export fails. Copy the chosen device’s `DayClockPrefs.dat` into the same shared-storage folder, then tap **Restore Settings** in Day Clock. Restore replaces the current settings. Recheck the weekday, period, full date/time, and Keep screen on always. Recheck any day periods limited to particular weekdays, since the restore code may skip saved weekday selections. [Settings-transfer notes](https://github.com/peterthevicar/dementiadayclock/pull/6) · [Weekday restore issue](https://github.com/peterthevicar/dementiadayclock/issues/3)

## Original Fire startup setup and rollback

Each Fire originally used MacroDroid 6.1.5 (`com.arlosoft.macrodroid`) with one enabled rule, **Device Boot → Launch Application → Day Clock**, with no constraints. Earlier physical reboot checks confirmed it launched Day Clock on both. The launch took about 26 seconds on tablet 2. MacroDroid free days can expire even with one rule, so verify active free days or a Pro entitlement if restoring this setup.

On December 1, both Fire tablets switched to the free, MIT-licensed [Launch on Boot 1.1.3 from F-Droid](https://f-droid.org/en/packages/news.androidtv.launchonboot/) (`news.androidtv.launchonboot`, version code 12). Set **Enabled** on, select **Day Clock**, and leave **Launch when device wakes up?** off. The app’s **Test** button opened Day Clock on each tablet from the helper’s foreground screen. MacroDroid was then disabled for the existing Android user, with its package and data retained. A full reboot remains pending on both tablets. That separately tests whether Fire OS delivers the startup event.

The installer came from F-Droid’s signed release. The operator kept a private copy of `launch-on-boot-1.1.3-fdroid.apk` with the inventory. Use the F-Droid reference above for its origin. Its SHA-256 is `13c4be477f63d1507fa77622e7c65ea3688d2141db85fd1e069c59ec9ea2790a`.

For rollback, turn off **Enabled** in Launch on Boot and re-enable the existing MacroDroid package. This brings back its preserved rule and settings. If the tablet app settings do not expose an enable control, select the verified ADB transport and use the Android package manager.

```powershell
& $adb -s $verifiedTransport shell pm enable --user 0 com.arlosoft.macrodroid
```

Open MacroDroid and check that its global switch and boot rule are enabled. If rebuilding the rule, select **Device Boot**, **Launch Application**, and **Day Clock**. Leave the app data in place when swapping startup helpers.

## Portal Go

- [Immortal 1.74](https://github.com/starbrightlab/immortal/releases/tag/v1.74), package `com.immortal.launcher`, is Home (`.HomeActivity`). Its `.DigitalClockDreamService` is both the selected and default Android screensaver. Activation on sleep and dock is on. The previously verified Immortal clock face was **Bold / Large** with date enabled. The 30-second timeout lets it appear when the foreground app releases its keep-awake setting.
- The earlier verified **Start on boot** list included Day Clock and retained the Music Assistant entry. The [1.74 receiver](https://github.com/starbrightlab/immortal/blob/v1.74/app/src/main/java/com/immortal/launcher/BootReceiver.kt) schedules boot apps five seconds after Android's boot-complete broadcast and Home nine seconds after that same broadcast. The [Day Clock 5.02 manifest](https://github.com/peterthevicar/dementiadayclock/blob/v5.02/app/src/main/AndroidManifest.xml) declares no boot receiver. For an apparent takeover, compare device uptime and recent foreground changes with [camera and connection evidence](experiments.md#december-25-2026--passage-review-and-portal-interruption) before touching startup settings. Expect the Immortal clock to provide the automatic idle display. Opening Day Clock gives the detailed orientation view. [Immortal provisioning guide](https://starbrightlab.github.io/immortal/provisioning/) · [Boot behavior](https://github.com/starbrightlab/immortal/issues/275)
- Fleet was opted in and tested previously. Its TCP listener was reachable again at the December 1 snapshot. Keep its device enrollment and tokens in the existing private configuration. Fleet manages Immortal and can transfer shared files. Day Clock settings still require its own import or a local UI interaction.
- The observed Android grants include storage, camera, microphone, calendar, log access, and secure settings. Immortal is an active device admin for screen-off controls. The current app operations also allow overlays, installs from Immortal, usage access, and system settings changes. Keep the existing enrollment and provisioning decisions if restoring an individual setting.
- [Shizuku 13.6.0](https://github.com/RikkaApps/Shizuku/releases/tag/v13.6.0) is installed. Its automatic startup was never verified.
- The Portal’s existing TCP ADB setup has previously survived a reboot without USB. The observed firmware has two OTA components disabled. The firmware and Immortal configuration should be treated as one tested baseline. If rebuilding, confirm that Home, the screensaver, and network access work on the installed firmware.

## Network access

At the recorded check all three ran [Tailscale 1.104.7](https://dl.tailscale.com/stable/#android). Match the live Tailscale device names and IPs to the local inventory. TCP ADB uses port 5555. Confirm the hardware serial over the selected transport before issuing commands. Multiple transports can represent the same physical device.

On Android 9 Fire tablets, authorized USB debugging is the recovery path when TCP ADB disappears after a restart. With only the target selected, issue the standard Android TCP ADB command and verify its serial again over Wi-Fi. [Android ADB documentation](https://developer.android.com/tools/adb#connect-to-a-device-over-wi-fi)

```powershell
& $adb -s $usbSerial tcpip 5555
& $adb connect "${tabletIp}:5555"
& $adb -s "${tabletIp}:5555" shell getprop ro.serialno
```

### Authorize another computer over TCP ADB

**Tested December 17, 2026.** Windows and macOS can use independent ADB keys at the same time. Keep the original computer connected. Use a trusted private network and keep addresses, keys, fingerprints and hardware serials out of shared logs.

Use the same ADB executable as your running server. The examples assume `adb` is on your path. Replace `192.0.2.10` throughout with the current address of **one** device from the private inventory.

1. **Original computer.** Run `adb -s 192.0.2.10:5555 shell getprop ro.serialno`. Check the result against the intended device. If this fails, restore access first.
2. **New computer.** Run `adb connect 192.0.2.10:5555`. If it says `failed to authenticate` or `adb devices -l` shows `unauthorized`, leave the connection open and look at the device.
3. **On the device.** The prompt says **Allow USB debugging?** even over Wi-Fi. Verify the fingerprint against the new computer's ADB key. Only for a trusted computer, select **Always allow from this computer**, then **Allow** or **OK**. If the Portal prompt vanishes, follow the workaround below.
4. **Both computers.** Run the serial check from step 1 on each. To test saved trust, disconnect only the new computer with `adb disconnect 192.0.2.10:5555`, reconnect it and repeat the check. Expect the same serial without a new prompt.

**Connection refused or timed out?** Check the current address, route and listener first. On Fire 7, a reboot can stop TCP ADB even if the computer is still trusted. Use the [USB recovery steps](#network-access) above. Being online in Tailscale alone does not establish ADB access.

### Portal Go approval prompt disappears

Use this when an existing computer can run commands but a new one stays unauthorized after a reboot. No USB cable, root or device reboot was needed in our test. If no authorized computer remains, use USB debugging setup to regain access first.

**Plan for a brief interruption.** Restarting the Portal's ADB service drops existing sessions and can interrupt ADB forward/reverse connections. Arrange a pause in any dependent monitoring before proceeding. Record any needed relay mappings privately and verify them afterward.

**On the original computer**, confirm the serial as above, then run:

```sh
adb -s 192.0.2.10:5555 tcpip 5555
```

Wait a few seconds. The original connection may briefly show `unauthorized`. Reconnect it explicitly:

```sh
adb disconnect 192.0.2.10:5555
adb connect 192.0.2.10:5555
adb -s 192.0.2.10:5555 shell getprop ro.serialno
adb -s 192.0.2.10:5555 shell getprop service.adb.tcp.port
```

Confirm the expected serial and a runtime port of `5555`. If a stale prompt appears, check its fingerprint. In our test Windows had already reconnected, so we dismissed its redundant prompt before retrying from the Mac.

**On the new computer**, start a fresh connection:

```sh
adb disconnect 192.0.2.10:5555
adb connect 192.0.2.10:5555
```

Leave it open. Complete steps 3 and 4 above. Confirm the clock is visible and advancing, then verify any previously active monitoring and relays.

#### What we verified

- **Fire 7 (2019), Android 9.** Both tablets had `service.adb.tcp.port=5555` and kept the prompt open. Both accepted the Mac with saved approval selected. Windows and macOS independently read the same serial on the first tablet.
- **Portal Go, Android 10.** With USB disconnected, `persist.adb.tcp.port` was `5555` but `service.adb.tcp.port` was empty. The dialog closed within milliseconds even over Android Settings. After the restart both properties read `5555`, the prompt stayed open, Android logged approval and the Mac's key appeared in the saved records. Windows retained access.
- **Likely explanation.** Android 10's dialog checks the runtime property and can close when it receives the retained USB disconnected state. Restarting ADB also changed the runtime property, so the test did not isolate those effects. A later reboot may require repeating this workaround for another new computer. We did not verify saved trust across a reboot. See [upstream issue #51](https://github.com/jxlarrea/portal-root-kiosk-satellite/issues/51) for evidence and source links.

### Portal Go Tailscale recovery and Always-on VPN

On December 18, 2026 the Portal was reachable over local Wi-Fi while Tailscale was offline. Its boot reason was `reboot,crash`. Tailscale had no running process and still had VPN permission. The timing suggests a missed reconnect around the reboot. We could not tell whether it failed to start or stopped later.

**Recover without leaving the clock.** From an authorized computer use the Portal's current LAN address in place of `192.0.2.10`. Check the serial against the private inventory before sending the second command. Tailscale must already be signed in and approved for VPN access.

```sh
adb -s 192.0.2.10:5555 shell getprop ro.serialno
adb -s 192.0.2.10:5555 shell am broadcast --user 0 -n com.tailscale.ipn/.IPNReceiver -a com.tailscale.ipn.CONNECT_VPN
```

Check the current peer in `tailscale status`, ping it with `tailscale ping`, then verify the same serial over its Tailscale ADB address. A successful broadcast alone does not establish connectivity.

**Portal only.** We saved the following Android settings for user 0 and verified them by reading them back. Both VPN settings were originally absent. Tailscale was previously absent from the user battery exemption list.

| Check via the Portal's ADB shell | Expected result |
|---|---|
| `settings --user 0 get secure always_on_vpn_app` | `com.tailscale.ipn` |
| `settings --user 0 get secure always_on_vpn_lockdown` | `0` so a VPN outage does not intentionally block local traffic |
| `dumpsys deviceidle whitelist` | A user entry for `com.tailscale.ipn` |

We restored the tunnel before saving the policy. The clock stayed in front, the same camera process remained active and both network paths responded. No ADB relay mappings were active on the Windows host. The saved values alone do not prove that the running VPN service reloaded the policy or that Meta's firmware will restart the tunnel.

**Next approved reboot only.** Before manually starting anything, check whether Tailscale returns, verify both ADB paths and confirm the clock advances. Follow the existing camera consent and restart procedure. Record any manual intervention separately. If Tailscale stays offline, use the LAN recovery above.

**Rollback to the recorded baseline.** With local access confirmed, remove the device idle exemption using `dumpsys deviceidle whitelist -com.tailscale.ipn` and remove the two saved settings using `settings --user 0 delete secure always_on_vpn_app` and `settings --user 0 delete secure always_on_vpn_lockdown` in the Portal's ADB shell. Recheck the saved values and both access paths.


## Next controlled Fire reboot test

The December 1 migration used the helper’s in-app Test on both tablets. The reboot test is ready for the next approved test window. No automatic restart is scheduled.

1. Start with one Fire tablet. Match its identity and make sure it is plugged into stable power. Have USB access available if the TCP connection drops.
2. Reboot the Fire once after the approved test window starts. Leave Home and Day Clock untouched during boot. Wait up to 60 seconds after the Fire Home screen appears.
3. Confirm Day Clock opens on its own, the weekday, period, date and time fit, and the screen remains awake. Record the Fire build, whether any taps were necessary, and the elapsed time.
4. Restore TCP ADB over USB if needed and confirm the serial. Check Tailscale separately. Repeat with the second Fire after the first passes.
5. If the launch fails, open Day Clock manually so the display returns to service, then use the prior startup setup in the rollback section if needed. Keep Portal reboot behavior outside this test.

## Related upstream work

- [Day Clock fitting and screenshots](https://github.com/peterthevicar/dementiadayclock/issues/4) and [settings-transfer documentation](https://github.com/peterthevicar/dementiadayclock/pull/6)
- [Immortal foreground app after boot](https://github.com/starbrightlab/immortal/issues/275) and [orientation clock layout](https://github.com/starbrightlab/immortal/issues/276)
- [Kiosk Satellite Portal permission correction](https://github.com/jxlarrea/kiosk-satellite/issues/1607) and [Fire Toolbox reports](https://xdaforums.com/t/windows-linux-tool-fire-toolbox-v46-0.3889604/post-90833314) (historical forum reference, automated access denied during the December 13 review)
- Candidate follow-up for Day Clock. Report the Portal export failure and propose Android’s file picker for save and restore, with existing `DayClockPrefs.dat` files still importable. Android 10 scoped storage is a plausible explanation. [Day Clock backup code](https://github.com/peterthevicar/dementiadayclock/blob/master/app/src/main/java/net/salisburys/dayclock/MainActivity.java#L431-L472) · [Android document picker](https://developer.android.com/training/data-storage/shared/documents-files)
- Candidate follow-up for MacroDroid. Disclose that expiring free days can interrupt existing scheduled or boot rules. Request a warning before the rules pause. [MacroDroid listing and support](https://play.google.com/store/apps/details?id=com.arlosoft.macrodroid)
