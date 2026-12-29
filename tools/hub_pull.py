"""Fetch one public GuardianHub candidate. No credentials, extraction or execution.

Run from a trusted checkout with Python 3.12. The caller schedules checks and
owns the private destination. An Actions digest is NOT release authorization.
"""
import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
from http.client import HTTPSConnection, HTTPException
import io
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import time
from zipfile import BadZipFile, ZipFile, ZIP_STORED

from experiments import hub_bundle

REPO = "qayshp/AmbientGuardian"
REPO_ID = 1477710310
WORKFLOW = 436153988
PATH = ".github/workflows/guardianhub.yml"
API = "api.github.com"
SOURCE = "codeload.github.com"
LIMIT = 2 * 1024 * 1024
JOBS = {"Photo regressions on ubuntu-24.04": "ubuntu-24.04",
        "Photo regressions on windows-2025": "windows-2025",
        "Build and verify hub candidate": "windows-2025"}


class Hold(Exception):
    """Only constant reason codes are safe for diagnostics."""


def require(ok, reason):
    if not ok:
        raise Hold(reason)


def read(host, path, limit):
    """Only fixed GitHub origins. No redirects, proxy credentials or saved headers."""
    require(host in (API, SOURCE) and path.startswith("/"), "origin")
    request = HTTPSConnection(host, timeout=15)
    try:
        started = time.monotonic()
        request.request("GET", path, headers={"User-Agent": "GuardianHub-candidate/1"})
        response = request.getresponse()
        require(response.status == 200, "api-or-network")
        require(response.getheader("Content-Encoding", "identity") == "identity", "encoding")
        parts = []
        remaining = limit
        while True:
            require(time.monotonic() - started < 60, "timeout")
            data = response.read1(min(remaining + 1, 65536))
            if not data:
                break
            remaining -= len(data)
            require(remaining >= 0, "download-size")
            parts.append(data)
        require(response.getheader("Content-Length") in (None, str(limit - remaining)), "short-read")
        return b"".join(parts)
    finally:
        request.close()


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "ambiguous-json")
    return result


def api(path):
    return json.loads(read(API, f"/repos/{REPO}/{path}", LIMIT).decode("utf8"),
                      object_pairs_hook=unique)


def main_sha():
    ref = api("git/ref/heads/main")
    sha = ref["object"]["sha"]
    require(ref["ref"] == "refs/heads/main" and ref["object"]["type"] == "commit"
            and re.fullmatch("[a-f0-9]{40}", sha), "main")
    return sha


def positive(value):
    return type(value) is int and value > 0


def valid_run(run, sha):
    require(run["repository"]["id"] == run["head_repository"]["id"] == REPO_ID
            and run["workflow_id"] == WORKFLOW and run["path"] == PATH
            and run["event"] == "push" and run["head_branch"] == "main"
            and run["head_sha"] == sha and positive(run["id"])
            and positive(run["run_attempt"]), "wrong-build")
    require(run["status"] == "completed" and run["conclusion"] == "success", "checks-not-green")
    return run["id"], run["run_attempt"]


def jobs_passed(run, attempt, sha, *, with_viewer=False):
    response = api(f"actions/runs/{run}/attempts/{attempt}/jobs?per_page=100")
    rows = response["jobs"]
    require(len(rows) == response["total_count"] == len(JOBS)
            and {row["name"] for row in rows} == JOBS.keys(), "required-jobs")
    for row in rows:
        require(row["status"] == "completed" and row["conclusion"] == "success"
                and row["head_sha"] == sha and row["run_id"] == run
                and row["run_attempt"] == attempt and row["labels"] == [JOBS[row["name"]]]
                and row["runner_group_name"] == "GitHub Actions", "job-context")
        # Job success alone can include skipped steps.
        needed = ({"Check isolated hub package", "Upload exact hub candidate",
                   "Build and exercise Windows dashboard", "Upload Windows candidate"}
                  if row["name"] == "Build and verify hub candidate" else
                  {"Test GuardianHub with public photos, simulated camera failures and offline notices"})
        if with_viewer and row["name"] == "Build and verify hub candidate":
            needed.update({"Export optional viewer", "Prepare viewer environment",
                           "Check isolated viewer against hub", "Upload viewer candidate"})
        passed = {s["name"] for s in row["steps"] if s["conclusion"] == "success"}
        require(needed <= passed, "missing-step")


@dataclass(frozen=True)
class Candidate:
    revision: str
    pull: int
    run: int
    attempt: int
    artifact: int
    sha256: str
    size: int
    expires: str
    windows_artifact: int
    windows_sha256: str


