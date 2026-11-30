"""Sample resource use of one experiment package and the unchanged clock."""
import argparse
import json
import math
import os
import re
import statistics
import subprocess
import time


def describe(values):
    if not values:
        return None
    return {"n": len(values), "median": statistics.median(values),
            "p95": sorted(values)[math.ceil(.95 * len(values)) - 1], "max": max(values)}


def render_counts(text):
    epoch = re.search(r"^Stats since:\s+(\d+)ns", text, re.M)
    frames = re.search(r"^Total frames rendered:\s+(\d+)", text, re.M)
    jank = re.search(r"^Janky frames:\s+(\d+)", text, re.M)
    hist = re.search(r"^HISTOGRAM:\s+(.+)$", text, re.M)
    if not (epoch and frames and jank and hist):
        return None
    return (epoch[1], int(frames[1]), int(jank[1]),
            {int(ms): int(n) for ms, n in re.findall(r"(\d+)ms=(\d+)", hist[1])})


def render_delta(start, end):
    if not start or not end or start[0] != end[0] or start[3].keys() != end[3].keys():
        return None
    frames, jank = end[1] - start[1], end[2] - start[2]
    buckets = {ms: end[3][ms] - n for ms, n in start[3].items()}
    if min([frames, jank, *buckets.values()]) < 0:
        return None
    result = {"rendered": frames, "platform_janky": jank, "histogram_samples": sum(buckets.values())}
    for pct in [50, 95]:
        target = math.ceil(result["histogram_samples"] * pct / 100)
        seen = 0
        result["p%d_bucket_ms" % pct] = None
        for ms, count in sorted(buckets.items()):
            seen += count
            if target > 0 and seen >= target:
                result["p%d_bucket_ms" % pct] = ms
                break
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adb", default="adb")
    p.add_argument("--serial", default=os.environ.get("AG_SERIAL"))
    p.add_argument("--package", choices=["com.qayshp.ambientguardian.lab",
                                         "com.qayshp.ambientguardian.node"],
                   default="com.qayshp.ambientguardian.lab")
    p.add_argument("--seconds", type=int, default=75)
    p.add_argument("--interval", type=int, default=15)
    a = p.parse_args()
    if not a.serial or a.seconds < 1 or a.interval < 1:
        p.error("Supply an explicit serial and positive duration and interval")
    packages = {"lab_or_node": a.package, "clock": "net.salisburys.dayclock"}

    def shell(command):
        result = subprocess.run([a.adb, "-s", a.serial, "shell", command],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=20, text=True, errors="replace")
        if result.returncode:
            raise RuntimeError("Device probe failed")
        return result.stdout

    template = r"""
for pkg in PACKAGES; do
  p=$(pidof "$pkg" | cut -d ' ' -f1)
  if [ -n "$p" ]; then
    echo "proc $pkg $(cat /proc/$p/stat 2>/dev/null)"
    echo "pss $pkg $(dumpsys meminfo "$pkg" | grep -m1 -E 'TOTAL( PSS)?:[ ]+[0-9]')"
  fi
done
head -1 /proc/stat
grep -m1 '^MemAvailable:' /proc/meminfo
dumpsys battery | grep -E 'level:|temperature:'
dumpsys thermalservice | sed -n '/^Thermal Status:/p; /^Current temperatures from HAL:/,/^Current cooling devices from HAL:/ { /mType=0,/p; }'
dumpsys activity activities | grep -m1 mResumedActivity | grep -o 'net.salisburys.dayclock' | head -1
true
"""
    command = template.replace("PACKAGES", " ".join(packages.values()))
    gfx_command = ("dumpsys gfxinfo net.salisburys.dayclock | "
                   "grep -E '^Stats since:|^Total frames rendered:|^Janky frames:|^HISTOGRAM:'")
    def snapshot_render():
        try:
            return render_counts(shell(gfx_command))
        except (RuntimeError, subprocess.TimeoutExpired):
            return None
    render_start = snapshot_render()
    rows = []
    failures = 0
    stop = time.monotonic() + a.seconds
    while True:
        try:
            result = shell(command)
            row = {"clock_resumed": "net.salisburys.dayclock" in result.splitlines()}
            aggregate = re.search(r"^cpu\s+([\d ]+)", result, re.M)
            row["ticks"] = sum(map(int, aggregate[1].split()[:8])) if aggregate else None
            for name, pkg in packages.items():
                pattern = r"^proc " + re.escape(pkg) + r" (\d+) \(.*\) (.*)$"
                proc = re.search(pattern, result, re.M)
                if proc:
                    fields = proc[2].split()  # index 0 is proc stat field 3
                    row[name + "_id"] = (proc[1], fields[19])
                    row[name + "_ticks"] = int(fields[11]) + int(fields[12])
                pss = re.search(r"^pss " + re.escape(pkg) + r"\s+TOTAL(?: PSS)?:\s+(\d+)", result, re.M)
                if pss:
                    row[name + "_pss_kib"] = int(pss[1])
            for name, pattern, scale in (("available_kib", r"MemAvailable:\s+(\d+)", 1),
                                         ("battery_pct", r"\blevel:\s+([\d]+)", 1),
                                         ("battery_deg_c", r"temperature:\s+(-?\d+)", .1),
                                         ("thermal_status", r"Thermal Status:\s+(\d+)", 1)):
                value = re.search(pattern, result)
                if value:
                    row[name] = round(int(value[1]) * scale, 2)
            cpu_temps = re.findall(r"Temperature\{mValue=([\d.]+), mType=0,", result)
            if cpu_temps:
                row["hottest_reported_cpu_deg_c"] = max(map(float, cpu_temps))
            rows.append(row)
        except (RuntimeError, subprocess.TimeoutExpired):
            failures += 1
            rows.append({})
        remaining = stop - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(remaining, a.interval))
    out = {"attempts": len(rows), "probe_failures": failures,
           "clock_resumed_samples": sum(r.get("clock_resumed", False) for r in rows),
           "clock_render_delta": render_delta(render_start, snapshot_render())}
    for name in packages:
        cpu = []
        restarts = 0
        for old, new in zip(rows, rows[1:]):
            if old.get(name + "_id") and new.get(name + "_id"):
                if old[name + "_id"] != new[name + "_id"]:
                    restarts += 1
                elif new.get("ticks") and old.get("ticks") and new["ticks"] > old["ticks"]:
                    used = new[name + "_ticks"] - old[name + "_ticks"]
                    cpu.append(round(100 * used / (new["ticks"] - old["ticks"]), 2))
        out[name + "_pct_all_online_cpu_ticks"] = describe(cpu)
        out[name + "_sampled_identity_changes"] = restarts
        out[name + "_present_samples"] = sum(name + "_id" in r for r in rows)
    for key in ["clock_pss_kib", "lab_or_node_pss_kib", "available_kib", "battery_pct",
                "battery_deg_c", "thermal_status", "hottest_reported_cpu_deg_c"]:
        out[key] = describe([r[key] for r in rows if key in r])
    print(json.dumps(out, sort_keys=True))


if __name__ == "__main__":
    main()
