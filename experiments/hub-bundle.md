# Rehearsing a hub package

[DEV-9 · #34](https://github.com/qayshp/AmbientGuardian/issues/34) · [Rollout gates](../docs/deployment-proposal.md#updates-after-a-merge) · [Builder](hub_bundle.py) · [Tests](../tests/test_hub_bundle.py)

Use Git and the [host environment](../CONTRIBUTING.md#host-baseline). From the repository root, run `git rev-parse HEAD`. Supply the full 40-character ID and a new file in an existing scratch directory outside the repository. For example, from a checkout containing this builder and the example commit, run the following commands.

```sh
python -m experiments.hub_bundle 7b1b64a2746a55d1abcc9b53ff18c953a0762f14 ../hub-first.zip
python -m experiments.hub_bundle 7b1b64a2746a55d1abcc9b53ff18c953a0762f14 ../hub-second.zip
python -m unittest discover -s tests -p test_hub_bundle.py -v
```

The two SHA-256 results should agree. For the [hosted build and credential-free comparison](../docs/hub-candidates.md), the same encoder also takes bounded, allowlisted inputs from the public commit archive. The local Git builder reads the commit’s blobs directly, independent of local edits, staging, export filters, locale and checkout line endings. It writes an uncompressed ZIP with fixed member order, timestamps and permissions. `bundle.json` lists the source revision, component, format and each payload path, size and SHA-256. The output hash covers the inventory too. A write failure may leave a partial file. Discard it and retry with a new name.

**What ships in the sample.** The explicit list contains the supervisor, loopback dashboard, runtime modules, web assets, direct dependency pins, [NanoDet with license](../hub/models/README.md) and [public demonstration fixtures](../tests/fixtures/README.md). The separate phone viewer, notification delivery and their auxiliary assets and requirements are excluded. Test data outside the named fixtures, private launchers, settings and archives are also excluded. The builder cannot detect a secret committed inside an allowed source file. Review the source and redistribution rights before sharing anything.

**Maintaining the inventory.** New files under `hub/` require classification in the same change. Review each file's imports and role, list it explicitly and repeat the smoke check. The focused suite now builds the checked-out commit from Git, checks dashboard assets and checks direct module imports without importing the ZIP. A local edit will not appear in the package until committed. Keep historical examples paired with the builder that reviewed those inputs.

**December 27, 2026 · Windows, Python 3.12.** The original builder refused `7b1b64a` after the morning briefing and phone viewer additions. With this inventory, the checkout and a second local clone without a checkout produced identical ZIPs for that revision. The 39 payload files gave 4,387,315 ZIP bytes with SHA-256 `e1c4d42a285cc7040938eac9fa0df45f32cf3a6003a6fc9c685582f6b38dbf0f`. All five focused tests passed. A separate temporary export of the reviewed local runtime created and checked a demo profile, found all dashboard assets and classified `upright.jpg` as present and `chelsea.jpg` as absent. The [staging experiment](https://github.com/qayshp/AmbientGuardian/pull/64) parsed the new inventory and matched all files in memory. This compatibility check exercised no production keys, installation, network or cameras.

**Historical result, December 26, 2026.** [Builder a98a435](https://github.com/qayshp/AmbientGuardian/commit/a98a435) packaged `362e80b` identically from two repositories on Windows with Python 3.12. There were 31 payload files and 4,243,312 ZIP bytes. SHA-256 was `55360465cf8c36c0133881c500d9bc4bec08dcc8721b066c46c428f1e26708c9`. Demo preflight and the two detector controls passed. These checks establish inclusion of files and import resolution. They do not measure live accuracy.

**Before installation.** The ZIP is unsigned. The inventory identifies the code and the requirements file, but supplies no independent trust. It contains no Python runtime, wheel set or platform lock. Pin and verify every transitive wheel for each operating system, Python version and architecture. Verify provenance, independent approval and compatibility before staging. Reject unexpected paths and members. Never unpack or run an arbitrary download in the pilot. See [#35](https://github.com/qayshp/AmbientGuardian/issues/35) and [#36](https://github.com/qayshp/AmbientGuardian/issues/36).
