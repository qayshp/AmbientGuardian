# Pulling a GuardianHub candidate

[Managed host trial #39](https://github.com/qayshp/AmbientGuardian/issues/39) · [Authority and approval](release-authority.md) · [Operating boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries)

The [host workflow](../.github/workflows/guardianhub.yml) tests Linux and Windows before exporting the same commit on a hosted Windows runner. It imports the extracted dashboard in a fresh interpreter, checks the bundled web files and runs the model against a person and a cat. Only successful main push builds in this repository upload the candidate. Pull request and manual runs exercise packaging without publishing. The ZIP is a short-lived, unsigned [CI artifact](https://github.com/actions/upload-artifact), with no household data or authority to install it.

With the [host dependencies](../CONTRIBUTING.md#host-baseline) installed, run these commands from the repository root with a full commit ID and a new output file. Use only a trusted checkout. The second command executes the locally built package.

```sh
python -m experiments.hub_bundle FULL_COMMIT ../hub-candidate.zip
python -m tools.check_hub_bundle FULL_COMMIT ../hub-candidate.zip
```

The [file inventory](../experiments/hub-bundle.md) excludes the separately managed phone viewer and notice service. No change to this workflow grants permission for an unattended update or changes a previously approved local maintenance window.

## What to expect from Actions

Open a successful [GuardianHub run](https://github.com/qayshp/AmbientGuardian/actions/workflows/guardianhub.yml) for a push to main. The build creates two files named for the exact commit and run attempt. Both expire after seven days. Rerun the full workflow if a partial retry lacks checks from the same attempt.

| Candidate | Test and use |
| --- | --- |
| `guardianhub-SHA-ATTEMPT.zip` | Deterministic Python hub payload, model, fixtures and assets. Requires an existing compatible Python environment. The action uploads this exact file with [archive disabled](https://github.com/actions/upload-artifact#upload-an-individual-file-unzipped). |
| `guardianhub-win-x64-SHA-ATTEMPT.zip` | [Windows executable and instructions](../tools/windows_candidate/README.md). CI extracts the ZIP and launches the frozen application to check the model, two simulated sources, pairing, temporary state and dashboard assets. This unsigned demo uses public photos only. Keep the whole folder together. |

Neither file is a published release. The Windows demo cannot replace the private monitoring service. The prototype never installs Python dependencies on a running host.

## Check and cache without a GitHub account

[Direct Actions downloads](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts) normally require signing in. Use the client from a **separately trusted checkout**. It uses Python 3.12 standard library modules only. Build the portable checker once, verify its digest through the approved transfer process and keep it separate from the candidate. Do not update the checker from an unverified download.

```sh
python -m tools.build_pull_client ../check-hub.pyz
python -I -B ../check-hub.pyz
cd ..
mkdir hub-cache
python -I -B check-hub.pyz --cache hub-cache
```

The first check only requests public metadata. The second uses an existing, private, hard-link capable directory outside production. It writes a new ZIP only after checking the current offer twice. Nothing is executed from the download. No Git, login, webhook, private key, device connection, running supervisor, browser or camera is needed. Keep the filename and returned metadata with the test record. The client sends ordinary HTTPS requests for public repository resources to GitHub, which can see the caller's network address and request times.

1. Read the exact main tip. Require a matching merged PR and a single successful push run on the expected repository, branch and workflow. Require the Linux and Windows test jobs, packaging job, named test steps, both artifact records, matching commit and attempt, and unexpired metadata. Never fall back to a stale success after a failed or pending build.
2. Reconstruct the deterministic ZIP from the exact public GitHub source archive with the **local** allowlist and model pin. Read bounded input in memory. Never extract the source archive. Reject unexpected hub inputs or archive layouts. Compare the resulting bytes to the source artifact size and SHA-256. Windows binaries are not reproduced this way.
3. Recheck the offer, then publish the cached file without overwriting an existing file. A repeated call verifies a cache hit. The inventory hash covers paths, sizes and file digests, independent of commit ID. Compare it with the last healthy payload to avoid recycling the hub for a documentation-only change. It is not an approval or a replacement for the revision-specific package digest.

`available`, `cached` and `already-cached` exit successfully. A hold returns status 1 with a reason code. Network errors, rate limits and missing or expired metadata mean leave the current installation running. A single check makes five GitHub API calls on the normal path. A fresh cache fill makes ten plus the source download. Use infrequent checks with backoff, keep the cache bounded and retain the last healthy software separately. This command performs one check. It does not register a task or remove old files.

## Before activation

The client always reports `authorized: false`. The same GitHub account can change code and workflows. Job names, runner labels, PR association and matching bytes help identify a candidate but cannot establish independent approval, hosted provenance or safe changes. Require an independently authorized manifest, verified dependencies and compatibility, a durable sequence and quarantine, operator Stop and an approved local window. An expired or missing offer must never advance that state. Exercise the [managed host procedure](operator-trials.md#managed-computer) first. Preserve the existing morning rollout independently.

An offline integration test connects a synthetic cached package to [disposable signature verification](../experiments/hub-stage.md), then switches and restores an inert CSS file. Missing approval, changed bytes and expired claims all stop before the handoff. No production signing key or installer is supplied.

Run `python -m unittest discover -s tests -p "test_hub_pull.py" -v` and `python -m unittest discover -s tests -p "test_bundle_archive.py" -v` for offline fixtures. Use the full [contributor checks](../CONTRIBUTING.md#host-baseline) before merging.
