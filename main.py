"""Restore and independently verify only generated local demonstration fixtures."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys
from tempfile import TemporaryDirectory

FIXTURE = {"app/settings.json": b'{"mode":"synthetic"}\n', "data/readme.txt": b"local backup demo\n"}


def snapshot(source):
    return {p.relative_to(source).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(source.rglob("*")) if p.is_file()}


def inventory(expected, actual):
    return {"missing": sorted(expected.keys() - actual.keys()),
            "unexpected": sorted(actual.keys() - expected.keys()),
            "changed": sorted(k for k in expected.keys() & actual.keys() if expected[k] != actual[k])}


def drill(fault):
    with TemporaryDirectory(prefix="fixture-restore-") as tmp:
        base = Path(tmp)
        source, backup, restore = (base / name for name in ("origin", "backup", "restore"))
        for name, data in FIXTURE.items():
            target = source / PurePosixPath(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        manifest = snapshot(source)
        shutil.copytree(source, backup)
        expected_digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
        shutil.rmtree(source)
        if fault == "missing":
            (backup / "data/readme.txt").unlink()
        if fault == "corruption":
            (backup / "app/settings.json").write_bytes(b"damaged fixture")
        if fault == "unexpected":
            (backup / "extraneous-demo.txt").write_text("synthetic extra", encoding="utf-8")
        shutil.copytree(backup, restore)
        observed_manifest = snapshot(restore)
        differences = inventory(manifest, observed_manifest)
        proof = {"ok": not any(differences.values()), "fault": fault,
                 "manifest_sha256": expected_digest, "expected": manifest, "observed": observed_manifest,
                 "verification": differences, "steps": ["generated fixtures", "snapshotted", "copied backup",
                    "removed synthetic original", "restored into separate directory", "verified restored bytes"]}
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fault", choices=["none", "missing", "corruption", "unexpected"], default="none")
    args = parser.parse_args()
    try:
        result = drill(args.fault)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result["ok"] else 1
    except OSError as exc:
        print(f"Drill error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
