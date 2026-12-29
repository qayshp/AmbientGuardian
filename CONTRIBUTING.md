# Contributing to AmbientGuardian

Start with the [handoff](docs/handoff.md) and choose **one** relevant check below. Work from the repository root. The public baseline needs no household files, Android device, cloud account or particular coding assistant. Keep existing changes intact. Check the [open issues](https://github.com/qayshp/AmbientGuardian/issues) and [pull requests](https://github.com/qayshp/AmbientGuardian/pulls) before starting overlapping work.

## Choose a task

Check the [assignment briefs](docs/tasks.md) and linked issue for ownership and newer evidence. Use one development brief per change. A spike answers a question with evidence, limits and a recommendation. Open a separate implementation task after review. Do not infer permission to run a trial or enable a future feature. Keep examples synthetic and identify proposed conventions explicitly.

## Host baseline

Use CPython 3.12 with `venv` and binary wheels for your platform. In a fresh checkout, with `python` resolving to 3.12, run `python -m venv .venv`. Activate with `. .venv/bin/activate` on POSIX or `.\.venv\Scripts\Activate.ps1` in PowerShell. If activation is unavailable, replace **every** subsequent `python` with `.venv/bin/python` or `.\.venv\Scripts\python.exe`. Confirm the interpreter with `python -V`.

```sh
python -m pip install --only-binary=:all: -r hub/requirements.txt
python -m pip check
python -m unittest discover -s tests -v
```

Expect no broken requirements and an `OK` test summary. [Host CI](.github/workflows/guardianhub.yml) uses Windows and Ubuntu, Python 3.12 and UTF-8 mode. The requirements file pins direct dependencies. Transitive versions can vary. If pip cannot find a wheel, check the interpreter version and architecture against CI before changing pins. The [NanoDet graph](hub/models/README.md) and [public images](tests/fixtures/README.md) are tracked. The core tests run locally after setup.

| Change | Additional check | Look for |
| --- | --- | --- |
| Rooms, timeline or viewer | [Isolated browser rehearsal](#isolated-dashboard) and [scenario table](docs/two-room-pilot.md#rehearse-without-cameras) | Last sighting survives ambiguity, current evidence expires, labels and older pages behave correctly. |
| Detector or image processing | `python tools/compare-scenes.py --markdown` | Compare with [known errors](docs/semantic-tests.md). A person score can be positive for a TV image or background. |
| Optional posture experiment | `python -m experiments.pose.models` then `python -m experiments.pose.regression --tiles` | The first command fetches two digest-checked [public models](experiments/pose/README.md#model-and-wrapper-provenance) into ignored `.private/pose-models`. Expect the regression to pass, including abstentions. |
| Protocol or camera logic | Host suite plus [Android checks](#android-without-a-device) | Exercise stale, duplicate, dark, missing and restarted inputs. Keep source IDs, session boundaries and age basis explicit. |

## Isolated dashboard

Use an unused loopback port and a **new private directory** outside the checkout. In a fresh shell without `AMBIENTGUARDIAN_VIEWER_TOKEN`, this cross-platform command prints a unique directory path.

```sh
python -c "import tempfile; print(tempfile.mkdtemp(prefix='guardian-demo-'))"
```

Replace `DEMO_DIR` in both places below with that absolute path. Use the same paths for a restart check. Leave `--history` unset for in-memory demo events. A port change alone reuses default demo settings, key and passkeys. An inherited viewer token conflicts with the explicit key file.

```sh
python -m hub.dashboard --demo --port 8876 --settings "DEMO_DIR/settings.json" --viewer-token-file "DEMO_DIR/viewer.key"
```

Open [the demo](http://localhost:8876/) in a separate browser profile, choose that viewer file, and follow the [rehearsal](docs/two-room-pilot.md#rehearse-without-cameras). Stop with Ctrl+C. Test persistence only with a new disposable `--history` file in that same directory. Never supply a real archive, even briefly. [Archive safety](hub/README.md#archive-safety)

## Android without a device

Install JDK 17 and Android SDK Platform 35 with Build Tools 35.0.0. Set `JAVA_HOME` and `ANDROID_HOME` to their roots. Use the checked-in Gradle wrapper. Initial setup needs network access for Gradle, Maven dependencies and Robolectric system images. On Windows substitute `.\android\gradlew.bat` for `./android/gradlew`.

```sh
./android/gradlew -p android :clock:testDebugUnitTest :node:testDebugUnitTest :m0test:testDebugUnitTest :m0test:lintDebug :app:assembleDebug :clock:assembleDebug :node:assembleDebug :m0test:assembleDebug
```

Expect `BUILD SUCCESSFUL`. The local command lints only M0. It builds four debug APKs under `android/<module>/build/outputs/apk/debug/`: `app-debug.apk` (Lab), `clock-debug.apk` (GuardianClock), `node-debug.apk` and `m0test-debug.apk`. Results for Clock, Node and M0 are under `android/<module>/build/test-results/testDebugUnitTest/`. The `:app` module builds the ARM inference lab. It currently has no JVM suite. The unit tests above cover Clock, Node and M0. Run `./android/gradlew -p android :clock:assembleRelease` to build the unsigned GuardianClock Home release variant; [android/README](android/README.md#guardianclock-home-release-build) lists its package, label, icon and version inputs.

**When Robolectric setup fails.** On December 29, 2026, two first attempts ([#101](https://github.com/qayshp/AmbientGuardian/actions/runs/52506313011/attempts/1), [#105](https://github.com/qayshp/AmbientGuardian/actions/runs/52512656465/attempts/1)) reported HTTP I/O errors inside `MavenArtifactFetcher`. The same revisions passed on retry. One download failure can produce many failed test cases. Check the first exception before triaging individual tests. A later [cold start](https://github.com/qayshp/AmbientGuardian/actions/runs/52514338968) isolated HTTP 429 on the API 35 download. The earlier causes remain unknown.

CI now [prepares the Robolectric JARs](.github/scripts/android-test-sdks.py) for APIs 28, 33 and 35 before testing. Python 3.11+ verifies length and SHA-256 on every cache hit, limits network attempts to three per file and installs verified downloads atomically. It tries the [Google-hosted mirror](https://docs.cloud.google.com/docs/buildpacks/java) and Maven Central, leaving any source that returns HTTP 429 or a retry delay alone for the rest of that run. A mismatch in a download stops preparation. To repeat locally, use `python .github/scripts/android-test-sdks.py ABSOLUTE_CACHE_DIR` with a dedicated directory outside Git (about 447 MiB). For the Clock, Day Clock and unsigned Home checks only, set `JAVA_TOOL_OPTIONS` to `-Drobolectric.offline=true -Drobolectric.dependency.dir=ABSOLUTE_CACHE_DIR`, substituting the same absolute path without spaces. Gradle and the Android SDK still have their own dependencies. The tests run once per invocation. When changing Robolectric or the SDK levels, check the required coordinates, verify each JAR against Maven Central's published SHA-512 and update the pinned sizes and SHA-256 values. The local dry run with a populated cache passed all 54 GuardianClock tests at `79b4a22` and three Day Clock tests against the revision below.

[Android CI](.github/workflows/android.yml) runs on Ubuntu 24.04 with JDK 17, Android SDK Platform 35 and Build Tools 35.0.0. It runs for matching push or pull-request changes under `android/`, `tools/clock-check/`, `tools/portal-framing/`, `tests/fixtures/`, `hub/models/`, or its workflow and check scripts, and on manual dispatch. It assembles the four debug APKs and the clock instrumentation APK, runs JVM tests for Clock, Node and M0, and lints all four modules. It also builds the standalone [Portal framing probe](tools/portal-framing/README.md), runs the [Day Clock compatibility harness](tools/clock-check/README.md) against upstream commit `fe77dd242a44b6db6f33d1077d1424ee9a30004d`, verifies debug APK signatures and the Lab ARM libraries, and uploads the five-day `android-debug-apks` and `m0-install-test-pair` artifacts. It also checks the unsigned Home release identity, rejects explicitly empty or invalid version inputs and confirms that stray signing placeholders do not disturb Clock tests or unsigned assembly. It then rebuilds the Lab with an x86-64 ABI override and runs [API 35 emulator checks](.github/scripts/android-smoke.py) for the M0 ADB upgrade, Clock display, camera controls and preview rotation, Lab photo inference, and synthetic encoder checks. CI has `contents: read` permission and no release signing key or release signing step; its APKs are debug builds. Neither the Day Clock checkout nor ADB is needed for the local command above.

## Physical and deployment boundaries

- Use the [privacy rules](docs/privacy.md) and [clock recovery guide](docs/orientation-clock-setup.md) before hardware work. Arrange a device-specific window, baseline and restoration with the operator. Obtain current consent from everyone potentially in view and agree on notice, purpose, viewing, retention and stop time. Keep the orientation display accessible. Stop capture on device, verify release and restore the prior state after a trial. Avoid interrupting an existing pilot.
- Use explicit targets and an approved private connection. Obtain separate owner approval for installation, special access, security changes, physical reboots, archive migration or release. Preserve Day Clock and its data, launcher, boot configuration, connectivity and package verification. A successful build grants no deployment authority.
- For an authorized field session ask the operator privately for scoped access, current target mapping, consent and recovery arrangements. Pair locally following the [manual setup](docs/two-room-pilot.md#pair-two-physical-sources). Have the operator provision credentials on the approved host. Keep addresses, serials, pairing files, signing material, settings, logs, household images, backups and activity history off Git and out of issues. No private helper scripts are required for the manual path. Use synthetic data for development or when access is unavailable.

## Maintain the record

Relevant documentation belongs in the **same change or PR**. State the scope, checks actually run, limitations and user-visible effects. Preserve fixture provenance, model digests and third-party notices. The repository has no top-level project license at this checkpoint. Ask the owner about licensing before redistribution. Review the diff for private material. Keep one authoritative account of each fact.

| When something changes | Update |
| --- | --- |
| Runtime behavior, API or privacy | [Architecture](docs/architecture.md), [protocol](protocol/README.md) or [privacy rules](docs/privacy.md) and the affected component guide. |
| Product goals and assignments | [Product handoff](docs/AmbientGuardian-Product-Handoff.md) for requirement IDs and rationale, [task briefs](docs/tasks.md) for bounded scope and acceptance. Keep assignment and status on GitHub. Link the issue and update its scope if the brief changes. |
| Direction, investigation or decision | [Roadmap](docs/roadmap.md) for agreed priorities, [deployment plan](docs/deployment-proposal.md) for design and gates, [research](docs/research.md) for alternatives. Explain why, evidence, uncertainty and when to revisit. Link the issue for task tracking. |
| Verification or handover | [Journal](docs/experiments.md) or [benchmarks](docs/benchmarks.md) for evidence. Update the [handoff](docs/handoff.md) when the starting point changes. Preserve earlier results with dates and supersession links. |

Record the date, source SHA or tested base plus local differences, build or model ID, environment, route and inputs. Distinguish observed device behavior, simulations, inspection, reports and inference. For timing, separate capture from sampling, name the clock and freshness bound, and report scheduled, skipped and usable counts, gaps and resource costs. End significant work with an open question or next task, its pass condition and any required operator action.

## Periodic review

At major milestones or after drift, compare the handoff with Git history, active branches, issues, reviews, releases, CI and dated device records. Trace the critical claims to implementation. Try setup from a clean checkout without private files. Verify relative links, anchors, external references and commands, flagging untested steps. Ask a fresh reader to choose and reproduce one task using only these links. Fix discrepancies at the source and keep historical evidence intact. Routine edits need only the affected checks and pages.
