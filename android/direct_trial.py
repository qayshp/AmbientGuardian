"""Direct, pinned Wi-Fi HTTPS. ADB is the private setup/control channel only."""
import argparse
import base64
import ipaddress
import json
import os
import re
import subprocess
import time

from fixture_pair import LAB, bench_args, claim_lab, release_lab, run, summary


def wifi_address(adb, serial):
    result = run(adb, serial, "shell", "ip", "-4", "-o", "addr", "show", "dev", "wlan0")
    match = re.search(rb"\binet ([0-9.]+/[0-9]+) ", result)
    if not match:
        raise RuntimeError("No WLAN IPv4 address on selected device")
    return ipaddress.ip_interface(match[1].decode())


def private_file(adb, serial, name, data):
    # The Windows ADB client can truncate binary stdin. Keep the pipe ASCII.
    cmd = f"run-as {LAB} sh -c 'mkdir -p files && base64 -d > files/{name}'"
    run(adb, serial, "shell", cmd, data=base64.b64encode(data) + b"\n")
    if run(adb, serial, "exec-out", "run-as", LAB, "cat", f"files/{name}") != data:
        raise RuntimeError("Private pairing file did not round-trip")

def listening(adb, serial, port):
    # Fire's netstat abbreviates long (IPv4-mapped IPv6) addresses. The app itself
    # verifies the private WLAN address before bind; the client verifies its exact cert.
    suffix = f":{port}".encode()
    rows = run(adb, serial, "shell", "netstat", "-lnt").splitlines()
    for line in rows:
        fields = line.split()
        if len(fields) >= 6 and fields[3].endswith(suffix) and b"LISTEN" in fields[5:]:
            return True
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--node", default=os.environ.get("AG_NODE_SERIAL"))
    parser.add_argument("--hub", default=os.environ.get("AG_HUB_SERIAL"))
    parser.add_argument("--seconds", type=int, default=20)
    parser.add_argument("--dual", action="store_true", help="also analyze a separately produced local cat fixture")
    parser.add_argument("--started-camera", action="store_true",
                        help="pair with an already authorized, manually started direct HTTPS camera; never starts it")
    args = parser.parse_args()
    if not args.node or not args.hub or args.node == args.hub or not 2 <= args.seconds <= 86355:
        parser.error("Supply two distinct device serials and a duration of 2–86355 seconds")
    adb, node, hub = args.adb, args.node, args.hub
    source_address, hub_address = wifi_address(adb, node), wifi_address(adb, hub)
    if source_address.network != hub_address.network or source_address.ip == hub_address.ip:
        raise SystemExit("This trial requires distinct devices on the same private Wi-Fi subnet")
    port = 18778
    app = "com.qayshp.ambientguardian.node" if args.started_camera else LAB
    source = None
    paired = []
    claimed = []
    options = bench_args("dual-loopback" if args.dual else "hub", args.seconds, 2000, port,
                         "chelsea.jpg", "nanodet", 0)
    options[-1:-1] = ["-e", "wifi_peer", str(source_address.ip)]
    try:
        for device in ([hub] if args.started_camera else [node, hub]):
            claim_lab(adb, device)
            claimed.append(device)
        for filename in ("direct-token", "remote-public.der"):
            present = run(adb, hub, "shell", "run-as", LAB, "ls", f"files/{filename}", check=False)
            if present.strip() == f"files/{filename}".encode():
                raise RuntimeError("Private direct-pairing slot is already in use")
        if not args.started_camera:
            if listening(adb, node, port):
                raise RuntimeError("Direct trial port is already in use")
            cmd = bench_args("source", args.seconds + 45, 500, port, "walk.jpg", "hog", 0)
            cmd[-1:-1] = ["-e", "wifi_bind", str(source_address.ip), "-e", "wifi_allow", str(hub_address.ip)]
            source = subprocess.Popen([adb, "-s", node, *cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if source and source.poll() is not None:
                raise RuntimeError("Fixture publisher exited before opening its TLS listener")
            if listening(adb, node, port):
                break
            time.sleep(.3)
        else:
            raise RuntimeError("The node did not open its pinned Wi-Fi HTTPS listener")
        der = run(adb, node, "exec-out", "run-as", app, "cat", "files/node-public.der")
        key = run(adb, node, "exec-out", "run-as", app, "cat", "files/node-token").strip()
        if not 256 < len(der) < 8192 or not re.fullmatch(rb"[A-Za-z0-9_-]{43}", key):
            raise RuntimeError("Invalid private pairing material")
        for filename, data in (("direct-token", key), ("remote-public.der", der)):
            paired.append(filename)
            private_file(adb, hub, filename, data)
        if not args.started_camera:
            # Change just the pinned certificate's signature in a fixture-only negative control.
            private_file(adb, hub, "remote-public.der", der[:-1] + bytes([der[-1] ^ 1]))
            probe_options = options.copy()
            probe_options[probe_options.index("seconds") + 1] = "2"
            refusal = run(adb, hub, *probe_options)
            if b"tls_verification_failed" not in refusal:
                result_error = re.search(rb"INSTRUMENTATION_RESULT: error=([A-Za-z.]+)(?:: ([a-z_]+))?", refusal)
                detail = result_error.group(0).decode().partition("error=")[2] if result_error else "unexpected_result"
                raise RuntimeError("The unpaired certificate did not produce a verified TLS refusal (" + detail + ")")
            private_file(adb, hub, "remote-public.der", der)
        result = summary(run(adb, hub, *options))
        if not result.get("remote", {}).get("processed"):
            raise RuntimeError("No usable remote result")
        report = {"hub": result, "transport": "direct-wifi-pinned-tls",
                  "token_refusal_verified": True, "pin_refusal_verified": not args.started_camera}
        if source is not None:
            try:
                publisher_stdout, _ = source.communicate(timeout=50)
            except subprocess.TimeoutExpired:
                raise RuntimeError("Fixture publisher did not finish on time") from None
            report["node"] = summary(publisher_stdout)
        print(json.dumps(report), flush=True)
    finally:
        for filename in paired:
            run(adb, hub, "shell", "run-as", LAB, "rm", "-f", f"files/{filename}", check=False)
        try:
            if source is not None and source.poll() is None:
                run(adb, node, "shell", "am", "force-stop", LAB, check=False)
                try:
                    source.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    # Instrumentation can start after the first force-stop.
                    run(adb, node, "shell", "am", "force-stop", LAB, check=False)
                    source.kill()
                    source.communicate()
        finally:
            for device in claimed:
                release_lab(adb, device)


if __name__ == "__main__":
    main()
