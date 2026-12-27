# Pulling a GuardianHub candidate

[Managed host trial #39](https://github.com/qayshp/AmbientGuardian/issues/39) · [Authority and approval](release-authority.md) · [Operating boundaries](../CONTRIBUTING.md#physical-and-deployment-boundaries)

The [host workflow](../.github/workflows/guardianhub.yml) tests Linux and Windows before exporting the same commit on a hosted Windows runner. It imports the extracted dashboard in a fresh interpreter, checks the bundled web files and runs the model against a person and a cat. Only successful main push builds in this repository upload the candidate. Pull request and manual runs exercise packaging without publishing. The ZIP is a short-lived, unsigned [CI artifact](https://github.com/actions/upload-artifact), with no household data or authority to install it.

With the [host dependencies](../CONTRIBUTING.md#host-baseline) installed, run these commands from the repository root with a full commit ID and a new output file. Use only a trusted checkout. The second command executes the locally built package.

```sh
python -m experiments.hub_bundle FULL_COMMIT ../hub-candidate.zip
python -m tools.check_hub_bundle FULL_COMMIT ../hub-candidate.zip
```

The [file inventory](../experiments/hub-bundle.md) excludes the separately managed phone viewer and notice service. No change to this workflow grants permission for an unattended update or changes a previously approved local maintenance window.