@dataclass(frozen=True)
class WithViewer(Candidate):
    viewer_artifact: int
    viewer_sha256: str
    viewer_size: int
    viewer_expires: str


def artifact(rows, name, run, sha):
    matches = [r for r in rows if r["name"] == name]
    require(len(matches) == 1, "artifact-count")
    row = matches[0]
    origin = row["workflow_run"]
    require(origin["head_sha"] == sha and origin["head_branch"] == "main"
            and origin["repository_id"] == origin["head_repository_id"] == REPO_ID
            and origin["id"] == run and positive(row["id"]) and positive(row["size_in_bytes"])
            and re.fullmatch(r"sha256:[a-f0-9]{64}", row["digest"]), "artifact-context")
    require(row["expired"] is False and datetime.fromisoformat(row["expires_at"]) > now(),
            "expired")
    return row


def now():
    return datetime.now(timezone.utc)


def discover(*, with_viewer=False):
    sha = main_sha()
    # Require a merged pull whose exact result landed on this repository's main.
    pulls = api(f"commits/{sha}/pulls?per_page=100")
    merged = [p for p in pulls if p["merged_at"] and p["merge_commit_sha"] == sha
              and p["base"]["ref"] == "main" and p["base"]["repo"]["id"] == REPO_ID]
    require(len(pulls) < 100 and len(merged) == 1 and positive(merged[0]["number"]), "no-merge")
    response = api(f"actions/workflows/{WORKFLOW}/runs?event=push&branch=main&head_sha={sha}")
    require(response["total_count"] == len(response["workflow_runs"]) == 1, "no-unique-build")
    run, attempt = valid_run(response["workflow_runs"][0], sha)
    jobs_passed(run, attempt, sha, with_viewer=with_viewer)
    result = api(f"actions/runs/{run}/artifacts?per_page=100")
    rows = result["artifacts"]
    require(len(rows) == result["total_count"], "partial-list")
    source = artifact(rows, f"guardianhub-{sha}-{attempt}.zip", run, sha)
    win = artifact(rows, f"guardianhub-win-x64-{sha}-{attempt}.zip", run, sha)
    require(source["id"] != win["id"] and source["size_in_bytes"] <= 17 * 1024 * 1024,
            "artifact-metadata")
    hub = Candidate(sha, merged[0]["number"], run, attempt, source["id"], source["digest"][7:],
                    source["size_in_bytes"], source["expires_at"], win["id"], win["digest"][7:])
    if not with_viewer:
        return hub
    viewer = artifact(rows, f"guardianviewer-{sha}-{attempt}.zip", run, sha)
    require(viewer["id"] not in {hub.artifact, hub.windows_artifact}
            and viewer["size_in_bytes"] <= 17 * 1024 * 1024, "artifact-metadata")
    return WithViewer(**asdict(hub), viewer_artifact=viewer["id"], viewer_sha256=viewer["digest"][7:],
                      viewer_size=viewer["size_in_bytes"], viewer_expires=viewer["expires_at"])


def source_archive(offer):
    # An anonymous public source export is untrusted input. Never import its builder.
    return read(SOURCE, f"/{REPO}/zip/{offer.revision}", hub_bundle.MAX_SOURCE_BYTES)


def fetch(offer, raw=None):
    raw = source_archive(offer) if raw is None else raw
    data = hub_bundle.from_source_archive(offer.revision, raw)
    require(len(data) == offer.size and sha256(data).hexdigest() == offer.sha256, "digest-mismatch")
    return data


def filename(offer, *, viewer=False):
    if viewer:
        return f"guardianviewer-{offer.revision}-{offer.viewer_sha256}.zip"
    return f"guardianhub-{offer.revision}-{offer.sha256}.zip"


def cached_bytes(offer, folder, viewer):
    file = folder / filename(offer, viewer=viewer)
    size = offer.viewer_size if viewer else offer.size
    digest = offer.viewer_sha256 if viewer else offer.sha256
    require(not file.is_symlink() and file.is_file() and file.stat().st_size == size, "cache-conflict")
    with file.open("rb") as stream:
        data = stream.read(size + 1)
    require(len(data) == size and sha256(data).hexdigest() == digest, "cache-conflict")
    return data


