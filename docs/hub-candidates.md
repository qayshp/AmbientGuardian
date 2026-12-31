# Pulling a GuardianHub candidate

[Managed host trial #39](https://github.com/qayshp/AmbientGuardian/issues/39) · [Authority and approval](release-authority.md) · [Operating boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries)

The [host workflow](../.github/workflows/guardianhub.yml) tests Linux and Windows before exporting the same commit on a hosted Windows runner. It imports the extracted dashboard in a fresh interpreter, checks the bundled web files and runs the model against a person and a cat. Only successful main push builds in this repository upload the candidate. Pull request and manual runs exercise packaging without publishing. The ZIP is a short-lived, unsigned [CI artifact](https://github.com/actions/upload-artifact), with no household data or authority to install it.

With the [host dependencies](../CONTRIBUTING.md#host-baseline) installed, run these commands from the repository root with a full commit ID and a new output file. Use only a trusted checkout. The second command executes the locally built package.

```sh
python -m experiments.hub_bundle FULL_COMMIT ../hub-candidate.zip
python -m tools.check_hub_bundle FULL_COMMIT ../hub-candidate.zip
```

The hub [file inventory](../experiments/hub-bundle.md) excludes the phone viewer and reminder service. To test their companion ZIP, use a separate, clean Python 3.12 environment with the [viewer dependencies](../hub/requirements-notices.txt) and the **same** commit. From the repository root, run the following with that environment active.

```sh
python -m pip install --only-binary=:all: -r hub/requirements-notices.txt
python -m experiments.hub_bundle FULL_COMMIT ../viewer-candidate.zip --viewer
python -m tools.check_viewer_bundle FULL_COMMIT ../hub-candidate.zip ../viewer-candidate.zip
```

The [local smoke check](../tools/check_viewer_bundle.py) requires exact local exports. It compares shared files, runs only the viewer payload and checkout test files in a temporary directory and fails on skipped checks. It exercises private routes, simulated morning reminders and camera availability alerts with loopback only. It never needs pilot settings or a real subscription. Use matching test sources. Never point this command at an untrusted checkout or downloaded code.

## What to expect from Actions

Open a successful [GuardianHub run](https://github.com/qayshp/AmbientGuardian/actions/workflows/guardianhub.yml) for a push to main. The build creates three files named for the exact commit and run attempt. They expire after seven days. Rerun the full workflow if a partial retry lacks checks from the same attempt.

| Candidate | Test and use |
| --- | --- |
| `guardianhub-SHA-ATTEMPT.zip` | Deterministic Python hub payload, model, fixtures and assets. Requires an existing compatible Python environment. The action uploads this exact file with [archive disabled](https://github.com/actions/upload-artifact#upload-an-individual-file-unzipped). |
| `guardianviewer-SHA-ATTEMPT.zip` | Optional Windows viewer and reminder source, six shared web files, four phone-only assets and the separate dependency list. No configuration, keys, model weights, subscriptions or history. |
| `guardianhub-win-x64-SHA-ATTEMPT.zip` | [Windows executable and instructions](../tools/windows_candidate/README.md). CI extracts the ZIP and launches the frozen application to check the model, two simulated sources, pairing, temporary state and dashboard assets. This unsigned demo uses public photos only. Keep the whole folder together. |

These are unsigned test packages. The Windows demo cannot replace the private monitoring service. The prototype never installs Python dependencies on a running host.

## Check and cache without a GitHub account

[Direct Actions downloads](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts) normally require signing in. Use the client from a **separately trusted checkout**. It uses Python 3.12 standard library modules only. Build the portable checker once, verify its digest through the approved transfer process and keep it separate from the candidate. Do not update the checker from an unverified download.

```sh
python -m tools.build_pull_client ../check-hub.pyz
python -I -B ../check-hub.pyz --with-viewer
cd ..
mkdir hub-cache
python -I -B check-hub.pyz --with-viewer --cache hub-cache
```

Use `--with-viewer` on a host that serves phones. Omit it on a dashboard-only host. The first check only requests public metadata. The second uses an existing private directory with hard-link support outside production. It publishes new files only after checking the current offer twice. Nothing is executed from the download. No Git, login, webhook, private key, device connection, running supervisor, browser or camera is needed. Keep the filename and returned metadata with the test record. The client sends ordinary HTTPS requests for public repository resources to GitHub, which can see the caller's network address and request times.

1. Read the exact main tip. Require a matching merged PR and a single successful push run on the expected repository, branch and workflow. Require the Linux and Windows test jobs, packaging job, named test steps, both hub artifact records and, in paired mode, the viewer steps and companion record, matching commit and attempt, and unexpired metadata. Never fall back to a stale success after a failed or pending build.
2. Reconstruct the deterministic ZIPs from a single public GitHub source archive with the **local** allowlists and model pin. Read bounded input in memory. Never extract the source archive. Reject unexpected hub inputs or archive layouts. Compare each result to its source artifact size and SHA-256. Windows binaries are not reproduced this way.
3. Recheck the offer, then publish each cached file without overwriting an existing file. The pair is complete only on a successful paired check. Interruption can leave one complete ZIP. Repeat the same command to verify that file and supply its missing partner. Never infer readiness from filenames alone. The inventory hash covers paths, sizes and file digests, independent of commit ID. Compare both `inventory_sha256` and, where applicable, `viewer_inventory_sha256` with the last healthy pair to avoid recycling the hub for a documentation-only change. It is not an approval or a replacement for the revision-specific package digest.

`available`, `cached` and `already-cached` exit successfully. A hold returns status 1 with a reason code. Network errors, rate limits and missing or expired metadata mean leave the current installation running. A single check makes five GitHub API calls on the normal path. A fresh cache fill makes ten plus the source download. A cache hit also repeats discovery and makes ten without that download. Use infrequent checks with backoff, keep the cache bounded and retain the last healthy software separately. This command performs one check. It does not register a task or remove old files.

### Avoid an unnecessary restart

If the last healthy installation has verified inventory hashes for its exact source packages, supply them as lower-case SHA-256 values. Use the matching pair from one healthy installation. Never take the latest available offer as evidence of installation. Use the same trusted checker and cache as above.

```sh
python -I -B check-hub.pyz --cache hub-cache --with-viewer --compare-hub HUB_INVENTORY --compare-viewer VIEWER_INVENTORY
```

On a dashboard-only computer omit `--with-viewer` and `--compare-viewer VIEWER_INVENTORY`. A partial pair, a missing cache argument or a malformed hash gives `held` before a request. Without comparison arguments the existing result format is unchanged. On a cache hit the client checks the current offer again for either mode. Before comparing it verifies the cached bytes against the reviewed file list and the reproducible package including its inventory.

- If `payload_comparison.unchanged` is true, no selected package needs replacing on account of this merge. Leave the services running. Keep the actual installed version and last healthy receipt. No release or installation state advances.
- Otherwise `changed_components` lists `hub`, `viewer` or both. Review the matched set together. The comparison cannot detect changes to a private adapter, installed environment, host settings or the compiled Windows executable. A missing, held or failed comparison establishes no match. The checker never authorizes a restart.

On December 29, 2026, the Windows checker compared [`cb413de`](https://github.com/qayshp/AmbientGuardian/actions/runs/52504698353) with [`c03ba88`](https://github.com/qayshp/AmbientGuardian/actions/runs/52507945608). Both revision-specific ZIP digests changed. Both inventories matched. `e1b6602` checked the public offer and `1168d6c` repeated the comparison with the cached packages and recorded metadata offline. All 20 pull-client tests passed locally, including a viewer-only change, a superseded offer and inconsistent cached contents. These two builds were test inputs. A real host still needs an independent record of its installed components.

## Before activation

The client always reports `authorized: false`. The same GitHub account can change code and workflows. Job names, runner labels, PR association and matching bytes help identify a candidate but cannot establish independent approval, hosted provenance or safe changes. Require an independently authorized manifest, verified dependencies and compatibility, a durable sequence and quarantine, operator Stop and an approved local window. An expired or missing offer must never advance that state. Exercise the [managed host procedure](operator-trials.md#managed-computer) first. Preserve the existing morning rollout independently.

An offline integration test connects a synthetic cached package to [disposable signature verification](../experiments/hub-stage.md), then switches and restores an inert CSS file. Missing approval, changed bytes and expired claims all stop before the handoff. It covers the hub only. No production signing key or installer is supplied. The optional viewer needs its own verified runtime, current access checks, retained enrollment and reminder claim across rollback. Neither the shared asset match nor a successful pull proves those host properties.

On December 29, 2026, the public [paired run on `cb413de`](https://github.com/qayshp/AmbientGuardian/actions/runs/52504698353) returned `cached` then `already-cached` in a separate Windows cache. The hub inventory matched `bc2ddb86` and 15 isolated viewer checks passed. The [viewer rollback rehearsal](../experiments/update-recovery.md#viewer-reminder-across-rollback) separately covers a process exit during a simulated send. The remaining host trial needs verified service handoff with both components.

Run `python -m unittest discover -s tests -p "test_hub_pull.py" -v` and `python -m unittest discover -s tests -p "test_bundle_archive.py" -v` for offline fixtures. Use the full [contributor checks](../CONTRIBUTING.md#host-baseline) before merging.
