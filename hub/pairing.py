"""Dashboard roster and private credential bindings. No discovery or enrollment."""
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat

from .core import parse_source
from .history import unique_fields


@dataclass(frozen=True)
class Binding:
    environment: str | None
    path: Path | None
    fingerprint: str | None

    def resolve(self):
        """Return only a previously authorized credential, or leave this source unknown."""
        if self.path is None:
            token = os.environ.get(self.environment)
        else:
            try:
                info = self.path.lstat()
                if (not stat.S_ISREG(info.st_mode) or info.st_size > 258 or
                        (os.name == "posix" and (info.st_mode & 0o077 or info.st_uid != os.getuid()))):
                    return None
                with self.path.open("rb") as stream:
                    token = stream.read(259).decode("ascii").rstrip("\r\n")
            except (OSError, UnicodeError):
                return None
        if not token or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{1,256}", token):
            return None
        if self.fingerprint and not hmac.compare_digest(
                hashlib.sha256(token.encode("ascii")).hexdigest(), self.fingerprint):
            return None
        return token


def dashboard_sources(path, *, data=None):
    """Validate the stable roster now, resolve each credential in its own worker."""
    text = path.read_text(encoding="utf-8-sig") if data is None else data.decode("utf-8-sig")
    document = json.loads(text, object_pairs_hook=unique_fields)
    rows = document.get("sources") if isinstance(document, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 16:
        raise ValueError("Expected 1–16 configured sources.")
    result = []
    ids, routes, credentials, pins = set(), set(), set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) - {"id", "url", "token_env", "token_file", "token_sha256"}:
            raise ValueError("Invalid source configuration.")
        name, url = row.get("id"), row.get("url")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", name) or name in ids:
            raise ValueError("Use unique short source IDs.")
        if not isinstance(url, str) or not url.isascii() or any(ord(c) <= 32 or ord(c) == 127 for c in url):
            raise ValueError("Choose a stable source URL.")
        parts = parse_source(url)
        default_port = 443 if parts.scheme == "https" else 80
        endpoint = (parts.scheme, parts.hostname, parts.port or default_port, parts.path or "/v1/frame")
        if parts.port == 0 or endpoint in routes:
            raise ValueError("Use distinct approved source endpoints.")
        env, filename = row.get("token_env"), row.get("token_file")
        if ("token_env" in row) == ("token_file" in row):
            raise ValueError("Choose one credential binding per source.")
        pin = row.get("token_sha256")
        if "token_file" in row or "token_sha256" in row:
            if not isinstance(pin, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", pin) or pin.lower() in pins:
                raise ValueError("Use a distinct, previously verified node token fingerprint.")
            pin = pin.lower()
            pins.add(pin)
        token_path = None
        if "token_env" in row:
            if (not isinstance(env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", env)
                    or env.upper() == "AMBIENTGUARDIAN_VIEWER_TOKEN"):
                raise ValueError("Invalid token environment variable.")
            key = os.path.normcase(env)
        else:
            if not isinstance(filename, str) or not filename or "\0" in filename:
                raise ValueError("Choose a private token file.")
            token_path = path.parent / filename
            key = token_path.resolve()
            if key == path.resolve() or key.is_relative_to(Path(__file__).resolve().parents[1]):
                raise ValueError("Keep node token files separate and outside the repository.")
        if key in credentials:
            raise ValueError("Use a separate credential binding for each source.")
        ids.add(name)
        routes.add(endpoint)
        credentials.add(key)
        result.append((name, url, Binding(env, token_path, pin)))
    return result
