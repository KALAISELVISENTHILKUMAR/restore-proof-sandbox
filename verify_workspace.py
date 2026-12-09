"""Compare authorized staged restore files against a fixed local hash manifest."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys

MAX_FILE = 8 << 20
HASH = re.compile(r"[0-9a-f]{64}")


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate manifest path")
        result[key] = value
    return result


def load_manifest(path):
    with path.open("rb") as src:
        raw = src.read(65537)
    if len(raw) > 65536:
        raise ValueError("manifest exceeds 64 KiB")
    doc = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(doc, dict) or not 1 <= len(doc) <= 64:
        raise ValueError("manifest must map 1–64 relative paths to SHA-256 hashes")
    for name, digest in doc.items():
        parts = PurePosixPath(name)
        if (not name or name == "." or parts.is_absolute() or parts.as_posix() != name
                or ".." in parts.parts or any(c in name for c in "\\\x00:")):
            raise ValueError("manifest has a non-canonical relative path")
        if not isinstance(digest, str) or not HASH.fullmatch(digest):
            raise ValueError("expected lowercase SHA-256")
    return doc


def compare(root, expected):
    differences = []
    for name, wanted in sorted(expected.items()):
        node = root
        try:
            parts = PurePosixPath(name).parts
            for part in parts:
                node = node / part
                mode = node.lstat().st_mode
                if stat.S_ISLNK(mode):
                    raise ValueError("symlink")
            if not stat.S_ISREG(mode):
                raise ValueError("not a regular file")
            with node.open("rb") as source:
                data = source.read(MAX_FILE + 1)
            if len(data) > MAX_FILE:
                raise ValueError("file bounds exceeded")
            if hashlib.sha256(data).hexdigest() != wanted:
                differences.append({"path": name, "reason": "hash_mismatch"})
        except FileNotFoundError:
            differences.append({"path": name, "reason": "missing"})
        except (OSError, ValueError):
            differences.append({"path": name, "reason": "unreadable_or_unsupported"})
    return {"status": "verified" if not differences else "differences",
            "expected_files": len(expected), "differences": differences}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--on-request", action="store_true", help="read scan commands from stdin")
    args = parser.parse_args()
    try:
        root = args.root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("root must be a directory")
        expected = load_manifest(args.manifest)
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Cannot initialize verification: {exc}\n")
    if args.on_request:
        while line := sys.stdin.readline(33):
            if len(line) > 32:
                parser.exit(2, "command too long\n")
            result = compare(root, expected) if line.strip() == "scan" else {"error": "expected scan"}
            print(json.dumps(result, sort_keys=True), flush=True)
        return 0
    result = compare(root, expected)
    print(json.dumps(result, sort_keys=True))
    return int(result["status"] != "verified")


if __name__ == "__main__":
    sys.exit(main())
