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
from zipfile import BadZipFile, ZipFile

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


def jobs_passed(run, attempt, sha):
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


def discover():
    sha = main_sha()
    # Require a merged pull whose exact result landed on this repository's main.
    pulls = api(f"commits/{sha}/pulls?per_page=100")
    merged = [p for p in pulls if p["merged_at"] and p["merge_commit_sha"] == sha
              and p["base"]["ref"] == "main" and p["base"]["repo"]["id"] == REPO_ID]
    require(len(pulls) < 100 and len(merged) == 1 and positive(merged[0]["number"]), "no-merge")
    response = api(f"actions/workflows/{WORKFLOW}/runs?event=push&branch=main&head_sha={sha}")
    require(response["total_count"] == len(response["workflow_runs"]) == 1, "no-unique-build")
    run, attempt = valid_run(response["workflow_runs"][0], sha)
    jobs_passed(run, attempt, sha)
    result = api(f"actions/runs/{run}/artifacts?per_page=100")
    rows = result["artifacts"]
    require(len(rows) == result["total_count"], "partial-list")
    source = artifact(rows, f"guardianhub-{sha}-{attempt}.zip", run, sha)
    win = artifact(rows, f"guardianhub-win-x64-{sha}-{attempt}.zip", run, sha)
    require(source["id"] != win["id"] and source["size_in_bytes"] <= 17 * 1024 * 1024,
            "artifact-metadata")
    return Candidate(sha, merged[0]["number"], run, attempt, source["id"], source["digest"][7:],
                     source["size_in_bytes"], source["expires_at"], win["id"], win["digest"][7:])


def fetch(offer):
    # An anonymous public source export is untrusted input. Never import its builder.
    raw = read(SOURCE, f"/{REPO}/zip/{offer.revision}", hub_bundle.MAX_SOURCE_BYTES)
    data = hub_bundle.from_source_archive(offer.revision, raw)
    require(len(data) == offer.size and sha256(data).hexdigest() == offer.sha256, "digest-mismatch")
    return data


def filename(offer):
    return f"guardianhub-{offer.revision}-{offer.sha256}.zip"


def cache(offer, folder):
    """Create one content-addressed file in a caller-owned local folder. No writer contact."""
    require(folder.is_dir() and folder.resolve() == folder.absolute(), "cache-path")
    target = folder / filename(offer)
    if target.exists() or target.is_symlink():
        require(not target.is_symlink() and target.is_file() and target.stat().st_size == offer.size,
                "cache-conflict")
        with target.open("rb") as stream:
            require(sha256(stream.read(offer.size + 1)).hexdigest() == offer.sha256, "cache-conflict")
        return "already-cached"
    data = fetch(offer)
    out = NamedTemporaryFile(dir=folder, delete=False)
    temporary = Path(out.name)
    try:
        with out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        require(discover() == offer, "superseded")
        # Only publish complete bytes. link() refuses collisions, including racing writers.
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return "cached"


def inventory_digest(offer, folder):
    """Compare runtime content across CI revisions, independent of commit metadata."""
    file = folder / filename(offer)
    with file.open("rb") as stream:
        data = stream.read(offer.size + 1)
    require(len(data) == offer.size and sha256(data).hexdigest() == offer.sha256, "cache-conflict")
    with ZipFile(io.BytesIO(data)) as z:
        rows = json.loads(z.read(hub_bundle.INVENTORY))["files"]
    return sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Existing private directory on a hard-link capable filesystem")
    args = parser.parse_args()
    try:
        offer = discover()
        result = cache(offer, args.cache) if args.cache else "available"
        info = dict(state=result, candidate=asdict(offer), authorized=False)
        if args.cache:
            info["inventory_sha256"] = inventory_digest(offer, args.cache)
        print(json.dumps(info))
    except (Hold, ValueError, TypeError, KeyError, IndexError, OSError, HTTPException, BadZipFile, RecursionError, OverflowError) as exc:
        print(json.dumps(dict(state="held", reason=str(exc) if isinstance(exc, Hold)
                              else "unavailable-or-invalid", authorized=False)))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
