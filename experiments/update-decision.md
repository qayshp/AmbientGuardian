# Which hub update could be rehearsed?

[DEV-8 · #33](https://github.com/qayshp/AmbientGuardian/issues/33) · [Rollout design](../docs/deployment-proposal.md#updates-after-a-merge) · [Function](update_decision.py) · [Examples](../tests/test_update_decision.py)

This is a tabletop test with invented facts. Run `python -m unittest discover -s tests -p test_update_decision.py -v` from the project root. Nothing is downloaded, installed, persisted or scheduled.

The caller supplies one offer, independently obtained evidence, local state and an explicit time in UTC seconds. The first applicable row wins.

| Order | Result | Example |
| --- | --- | --- |
| 1 | Reject | The revision lacks a reviewed merge or passing checks on those bytes. The workflow, approval, digest, expiry, local record or quarantine check fails. |
| 2 | Skip | The release number was already attempted or overtaken, the content is installed, or the change is documentation only. |
| 3 | Review | The trusted comparison cannot limit changes to a compatible hub or dashboard update. Mixed changes involving privacy, permissions, data or the updater cannot qualify. |
| 4 | Defer | The owner has not opted in, Stop is active, updates are paused, a report is running, the baseline is degraded or the window is closed. |
| 5 | Rehearse | In the passing example version 8 follows version 7, all independent checks agree and the allowed window is open. With the same inputs and Stop set, the result is `defer / stopped`. |

Only the last result allows a simulated next step. Keep the highest attempted release number across restart and rollback. Never advance it merely because a release was offered or deferred. Carry quarantine by content digest even if the release number changes. A future manager must record the attempt durably before handoff and recheck local controls under the writer lock.

**Limits.** The model assumes a trusted caller. It cannot establish provenance, interpret arbitrary diffs, check a real signature, protect a sequence counter, observe actual monitoring or lift quarantine. A release cannot declare its own changes harmless. Verification and recovery need separate [evidence](../docs/deployment-proposal.md#updates-after-a-merge). No result is production authority.
