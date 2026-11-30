<#
Read-only API 28/29 inventory. The explicit serial stays local. The remote
filters discard other applications, camera-client history, and identifiers.
#>
param(
    [Parameter(Mandatory)][string]$Serial,
    [string]$Adb = 'adb'
)
$ErrorActionPreference = 'Stop'
$probe = @'
for p in ro.product.model ro.product.device ro.board.platform ro.build.version.release ro.build.version.name ro.build.version.sdk ro.product.cpu.abilist; do
  echo "$p=$(getprop $p)"
done
echo "possible_cpu=$(cat /sys/devices/system/cpu/possible)"
echo "online_cpu=$(cat /sys/devices/system/cpu/online)"
printf 'max_khz_by_cpu='; cat /sys/devices/system/cpu/cpu*/cpufreq/cpuinfo_max_freq 2>/dev/null | tr '\n' ' '; echo
grep -E '^MemTotal:|^MemAvailable:' /proc/meminfo
df -k /data | tail -1 | awk '{print "data_kib_total=" $2 ", available=" $4}'
wm size
wm density
dumpsys input 2>/dev/null | grep -m1 SurfaceOrientation
echo "auto_rotate=$(settings get system accelerometer_rotation)"
dumpsys package net.salisburys.dayclock | grep -m1 versionName
if dumpsys activity activities 2>/dev/null | grep mResumedActivity | grep -q 'net.salisburys.dayclock/.MainActivity'; then
  echo 'day_clock_resumed=yes'
else
  echo 'day_clock_resumed=no_or_unavailable'
fi
dumpsys meminfo net.salisburys.dayclock | grep -m1 -E 'TOTAL( PSS)?:[ ]+[0-9]+'
for pkg in com.qayshp.ambientguardian.node com.qayshp.ambientguardian.lab; do
  if pm path "$pkg" 2>/dev/null | grep -q '^package:'; then installed=yes; else installed=no; fi
  if [ -n "$(pidof "$pkg" 2>/dev/null)" ]; then running=yes; else running=no; fi
  echo "$pkg installed=$installed process_running=$running"
done
if dumpsys package com.qayshp.ambientguardian.node | grep -q 'android.permission.CAMERA: granted=true'; then
  echo 'guardian_node_camera_grant_reported=yes'
else
  echo 'guardian_node_camera_grant_reported=no'
fi
dumpsys battery | grep -E 'AC powered:|USB powered:|level:|temperature:'
dumpsys SurfaceFlinger 2>/dev/null | grep -m1 'GLES:'
lshal 2>/dev/null | grep -oE 'android.hardware.(neuralnetworks|camera.provider)@[0-9.]+::(IDevice|ICameraProvider)/[^ ]+' | sort -u
dumpsys media.camera 2>/dev/null | awk '
  /^Number of camera devices:/ { print }
  /^== Camera HAL device .* static information:/ {
      camera=$5; mode=""; print "camera " camera; next
  }
  /android.lens.facing |android.sensor.orientation |android.info.supportedHardwareLevel / {
      key=$1; if (getline && $1 ~ /^\[(FRONT|BACK|EXTERNAL|LIMITED|LEGACY|FULL|[0-9]+)/)
          print camera, key, $0
      mode=""; next
  }
  /android.scaler.availableStreamConfigurations / { mode="streams"; next }
  mode=="streams" && $1 ~ /^\[[0-9]+$/ {
      if ($4=="OUTPUT" && $1 ~ /^\[(33|34|35)$/) {
          fmt=$1; gsub(/\[/,"",fmt)
          print camera, "output format", fmt, $2 "x" $3
      }
      next
  }
  { mode="" }
'
'@
& $Adb -s $Serial shell ($probe -replace "`r", '') 2>$null
if ($LASTEXITCODE -ne 0) { throw 'Device inventory command failed on the specified connection.' }
