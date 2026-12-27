"""Build a small offline copy of the approved checker. No GitHub token or private files."""
import argparse
from hashlib import sha256
import io
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = ("experiments/hub_bundle.py", "tools/hub_pull.py")
ENTRY = b"from tools.hub_pull import main\nraise SystemExit(main())\n"


def build(output):
    if output.suffix != ".pyz":
        raise ValueError("Choose a new .pyz destination")
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as app:
        for name in ("tools/__init__.py", "experiments/__init__.py"):
            app.writestr(ZipInfo(name), b"")
        for name in FILES:
            source = (ROOT / name).read_bytes().replace(b"\r\n", b"\n")
            compile(source, name, "exec")
            app.writestr(ZipInfo(name), source)
        app.writestr(ZipInfo("__main__.py"), ENTRY)
    data = buffer.getvalue()
    with output.open("xb") as stream:
        stream.write(data)
    return sha256(data).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(build(parser.parse_args().output))
