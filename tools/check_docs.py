"""Check relative inline links in tracked Markdown using only Git and Python."""
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?:<([^>]+)>|([^)\s]+))(?:\s+\"[^\"]*\")?\)")


def prose(text):
    """Skip fenced examples. Keep source line numbers for diagnostics."""
    fence = None
    for line_no, line in enumerate(text.splitlines(), 1):
        match = re.match(r"^ {0,3}(\x60{3,}|~{3,})", line)
        if fence:
            if match and match[1].startswith(fence) and not line[match.end():].strip():
                fence = None
        elif match:
            fence = match[1]
        else:
            yield line_no, line


def anchors(text):
    """Approximate GitHub IDs for the ATX headings and explicit anchors in this repo."""
    seen = set()
    for _, line in prose(text):
        seen.update(re.findall(r'<a\s+(?:id|name)="([^"]+)"', line))
        match = re.match(r"^ {0,3}#{1,6}\s+(.+)", line)
        if not match:
            continue
        title = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", match[1].strip().lower())
        base = re.sub(r"[^\w -]", "", title).replace(" ", "-")
        candidate = base
        suffix = 0
        while candidate in seen:
            suffix += 1
            candidate = f"{base}-{suffix}"
        seen.add(candidate)
    return seen


def check(files, docs):
    # Match Git's spelling exactly even on case-insensitive filesystems.
    paths = set(files)
    for filename in files:
        paths.update(map(str, PurePosixPath(filename).parents))
    headings = {name: anchors(text) for name, text in docs.items()}
    count, failures = 0, []
    for name, text in docs.items():
        for line_no, line in prose(text):
            for match in LINK.finditer(line):
                target = urlsplit(match[1] or match[2])
                if target.scheme or target.netloc:
                    continue
                count += 1
                path = posixpath.normpath(posixpath.join(posixpath.dirname(name),
                                                        unquote(target.path))) if target.path else name
                if path not in paths:
                    failures.append(f"{name}:{line_no} missing tracked path or incorrect case")
                elif path in headings and target.fragment and unquote(target.fragment) not in headings[path]:
                    failures.append(f"{name}:{line_no} missing Markdown anchor")
    return count, failures


def main():
    result = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    files = set(result.decode("utf-8").split("\0")) - {""}
    docs = {}
    for name in sorted(files):
        if name.lower().endswith(".md"):
            path = ROOT / name
            if path.resolve() != path or not path.is_file():
                raise SystemExit(f"Expected a regular tracked file at {name}")
            docs[name] = path.read_text(encoding="utf-8-sig")
    count, failures = check(files, docs)
    print(f"{len(docs)} Markdown files, {count} relative links, {len(failures)} failures")
    for failure in failures:
        print(failure)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