def cache(offer, folder):
    """Every file is immutable. Only a successful paired result establishes a complete pair."""
    require(folder.is_dir() and folder.resolve() == folder.absolute(), "cache-path")
    paired = isinstance(offer, WithViewer)
    targets = {"hub": folder / filename(offer)}
    if paired:
        targets["viewer"] = folder / filename(offer, viewer=True)
    missing = {}
    for component, target in targets.items():
        if target.exists() or target.is_symlink():
            cached_bytes(offer, folder, component == "viewer")
        else:
            missing[component] = target
    if not missing:
        require(discover(with_viewer=paired) == offer, "superseded")
        return "already-cached"
    if paired:
        # Rebuild both from one public snapshot, even for a partially populated cache.
        raw = source_archive(offer)
        data = {"hub": fetch(offer, raw)}
        viewer = hub_bundle.from_source_archive(offer.revision, raw, viewer=True)
        require(len(viewer) == offer.viewer_size and sha256(viewer).hexdigest() == offer.viewer_sha256,
                "viewer-digest-mismatch")
        data["viewer"] = viewer
    else:
        data = {"hub": fetch(offer)}
    staged = {}
    try:
        for component, target in missing.items():
            with NamedTemporaryFile(dir=folder, delete=False) as out:
                staged[target] = Path(out.name)
                out.write(data[component])
                out.flush()
                os.fsync(out.fileno())
        require(discover(with_viewer=paired) == offer, "superseded")
        for target, temporary in staged.items():
            # link() refuses collisions. A later interruption can leave one valid component.
            os.link(temporary, target)
        for component in targets:
            cached_bytes(offer, folder, component == "viewer")
    finally:
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)
    return "cached"


def inventory_digest(offer, folder, *, viewer=False):
    """Compare runtime content across CI revisions, independent of commit metadata."""
    data = cached_bytes(offer, folder, viewer)
    wanted = sorted(hub_bundle.VIEWER_FILES if viewer else hub_bundle.FILES)
    with ZipFile(io.BytesIO(data)) as z:
        # A prior cache hit need not have been built by this version of the
        # checker. Derive the inventory from the bytes using today's allowlist.
        require(z.namelist() == wanted + [hub_bundle.INVENTORY]
                and all(i.compress_type == ZIP_STORED and i.flag_bits == 0
                        and i.file_size == i.compress_size > 0 for i in z.infolist())
                and sum(z.getinfo(k).file_size for k in wanted) <= hub_bundle.MAX_BYTES
                and z.getinfo(hub_bundle.INVENTORY).file_size <= 65536, "inventory-format")
        rebuilt = hub_bundle._bundle(offer.revision, ((k, z.read(k)) for k in wanted), viewer=viewer)
        require(rebuilt == data, "inventory-mismatch")
        rows = json.loads(z.read(hub_bundle.INVENTORY))["files"]
    return sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def comparison_inputs(args):
    """Require a complete baseline for the selected host before going online."""
    if args.compare_hub is None and args.compare_viewer is None:
        return {}
    expected = {"hub": args.compare_hub}
    if args.with_viewer:
        expected["viewer"] = args.compare_viewer
    require(args.cache is not None and (args.with_viewer or args.compare_viewer is None)
            and all(value and re.fullmatch(r"[0-9a-f]{64}", value) for value in expected.values()),
            "comparison-inputs")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--cache", type=Path, help="Existing private directory on a hard-link capable filesystem")
    parser.add_argument("--with-viewer", action="store_true", help="Require the matching optional viewer")
    parser.add_argument("--compare-hub", metavar="SHA256", help="Last healthy hub inventory_sha256")
    parser.add_argument("--compare-viewer", metavar="SHA256", help="Last healthy viewer_inventory_sha256")
    args = parser.parse_args()
    try:
        baseline = comparison_inputs(args)
        offer = discover(with_viewer=args.with_viewer)
        result = cache(offer, args.cache) if args.cache else "available"
        info = dict(state=result, candidate=asdict(offer), authorized=False)
        if args.cache:
            current = {"hub": inventory_digest(offer, args.cache)}
            info["inventory_sha256"] = current["hub"]
            if args.with_viewer:
                current["viewer"] = inventory_digest(offer, args.cache, viewer=True)
                info["viewer_inventory_sha256"] = current["viewer"]
            if baseline:
                changed = [name for name in current if current[name] != baseline[name]]
                info["payload_comparison"] = {"unchanged": not changed, "changed_components": changed}
        print(json.dumps(info))
    except (Hold, ValueError, TypeError, KeyError, IndexError, OSError, HTTPException, BadZipFile, RecursionError, OverflowError) as exc:
        print(json.dumps(dict(state="held", reason=str(exc) if isinstance(exc, Hold)
                              else "unavailable-or-invalid", authorized=False)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
