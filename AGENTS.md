# Working on AmbientGuardian

Start with [the project handoff](docs/handoff.md) and [roadmap](docs/roadmap.md). The [architecture](docs/architecture.md) describes running software. The [deployment plan](docs/deployment-proposal.md) describes the chosen direction and tests still required. Record new decisions and reproducible results in Markdown so the next session can continue from the repository.

Keep original investigation notes, reproducible measurements and changes in this repository. The repository is public, so the same rules protect the household. Keep field notes, addresses, ADB serials, credentials and identifiable observations outside the worktree. Only deliberately selected public or synthetic fixtures with recorded provenance belong in Git.

Use explicit ADB serials held in local variables. Inspect current state before a device test and restore the original clock surface afterward unless the operator requests an ongoing GuardianClock deployment. Preserve Day Clock data, launcher, boot configuration, connectivity and package verification. Use ordinary permissions from a visible setup flow. Obtain explicit approval for special access or security changes.

Start each configuration with a short check. Report capture versus sampling rate, true source freshness, clock domain, scheduling, latency, resource use, versions and test inputs. Attribute third-party claims. State what remains unmeasured. Use per-camera state and bounded work. Keep the clock independent of sensor and hub failures.

Use consented private-device testing or public fixtures. No cloud inference, audio, biometric identification, automatic external alerts, continuous recording or public camera endpoints. Event stills require per-device opt-in. The paired computer keeps the configured 15-day local archive outside Git; Android sources hold brief evidence only in memory. Keep household frames, event records, SQLite files and credentials out of the repository. Leave monitoring stopped after unattended experiments unless the operator requests otherwise.
