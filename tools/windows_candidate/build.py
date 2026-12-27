"""Freeze a verified rehearsal bundle on a clean Windows x64 CI runner."""
import argparse
from hashlib import sha256
import importlib.metadata as metadata
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiments import hub_bundle


def unpack(revision, bundle, source):
    # Rebuild from immutable Git objects first. Only known names are ever written.
    expected = hub_bundle.build(revision, repo=ROOT)
    if bundle.stat().st_size != len(expected) or bundle.read_bytes() != expected:
        raise ValueError("Input differs from the named commit's rehearsal bundle")
    with ZipFile(io.BytesIO(expected)) as archive:
        for name in sorted(hub_bundle.FILES | {hub_bundle.INVENTORY}):
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))
    return sha256(expected).hexdigest()


def notices(target):
    target.mkdir()
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", target / "CPython.txt")
    versions = {"CPython": sys.version.split()[0]}
    for name in ("pyinstaller", "pyinstaller-hooks-contrib", "opencv-contrib-python-headless",
                 "numpy", "psutil", "webauthn", "cryptography", "cffi", "pycparser", "pyOpenSSL",
                 "typing_extensions", "pyasn1", "pyasn1_modules", "cbor2", "packaging", "setuptools"):
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        versions[name] = dist.version
        for item in dist.files or ():
            if (not item.parts[0].endswith(".dist-info") or ".." in item.parts or item.is_absolute()
                    or not item.name.lower().startswith(("license", "copying", "notice"))):
                continue
            dest = target / name / Path(*item.parts[1:])
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item.locate(), dest)
    return versions


def freeze(revision, bundle, output):
    if sys.version_info[:2] != (3, 12) or sysconfig.get_platform() != "win-amd64":
        raise RuntimeError("Use CPython 3.12 for Windows x64")
    if output.suffix != ".zip" or output.exists():
        raise ValueError("Choose a fresh .zip destination")
    with TemporaryDirectory(prefix="guardian-") as tmp:
        root = Path(tmp)
        src = root / "src"
        package_digest = unpack(revision, bundle, src)
        # The launcher comes from the same commit, outside the portable hub bundle.
        launcher = subprocess.check_output(
            ["git", "--no-replace-objects", "cat-file", "blob",
             revision + ":tools/windows_candidate/launch.py"],
            cwd=ROOT, env=hub_bundle._git_environment(), timeout=30)
        (src / "launch.py").write_bytes(launcher)
        # Turn the namespace into a regular local package for PyInstaller's module graph.
        (src / "hub" / "__init__.py").touch()
        env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(root / "cache"))
        env.pop("PYTHONPATH", None)
        env.pop("PYTHONHOME", None)
        command = [sys.executable, "-I", "-m", "PyInstaller", "--noconfirm", "--noupx",
                   "--onedir", "--name", "GuardianHub", "--log-level", "WARN",
                   "--paths", str(src), "--exclude-module", "tkinter"]
        for folder in ("hub/models", "hub/web", "tests/fixtures"):
            command.extend(["--add-data", f"{folder}:{folder}"])
        command.extend(["--add-data", "bundle.json:.", "launch.py"])
        subprocess.run(command, cwd=src, env=env, check=True, timeout=480)
        dist = src / "dist" / "GuardianHub"
        versions = notices(dist / "notices")
        info = {"component": "guardianhub-windows-demo", "revision": revision,
                "source_bundle_sha256": package_digest, "packages": versions}
        (dist / "build.json").write_text(json.dumps(info, sort_keys=True, indent=2) + "\n", "utf8")
        # Keep the output separate from the build tree, then exercise exactly the
        # files a user would extract, without access to the checkout via cwd.
        package = root / "candidate.zip"
        with ZipFile(package, "x", compression=ZIP_DEFLATED, compresslevel=3) as z:
            for path in sorted(dist.rglob("*")):
                if path.is_file():
                    z.write(path, path.relative_to(dist.parent).as_posix())
        smoke = root / "test"
        with ZipFile(package) as z:
            z.extractall(smoke)
        subprocess.run([smoke / "GuardianHub" / "GuardianHub.exe", "--self-test"],
                       cwd=smoke, env=env, check=True, timeout=90)
        with package.open("rb") as inp, output.open("xb") as out:
            shutil.copyfileobj(inp, out)
        print(f"Windows x64 demo {revision} sha256={sha256(output.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="full Git commit ID")
    parser.add_argument("bundle", type=Path, help="already built hub-rehearsal ZIP")
    parser.add_argument("output", type=Path, help="new Windows demo ZIP")
    args = parser.parse_args()
    freeze(args.revision, args.bundle, args.output)
