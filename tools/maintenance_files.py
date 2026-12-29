"""Replace small, operator-pinned files under the caller's exclusive lock.

The caller owns the trusted paths, journal, recovery after interruption and
service lifecycle. Only each individual rename is atomic. Never use for data.
"""
from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
import time


@dataclass(frozen=True)
class Replacement:
    target: Path
    backup: Path
    staged: Path
    old_sha: str
    new_sha: str


def _read(path, expected, seen=None):
    for part in (path, *path.absolute().parents):
        if part.is_symlink() or part.is_junction():
            raise ValueError("linked maintenance path")
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("expected a single regular file")
    if seen is not None:
        key = (info.st_dev, info.st_ino)
        if key in seen:
            raise ValueError("duplicate maintenance file")
        seen.add(key)
    data = path.read_bytes()
    if sha256(data).hexdigest() not in expected:
        raise ValueError("unexpected maintenance file digest")
    return data


def _write(target, data, before, after):
    # Some Windows readers briefly hold a non-sharing handle.
    output = NamedTemporaryFile(dir=target.parent, delete=False)
    temp = Path(output.name)
    try:
        with output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        _read(temp, (after,))
        for attempt in range(6):
            current = _read(target, before)
            if current == data:
                return
            try:
                os.replace(temp, target)
                break
            except OSError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 5:
                    raise
                time.sleep(0.1)
        _read(target, (after,))
    finally:
        temp.unlink(missing_ok=True)


def verify_installed(items, *, restored=False) -> None:
    """Recheck the entire running set after a restart without requiring staging."""
    seen = set()
    for item in items:
        _read(item.target, (item.old_sha if restored else item.new_sha,), seen)
    if not seen:
        raise ValueError("empty installation")


def switch(items, *, restore=False) -> None:
    """Activate only from the old set. Restore mixed sets without any candidate files."""
    seen = set()
    plan = []
    targets = []
    for item in items:
        for value in (item.old_sha, item.new_sha):
            if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{64}", value):
                raise ValueError("invalid SHA-256 pin")
        old = _read(item.backup, (item.old_sha,), seen)
        new = None if restore else _read(item.staged, (item.new_sha,), seen)
        allowed = (item.old_sha, item.new_sha) if restore else (item.old_sha,)
        current = _read(item.target, allowed, seen)
        targets.append((item.target, item.old_sha if restore else item.new_sha))
        if current != (old if restore else new):
            plan.append((item, old, new))
    if not seen:
        raise ValueError("empty maintenance batch")

    attempted = []
    try:
        for item, old, new in plan:
            if restore:
                _write(item.target, old, (item.new_sha, item.old_sha), item.old_sha)
            else:
                attempted.append((item, old))
                _write(item.target, new, (item.old_sha,), item.new_sha)
        for target, expected in targets:
            _read(target, (expected,))
    except BaseException as failure:
        for item, old in reversed(attempted):
            try:
                _write(item.target, old, (item.new_sha, item.old_sha), item.old_sha)
            except Exception:
                failure.add_note("File recovery incomplete. Verify the batch before restart.")
        raise
