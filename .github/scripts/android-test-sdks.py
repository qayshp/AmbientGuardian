"""Stage pinned Robolectric 4.14.1 JARs before CI tests. No Android device needed."""
import argparse
from hashlib import file_digest
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
import time
from urllib.error import HTTPError
from urllib.request import urlopen

ORIGINS = ("https://maven-central.storage-download.googleapis.com", "https://repo.maven.apache.org")
PACKAGE = "maven2/org/robolectric/android-all-instrumented"
# Clock and Day Clock exercise APIs 28 and 33, with compile resources from 35.
IMAGES = {
    "9-robolectric-4913185-2-i7": (106130412, "dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7"),
    "13-robolectric-9030017-i7": (163233590, "1c3fd182c03d47626686ca3b39c4ec5bdb0898b1056f4eb8f96f32c6209a5c04"),
    "15-robolectric-12650502-i7": (199527464, "33c2d7cc4186d4605269d5d411fa1818972c5b30a9f70bfbbd3d430b076af52f"),
}


def valid(path, size, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == digest


def stage(folder, version, size, digest, *, sources=None):
    # Share availability across the entire preparation run. Respect throttling even
    # if the server does not specify a retry delay.
    if sources is None:
        sources = list(ORIGINS)
    target = folder / f"android-all-instrumented-{version}.jar"
    if valid(target, size, digest):
        return "verified cache"
    with NamedTemporaryFile(dir=folder, delete=False) as tmp:
        partial = Path(tmp.name)
    try:
        for attempt in range(3):
            origin = sources[0]
            try:
                url = f"{origin}/{PACKAGE}/{version}/{target.name}"
                with urlopen(url, timeout=30) as response, partial.open("wb") as out:
                    left = size
                    while left:
                        chunk = response.read(min(left, 1024 * 1024))
                        if not chunk:
                            raise OSError("Incomplete Robolectric download")
                        out.write(chunk)
                        left -= len(chunk)
                    if response.read(1):
                        raise ValueError("Oversized Robolectric download")
                break
            except (HTTPException, OSError) as error:
                sources.pop(0)
                if isinstance(error, HTTPError) and (error.code == 429 or error.headers.get("Retry-After")):
                    print(f"Leaving {origin} unused for the rest of this run (HTTP {error.code})", flush=True)
                else:
                    sources.append(origin)
                if attempt == 2 or not sources:
                    raise
                print(f"Retrying download for {version} from {sources[0]}", flush=True)
                time.sleep(5 * (attempt + 1))
        if not valid(partial, size, digest):
            raise ValueError(f"Robolectric digest mismatch for {version}")
        partial.replace(target)
        return "verified download"
    finally:
        partial.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Dedicated SDK cache outside the checkout")
    folder = parser.parse_args().folder
    folder.mkdir(parents=True, exist_ok=True)
    available = list(ORIGINS)
    for version, expected in IMAGES.items():
        print(version, stage(folder, version, *expected, sources=available), flush=True)
