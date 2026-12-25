"""Process leases released by the OS, including on abrupt process exit."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import time

if os.name == "nt":
    import msvcrt
else:
    import fcntl


def writer_path(history):
    return Path(str(Path(history).resolve()) + ".writer.lock")


@contextmanager
def lease(path, timeout=0):
    """Lock a stable path. Never replace or remove the file to break a lock."""
    deadline = time.monotonic() + timeout
    with open(path, "a+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        while True:
            try:
                if os.name == "nt":
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(.025)
        try:
            yield True
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
