# Windows x64 dashboard candidate

The ZIP is a camera-free demonstration for testing Windows packaging. Keep the extracted `GuardianHub` folder together. It includes a console executable, its runtime, the dashboard assets, the NanoDet model and public photo fixtures. The target computer needs neither Python nor Git. The executable accepts two modes and never loads production configuration, the archive or the separate phone viewer. It has no installer, scheduled task or update authority.

## Build on a clean Windows x64 runner

Use a fresh CPython 3.12 environment, Git and a checkout of the exact revision. Install the runtime dependencies and then the [PyInstaller](https://pypi.org/project/pyinstaller/) build tools in separate commands. The latter use Windows wheel hashes. From the repository root in PowerShell, use a fresh scratch directory.

```powershell
$rev = git rev-parse HEAD
$out = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
python -m pip install --only-binary=:all: -r hub/requirements.txt
python -m pip install --only-binary=:all: --require-hashes -r tools/windows_candidate/requirements.txt
python -m experiments.hub_bundle $rev "$out/hub.zip"
python tools/windows_candidate/build.py $rev "$out/hub.zip" "$out/guardianhub-win-x64.zip"
```

The builder compares the supplied [rehearsal ZIP](../../experiments/hub-bundle.md) byte for byte with the allowlisted Git objects and reads the entry point from that commit. It freezes in a fresh directory and collects Python and wheel notices under `notices/`. Model attribution and public photo credits accompany the bundled assets. The ZIP contains `build.json` with the source revision, source ZIP digest and package versions. A frozen ZIP can differ across builds. Preserve the original tested artifact for inspection.

Before emitting the ZIP, the builder extracts it separately and runs the packaged executable with `--self-test`. This requires a positive and a negative NanoDet result, successful retrieval of all dashboard assets, rejection of an unpaired state request, and a paired response with two simulated sources and no persistent history. Failure stops the build.

## Try a trusted test build

From the extracted folder, run `.\GuardianHub.exe --self-test` for the same checks. To see the dashboard, run `.\GuardianHub.exe --demo` and visit [localhost on port 8876](http://localhost:8876/). Use the temporary viewer key file named in the console. Press Ctrl+C to close and remove the temporary profile. Use a disposable test machine with that port free.

This is an unsigned CI candidate. It does not establish [release approval](../../docs/release-authority.md), compatibility with a private launcher or readiness for redistribution. Verify provenance, dependency and license coverage, and rollback against a disposable installation before any release decision.
