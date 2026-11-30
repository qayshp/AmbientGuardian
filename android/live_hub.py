"""Attach bounded Android GuardianHub to already-running, consented GuardianNodes. Never starts cameras."""
import argparse
import os
from fixture_pair import LAB, run, summary, bench_args, claim_lab, release_lab
import json

NODE = "com.qayshp.ambientguardian.node"


def pair(adb, sender, hub, name):
    # ADB is already authorized on both devices. Caller chooses serials on trusted encrypted links.
    token = run(adb, sender, "exec-out", "run-as", NODE, "cat", "files/node-token").strip()
    if len(token) != 43 or not all(chr(b).isalnum() or b in b"-_" for b in token):
        raise RuntimeError("Start and approve the named GuardianNode before pairing")
    if run(adb, hub, "shell", "run-as", LAB, "ls", "files/"+name, check=False).strip() == ("files/"+name).encode():
        raise RuntimeError("Existing lab pairing would be overwritten; finish the active trial first")
    run(adb, hub, "shell", "run-as "+LAB+" sh -c 'mkdir -p files && cat >files/"+name+"'", data=token)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--adb", default="adb")
    p.add_argument("--node", default=os.environ.get("AG_NODE_SERIAL"))
    p.add_argument("--hub", default=os.environ.get("AG_HUB_SERIAL"))
    p.add_argument("--local-only", action="store_true", help="Run inference beside the capture APK on the selected hub device, without a network relay")
    p.add_argument("--with-own", action="store_true", help="Also poll the hub device's separately started GuardianNode")
    p.add_argument("--seconds", type=int, default=30)
    p.add_argument("--interval-ms", type=int, default=2000)
    p.add_argument("--backend", choices=["hog","nanodet"], default="nanodet")
    args = p.parse_args()
    if not args.hub: p.error("Choose an authorized hub serial")
    if args.local_only:
        if args.with_own: p.error("Choose --local-only or --with-own")
        args.node = args.hub
    elif not args.node or args.node == args.hub:
        p.error("Choose separate endpoints or pass --local-only for inference on one device")
    if not 1 <= args.seconds <= 86400: p.error("seconds must be between 1 and 86400")
    local = None
    reverse = False
    paired = []
    claim_lab(args.adb,args.hub)
    try:
        pair(args.adb,args.node,args.hub,"remote-token"); paired.append("remote-token")
        if args.with_own:
            pair(args.adb,args.hub,args.hub,"own-token"); paired.append("own-token")
        port = 18774
        if not args.local_only:
            local = run(args.adb,args.node,"forward","--no-rebind","tcp:0","tcp:18774").decode().strip()
            if not local.isdigit(): raise RuntimeError("No loopback relay allocated")
            run(args.adb,args.hub,"reverse","--no-rebind","tcp:18775","tcp:"+local)
            reverse = True
            port = 18775
        task = bench_args("dual-cameras" if args.with_own else "hub", args.seconds,
                          args.interval_ms,port,"walk.jpg",args.backend,0)
        print(json.dumps(summary(run(args.adb,args.hub,*task)),sort_keys=True))
    finally:
        if reverse: run(args.adb,args.hub,"reverse","--remove","tcp:18775",check=False)
        if local and local.isdigit(): run(args.adb,args.node,"forward","--remove","tcp:"+local,check=False)
        for name in paired:
            run(args.adb,args.hub,"shell","run-as",LAB,"rm","-f","files/"+name,check=False)
        release_lab(args.adb,args.hub)


if __name__ == "__main__":
    main()
