# Rehearsing a hub package

[DEV-9 · #34](https://github.com/qayshp/AmbientGuardian/issues/34) · [Rollout gates](../docs/deployment-proposal.md#updates-after-a-merge) · [Builder](hub_bundle.py) · [Tests](../tests/test_hub_bundle.py)

Use Git and the [host environment](../CONTRIBUTING.md#host-baseline). From the repository root, run `git rev-parse HEAD`. Supply the full 40-character ID and a new file in an existing scratch directory outside the repository. For example, from a checkout containing this builder and the example commit, run the following commands.

```sh
python -m experiments.hub_bundle 362e80b1db97612d429d0aaa979ffb4a20b83362 ../hub-first.zip
python -m experiments.hub_bundle 362e80b1db97612d429d0aaa979ffb4a20b83362 ../hub-second.zip
python -m unittest discover -s tests -p test_hub_bundle.py -v
```

The two SHA-256 results should agree. The builder reads the commit’s blobs directly, independent of local edits, staging, export filters, locale and checkout line endings. It writes an uncompressed ZIP with fixed member order, timestamps and permissions. `bundle.json` lists the source revision, component, format and each payload path, size and SHA-256. The output hash covers the inventory too. A write failure may leave a partial file. Discard it and retry with a new name.

**What ships in the sample.** The explicit list contains the supervisor, dashboard, runtime modules, web assets, direct dependency pins, [NanoDet with license](../hub/models/README.md) and [public demonstration fixtures](../tests/fixtures/README.md). New files under `hub/` require classification. When adding a runtime module, review its imports, list it explicitly and repeat the smoke check. Test data outside the named fixtures, private launchers, settings and archives are excluded. The builder cannot detect a secret committed inside an allowed source file. Review the source and redistribution rights before sharing anything.

**December 26, 2026 · Windows, Python 3.12.** On the DEV-9 changes against `362e80b`, two independent repositories, one without a checkout, produced identical packages for the revision above. There were 31 payload files and 4,243,312 ZIP bytes. SHA-256 was `55360465cf8c36c0133881c500d9bc4bec08dcc8721b066c46c428f1e26708c9`. In a disposable directory with known local source, the packaged supervisor created and checked a demo profile. The packaged detector returned present on `upright.jpg` and absent on `chelsea.jpg`. This checks inclusion of files and import resolution. It does not measure live accuracy.

**Before installation.** The ZIP is unsigned. The inventory identifies the code and the requirements file, but supplies no independent trust. It contains no Python runtime, wheel set or platform lock. Pin and verify every transitive wheel for each operating system, Python version and architecture. Verify provenance, independent approval and compatibility before staging. Reject unexpected paths and members. Never unpack or run an arbitrary download in the pilot. See [#35](https://github.com/qayshp/AmbientGuardian/issues/35) and [#36](https://github.com/qayshp/AmbientGuardian/issues/36).
