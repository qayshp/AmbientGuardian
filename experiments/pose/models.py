"""Explicit, checksummed setup for the optional OpenCV Zoo photo experiment."""

import argparse
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

REVISION = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
DEFAULT_DIR = Path(__file__).resolve().parents[2] / ".private" / "pose-models"
# Upstream directory, filename, bytes, SHA-256 for the full Git LFS object.
ASSETS = (
    (
        "person_detection_mediapipe",
        "person_detection_mediapipe_2023mar.onnx",
        11990159,
        "47fd5599d6fa17608f03e0eb0ae230baa6e597d7e8a2c8199fe00abea55a701f",
    ),
    (
        "pose_estimation_mediapipe",
        "pose_estimation_mediapipe_2023mar.onnx",
        5557238,
        "9d89c599319a18fb7d2e28451a883476164543182bafca5f09eb2cf767ed2f3f",
    ),
)


def verified(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == digest


def model_files(directory=DEFAULT_DIR):
    paths = []
    for _, filename, size, digest in ASSETS:
        path = Path(directory) / filename
        if not verified(path, size, digest):
            raise ValueError(
                f"Missing or invalid {filename}. Run python -m experiments.pose.models."
            )
        paths.append(str(path))
    return paths


def install(directory=DEFAULT_DIR, *, assets=ASSETS):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for model, filename, size, digest in assets:
        path = directory / filename
        if not verified(path, size, digest):
            url = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/{REVISION}/models/{model}/{filename}"
            temporary = None
            try:
                with (
                    urlopen(url, timeout=30) as response,
                    NamedTemporaryFile(dir=directory, delete=False) as out,
                ):
                    temporary = Path(out.name)
                    actual = sha256()
                    count = 0
                    while block := response.read(65536):
                        count += len(block)
                        if count > size:
                            raise ValueError(f"Oversize download for {filename}")
                        actual.update(block)
                        out.write(block)
                if count != size or actual.hexdigest() != digest:
                    raise ValueError(f"Invalid download for {filename}")
                temporary.replace(path)
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)
        print(f"Verified {filename} ({size} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIR)
    install(parser.parse_args().directory)
