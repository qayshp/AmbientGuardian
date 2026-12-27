# Who can approve a hub update?

[SPIKE-5 · #36](https://github.com/qayshp/AmbientGuardian/issues/36) · [Deployment gates](deployment-proposal.md#updates-after-a-merge) · [Android contract](guardianclock-updates.md#release-contract)

**Recommendation.** Build and test on hosted runners after a reviewed merge. Initially require a deliberate approval of one specific version. Give the always-on household computer a separate, narrowly scoped way to check a signed offer and apply the household’s own policy. Keep normal operation independent of GitHub, a developer laptop and a particular coding tool. A green check, download URL or signature alone cannot answer all three questions below.

## Evidence on December 26, 2026 UTC

At [362e80b](https://github.com/qayshp/AmbientGuardian/commit/362e80b) the [host workflow](../.github/workflows/guardianhub.yml) tests PRs and pushes to main. [Android](../.github/workflows/android.yml) filters paths and checks debug and unsigned candidates. Both declare read-only repository contents. Inspection of the repository, branch and workflow settings found no enforced review and release approval chain for this purpose. Only the lab prerelease appeared in Releases. No household installation was triggered. This is a dated observation. Read it again before designing gates.

An authorized maintainer can repeat the inspection with GitHub CLI. These examples show only rule types, counts, permission defaults and release tags. A denial or empty local cache is inconclusive. Review inherited rules, bypasses, workflow code, installed apps and owner access before relying on any control.

```sh
gh api repos/qayshp/AmbientGuardian/branches/main --jq '[.commit.sha,.protected]'
gh api repos/qayshp/AmbientGuardian/rules/branches/main --jq 'map(.type)'
gh api repos/qayshp/AmbientGuardian/actions/permissions/workflow --jq '.default_workflow_permissions'
gh api repos/qayshp/AmbientGuardian/environments --jq '.total_count'
gh api repos/qayshp/AmbientGuardian/releases --jq 'map(.tag_name)'
```

## Three independent decisions

| Question | Evidence | When to hold |
| --- | --- | --- |
| Did this come from a reviewed build? | Require a PR, [branch rules including bypass review](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches) and required checks on the actual merged commit. Verify the artifact digest and [attested origin](https://docs.github.com/en/actions/concepts/security/artifact-attestations). | A direct push, PR artifact, wrong repository or workflow, skipped test, failed shared dependency or unverifiable origin cannot qualify. |
| Did the release owner approve these bytes? | An independent job or signer binds component, channel, commit, sequence, expiry, protocol, bundle digest, dependency set and compatibility to an exact statement. Check the reviewer and immutable artifact identity. | Hold if a workflow, signer, privileged dependency, data policy or migration changes. Never let code being reviewed grant itself release rights or rebuild after review. |
| Can this home accept it now? | Enroll the verification key locally. Check Stop, owner opt-in, pause, allowed window, backup, running health, free space, reports and quarantined attempts. | Defer on poor coverage, uncertain local time or offline metadata. Reject replay. Preserve the installed version and record reasons locally without exporting household state. |

## Alternatives for a single maintainer

**Hosted approval and provenance.** GitHub can associate an artifact with a build. [Verify the repository, source SHA, source ref and specific signer workflow](https://cli.github.com/manual/gh_attestation_verify), reject self-hosted origins and check the identity of any reusable workflow. Use a separate [protected environment](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) for promotion. A configured reviewer can approve the release job. If self-review is prohibited and no other eligible reviewer is available, the release waits. An environment approval cannot establish independent PR review. Do not silently weaken one to satisfy the other.

**Independent owner approval.** The owner can verify the same provenance and authorize a manifest from a separate trusted device. A computer can verify it offline with a previously enrolled key. This adds an attended step, protected key storage, restoration tests, rotation and revocation responsibilities. Prefer this first when an independently controlled hosted signer is unavailable. Never copy a production signing key onto the hub or into a PR job. For production, evaluate an established update system against [rollback, freeze and key compromise risks](https://theupdateframework.io/docs/security/). The experimental checks are not a production trust system.

Both paths keep public build jobs off the home network. [GitHub warns against persistent runners for public repositories](https://docs.github.com/en/actions/reference/security/secure-use#hardening-for-self-hosted-runners). Do not send secrets or grants into untrusted workflows. Keep publication rights separate from building and release metadata free of operational data.

## Order and failure tests

1. Run a no-authority rehearsal. Present the right digest with the wrong workflow, a valid older release finishing late, restarted Stop, a withdrawn key, missing approval and an incompatible schema. All should hold or reject. A valid proposal can progress only to a simulated handoff.
2. Test one approved version on a disposable host. Save the highest attempted sequence before handoff. Preserve quarantine and the current archive across rollback. An older healthy version can be restored locally without making its old publication eligible again.
3. Before real enrollment, rehearse key loss, rotation, expiry and recovery from a trusted backup. If trust or freshness cannot be established, keep monitoring on the installed version and require attended repair. Incompatible peers must wait.
4. Only after supervised evidence, consider a separately authorized automatic policy for routine changes. Keep changes to trust, security, the updater, data lifetime, access, camera behavior or incompatible protocols attended. The allowed scope must be enforced outside the candidate. Unknown changes require review.

**Owner decisions still open.** Select the release authority and backup custodian, how independent review will be obtained when the owner is also the author, the permitted categories and hours, and how to report a held update. No settings, keys, services, releases or deployment permissions changed during this review.
