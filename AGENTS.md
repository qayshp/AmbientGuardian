# Working on AmbientGuardian

GuardianClock keeps an Android orientation clock usable during supervised, local room monitoring. Today the computer runs the dashboard and person detector. A persistent Android hub is still experimental. Work from the checkout and linked evidence, with no dependency on a particular assistant or private notes.

1. Read the [handoff](docs/handoff.md) to verify the branch, outstanding work and tested revisions. Follow [Contributing](CONTRIBUTING.md) for setup and the smallest relevant checks. The [README index](README.md#project-records) and [experiment guide](experiments/README.md) route deeper tasks.
2. Use [architecture](docs/architecture.md) and [protocol](protocol/README.md) for implemented behavior, the [product handoff](docs/AmbientGuardian-Product-Handoff.md) for goals, [roadmap](docs/roadmap.md) for order and [deployment plan](docs/deployment-proposal.md) for gates. Pick [one assignment](docs/tasks.md) and check its issue. Separate research findings from implementation. Preserve concurrent work.
3. From the root with the host environment active, run `python -m unittest discover -s tests -v`. For Android use the [wrapper tasks](CONTRIBUTING.md#android-without-a-device). Use public or synthetic fixtures with provenance. Report what ran, what failed and what remains unverified.

## Invariants

- Keep the clock and local Stop responsive. Bound work per source, expire stale evidence, and distinguish missing coverage from a usable negative. Motion or lighting alone cannot establish a person. Preserve stable source and room IDs, historical assignments and individual events.
- Follow [privacy and shutdown](docs/privacy.md). In the current pilot, no cloud inference, audio, biometric identification, continuous recording, public camera endpoints or event alerts. Only the [approved morning link](hub/README.md#iphone-morning-reminder) may use opt-in Web Push. Test with synthetic subscriptions and blocked network delivery. Event stills require per-source opt-in. Keep all household data, addresses, credentials, private logs, images and SQLite files outside Git. Never run fixtures against a live archive.
- Use explicit device targets only with authorization. Arrange consent, notice, duration and restoration before capture. Preserve Day Clock, its data, launchers, startup and package verification. Follow [physical and deployment boundaries](CONTRIBUTING.md#physical-and-deployment-boundaries) before making changes.

## Definition of done

Include relevant Markdown updates in the same logical change or PR as code, decisions, research, verification or status changes. Use the [documentation map](CONTRIBUTING.md#maintain-the-record), link evidence and record rationale. For significant work leave a dated continuation point with the revision tested, known limits, next step and acceptance check. For deployed changes distinguish source, release and each installed revision. Record update triggers and observed results separately. Preserve portable reproductions and flag unintended public exposure privately. Run `python tools/check_docs.py` for link changes. Routine changes need only affected pages. Use the [periodic review](CONTRIBUTING.md#periodic-review) at milestones or when the record has drifted.
