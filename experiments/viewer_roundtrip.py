"""Reopen a disposable reminder profile across two trusted viewer revisions.

Manual rehearsal only. Requires local Git history, has no profile argument,
and always replaces the sender with a local test sink. No delivery or camera.
"""
from datetime import datetime
from hashlib import sha256
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

OLD = "6e410275e279702ac6747cf027cb874fc8221349"
NEW = "bc2ddb864a5fe0020b7095b9a0b39bbfc954e51f"
HALT = 74
EXTRAS = ("outing_reviews", "nightly_numbers", "manage_numbers")


def offline(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.bind", "subprocess.Popen"):
        raise AssertionError("This rehearsal has no network, listener or external viewer commands")


def probe(phase, interrupted):
    """Called by the parent with a new interpreter and temporary working directory."""
    sys.addaudithook(offline)
    here = Path.cwd()
    sys.path.insert(0, str(here))
    import morning_notice as notice
    import tailnet_viewer as viewer

    home = here.parent / "profile"
    revoked = phase in ("withdraw", "return")
    day = 5 if revoked else 4 if phase == "following" else 3
    now = datetime(2031, 5, day, 9, 5)
    policy = dict(host="viewer.example.ts.net", user=17, login="viewer@example.invalid",
                  addresses={"192.0.2.3": dict(id="phone", images=True, corrections=True),
                             "192.0.2.4": dict(id="laptop", images=True, corrections=True)})
    approval = dict(host=policy["host"], user=17, node="phone", hour=9, zone="America/Los_Angeles",
                    title="AmbientGuardian", body="Your morning report is ready. Tap to read it.",
                    route="/#morning=")

    def identity(address):
        assert address == "192.0.2.3"
        return dict(Node=dict(StableID="phone", User=17), UserProfile=dict(ID=17, LoginName=policy["login"]))

    def sink(subscription, payload, key):
        assert phase in ("seed", "following")
        assert payload == {"web_push": 8030, "notification": {
            "title": approval["title"], "body": approval["body"],
            "navigate": "https://" + policy["host"] + "/#morning=" + now.date().isoformat()}}
        # Refuse a second invocation for the same date even across process loss.
        (home / ("sink-" + now.date().isoformat())).touch(exist_ok=False)
        if phase == "seed" and interrupted:
            os._exit(HALT)  # Simulate losing the response after the durable claim.
        return 201

    ready = phase != "following"
    n = notice.MorningNotice(home, home / "policy.json", identity, lambda day: ready and day == now.date().isoformat(),
                             sender=sink, now=lambda: now)
    assets = viewer.assets()
    modern = here.name == NEW
    assert ("/numbers.js" in assets) == modern
    assert viewer.route("/api/mornings/2031-05-03.txt", True) == "text/plain"
    assert (viewer.route("/api/events/" + "a" * 24 + "/review", True) == viewer.JSON) == modern
    if phase == "seed":
        notice.save(n.policy, policy)
        notice.save(n.approval, approval)
        notice.create_key(n.key)
        browser = home / "synthetic.pem"
        notice.create_key(browser)
        fake = {"endpoint": "https://web.push.apple.com/" + secrets.token_urlsafe(65),
                "keys": {"auth": secrets.token_urlsafe(16), "p256dh": notice.public_key(browser)}}
        assert n.status("phone", {"subscription": fake})["active"]
        assert n.tick() == "accepted"
        return

    if phase == "upgrade":
        assert notice.load(n.policy) == policy
    for device in policy["addresses"].values():
        device.update({name: True for name in EXTRAS})
    if phase == "upgrade":
        notice.save(n.policy, policy)
    if revoked:
        if phase == "withdraw":
            assert notice.load(n.policy) == policy
        del policy["addresses"]["192.0.2.3"]
        if phase == "withdraw":
            notice.save(n.policy, policy)
        assert notice.load(n.policy) == policy and n.status("phone") is None
        assert n.tick() == "not_authorized"
        return
    assert notice.load(n.policy) == policy and notice.load(n.approval) == approval
    assert n.status("laptop") is None
    status = n.status("phone")
    assert status["active"] and status["last_attempt"] == "2031-05-03"
    assert status["last_result"] == ("unknown" if interrupted else "accepted")
    if phase == "following":
        assert n.tick() == "waiting_for_report"
        ready = True
        assert n.tick() == "accepted"
    assert n.tick() == "already_attempted"


def run():
    from experiments import hub_bundle

    if not __debug__ or len(sys.argv) != 1:
        raise ValueError("Run the module with assertions and no arguments")
    for interrupted in (False, True):
        with TemporaryDirectory(prefix="guardian-notice-") as tmp:
            root = Path(tmp).resolve()
            profile = root / "profile"
            profile.mkdir(mode=0o700)
            for revision in (OLD, NEW):
                # Both historical revisions predate the optional camera alerts.
                wanted = hub_bundle.VIEWER_FILES - {"hub/camera_notice.py"}
                if revision == OLD:
                    wanted = wanted - {"hub/web/numbers.js"}
                for name, content in hub_bundle._sources(hub_bundle.ROOT, revision, wanted):
                    target = root / revision / Path(name).relative_to("hub")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as out:
                        out.write(content)

            def step(phase, revision):
                result = subprocess.run(
                    [sys.executable, "-I", "-B", "-c",
                     "import runpy,sys; runpy.run_path(sys.argv[1])['probe'](sys.argv[2], sys.argv[3]=='1')",
                     str(Path(__file__).resolve()), phase, str(int(interrupted))],
                    cwd=root / revision, timeout=25)
                assert result.returncode == (HALT if interrupted and phase == "seed" else 0)
                return {p.name: sha256(p.read_bytes()).digest() for p in profile.iterdir()}

            initial = step("seed", OLD)
            updated = step("upgrade", NEW)
            assert set(initial) == set(updated)
            assert {k for k in initial if updated[k] != initial[k]} == {"policy.json"}
            assert step("rollback", OLD) == updated
            assert step("reopen", NEW) == updated
            next_day = step("following", NEW)
            assert next_day.keys() - updated.keys() == {"sink-2031-05-04"}
            assert {k for k in updated if next_day[k] != updated[k]} == {"subscription.json"}
            withdrawn = step("withdraw", NEW)
            assert set(withdrawn) == set(next_day)
            assert {k for k in next_day if withdrawn[k] != next_day[k]} == {"policy.json"}
            assert step("return", OLD) == withdrawn
        print("Interrupted claim" if interrupted else "Accepted claim",
              "survived upgrade, rollback and reopen. One simulated send per approved day. Revocation held.")


if __name__ == "__main__":
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    run()
