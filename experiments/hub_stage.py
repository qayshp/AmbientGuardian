"""One offline staging rehearsal with an independently provided disposable trust anchor.

Tests supply the inputs. There is no command, configuration loader, network, persistent
release state, installation step or invocation of a staged program.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile, ZIP_STORED

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

MAX_PACKAGE = 17 * 1024 * 1024
MAX_JSON = 64 * 1024
MAX_FILES = 128
COMPONENT = "hub-rehearsal"
REQUIREMENTS = "hub/requirements.txt"


class Rejected(ValueError):
    """Only short, fixed reason codes leave this boundary."""


@dataclass(frozen=True)
class Expected:
    """Values from the trusted test harness, never from the downloaded ZIP."""
    signer: Ed25519PublicKey
    repository: str
    workflow: str
    revision: str
    channel: str
    protocol: int
    highest_attempt: int
    requires_sha256: str
    paths: frozenset[str]


def _require(ok, reason):
    if not ok:
        raise Rejected(reason)


def _unique(pairs):
    doc = dict(pairs)
    _require(len(pairs) == len(doc), "duplicate_field")
    return doc


def _json(raw):
    _require(type(raw) is bytes and len(raw) <= MAX_JSON, "metadata_size")
    try:
        return json.loads(raw.decode("utf8"), object_pairs_hook=_unique)
    except Rejected:
        raise
    except (ValueError, RecursionError):
        raise Rejected("invalid_metadata") from None


def _safe_path(name):
    # The small sample runtime uses only ASCII lower-case names plus two notices.
    if not isinstance(name, str) or len(name) > 180 or not name.startswith(("hub/", "tests/fixtures/")):
        return False
    for part in name.split("/"):
        if (not re.fullmatch("[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part) or part.endswith(".")
                or re.fullmatch(r"(?i:con|prn|aux|nul|com[0-9]|lpt[0-9])", part.split(".")[0])):
            return False
    return True


def _verify(expected, now, statement, signature, package):
    _require(isinstance(expected, Expected) and isinstance(expected.signer, Ed25519PublicKey)
             and type(now) is int and now >= 0 and type(expected.highest_attempt) is int
             and expected.highest_attempt >= 0 and type(expected.protocol) is int
             and expected.protocol > 0 and type(expected.paths) is frozenset
             and REQUIREMENTS in expected.paths and len(expected.paths) <= MAX_FILES
             and all(_safe_path(p) for p in expected.paths)
             and len({p.lower() for p in expected.paths}) == len(expected.paths)
             and all(isinstance(v, str) and v for v in (expected.workflow, expected.channel,
                     expected.repository, expected.revision, expected.requires_sha256))
             and re.fullmatch("[0-9a-f]{40}", expected.revision)
             and re.fullmatch("[0-9a-f]{64}", expected.requires_sha256), "invalid_expectation")
    _require(type(statement) is bytes and len(statement) <= MAX_JSON, "metadata_size")
    _require(type(package) is bytes and 0 < len(package) <= MAX_PACKAGE, "package_size")
    _require(type(signature) is bytes and len(signature) == 64, "signature")
    try:
        expected.signer.verify(signature, statement)
    except InvalidSignature:
        raise Rejected("signature") from None

    claims = _json(statement)
    fixed = {"format": 1, "component": COMPONENT, "repository": expected.repository,
             "workflow": expected.workflow, "revision": expected.revision,
             "channel": expected.channel, "protocol": expected.protocol,
             "requires_sha256": expected.requires_sha256, "size": len(package),
             "sha256": sha256(package).hexdigest()}
    _require(type(claims) is dict and claims.keys() == fixed.keys() | {"expires", "sequence"}
             and all(type(claims[k]) is type(v) and claims[k] == v for k, v in fixed.items()),
             "statement_mismatch")
    _require(type(claims["sequence"]) is int and claims["sequence"] > expected.highest_attempt,
             "sequence")
    _require(type(claims["expires"]) is int and claims["expires"] > now, "expired")


def _unpack(expected, package):
    try:
        with ZipFile(io.BytesIO(package)) as archive:
            members = archive.infolist()
            _require(len(members) == len(expected.paths) + 1
                     and {m.filename for m in members} == expected.paths | {"bundle.json"},
                     "member_set")
            _require(sum(m.file_size for m in members) <= MAX_PACKAGE and not archive.comment,
                     "expanded_size")
            for m in members:
                _require(m.filename == m.orig_filename and m.compress_type == ZIP_STORED
                         and m.compress_size == m.file_size > 0 and not m.flag_bits
                         and m.create_system == 3 and m.external_attr == 0o100644 << 16
                         and not m.extra and not m.comment, "member_type")
            inv = _json(archive.read("bundle.json"))
            _require(type(inv) is dict and set(inv) == {"files", "component", "revision", "format"}
                     and type(inv["format"]) is int and inv["format"] == 1
                     and inv["component"] == COMPONENT and inv["revision"] == expected.revision,
                     "inventory_header")
            payload = {name: archive.read(name) for name in sorted(expected.paths)}
            rows = [{"path": name, "size": len(data), "sha256": sha256(data).hexdigest()}
                    for name, data in payload.items()]
            _require(inv["files"] == rows and all(type(r["size"]) is int for r in inv["files"]),
                     "inventory_contents")
            _require(sha256(payload[REQUIREMENTS]).hexdigest() == expected.requires_sha256,
                     "requirements")
            return payload
    except Rejected:
        raise
    except (BadZipFile, ValueError, NotImplementedError, OSError, RuntimeError, EOFError):
        raise Rejected("archive") from None


@contextmanager
def stage(expected, now, statement, signature, package):
    """Yield an unexecuted, temporary copy only after verifying the complete input."""
    _verify(expected, now, statement, signature, package)
    payload = _unpack(expected, package)
    with TemporaryDirectory(prefix="ag-stage-test-") as scratch:
        root = Path(scratch)
        for name, content in payload.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as output:
                output.write(content)
            _require(path.read_bytes() == content, "staging_io")
        yield root
