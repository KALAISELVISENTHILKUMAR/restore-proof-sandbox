"""Versioned, content-addressed recovery across synthetic local snapshots."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import perf_counter
import sys

REVISIONS = (("baseline", 0, {"data/a.txt": b"first", "data/drop.txt": b"remove"}),
             ("update", 40, {"data/a.txt": b"second", "nested/b.txt": b"added"}),
             ("latest", 90, {"data/a.txt": b"second", "nested/b.txt": b"new"}))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def validate_path(name):
    p = PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or len(p.parts) < 2:
        raise ValueError("manifest path outside permitted fixture shape")
    return p


def make_snapshots(store):
    last, chain = {}, []
    for identifier, minute, files in REVISIONS:
        current = {}
        for path, content in files.items():
            validate_path(path)
            digest = sha(content)
            current[path] = digest
            blob = store / digest
            if not blob.exists():
                blob.write_bytes(content)
        delta = {k: v for k, v in current.items() if last.get(k) != v}
        delta.update({k: None for k in last.keys() - current.keys()})
        chain.append({"id": identifier, "minute": minute, "parent": chain[-1]["id"] if chain else None,
                      "delta": delta})
        last = current
    return chain


def materialize(chain, recovery_id):
    expected, last = {}, None
    for snapshot in chain:
        if snapshot["parent"] != last:
            raise ValueError("broken snapshot chain")
        for path, digest in snapshot["delta"].items():
            validate_path(path)
            if digest is None:
                expected.pop(path, None)
            else:
                expected[path] = digest
        if snapshot["id"] == recovery_id:
            return expected, snapshot["minute"]
        last = snapshot["id"]
    raise ValueError("unknown recovery point")


def drill(recovery, rpo, rto, fault):
    with TemporaryDirectory(prefix="versioned-recovery-") as temp:
        root = Path(temp)
        store, staging = root / "blobs", root / "staging"
        store.mkdir()
        staging.mkdir()
        chain = make_snapshots(store)
        (root / "manifests.json").write_text(json.dumps(chain, sort_keys=True), encoding="utf-8")
        journal_path = root / "journal.jsonl"
        steps = []

        def record(stage, **details):
            step = {"stage": stage, **details}
            steps.append(step)
            with journal_path.open("a", encoding="utf-8") as journal:
                journal.write(json.dumps(step, sort_keys=True) + "\n")

        expected, captured_minute = materialize(json.loads((root/"manifests.json").read_text()), recovery)
        start = perf_counter()
        record("recovery_point_selected", recovery=recovery)
        if fault == "corrupt":
            (store / next(iter(expected.values()))).write_bytes(b"synthetic corruption")
        for name, digest in sorted(expected.items()):
            content = (store / digest).read_bytes()
            if sha(content) != digest:
                record("failed_blob_verification", path=name)
                return {"verified": False, "published": False, "journal": steps}
            output = staging / validate_path(name)
            output.parent.mkdir(exist_ok=True, parents=True)
            output.write_bytes(content)
            record("staged", path=name)
        observed = {p.relative_to(staging).as_posix(): sha(p.read_bytes()) for p in staging.rglob("*") if p.is_file()}
        if observed != expected:
            record("failed_staging_verification")
            return {"verified": False, "published": False, "journal": steps}
        record("verified")
        staging.rename(root / "verified-recovery")  # Atomic rename within one local filesystem.
        record("published_in_sandbox")
        elapsed = (perf_counter() - start) * 1000
        gap = chain[-1]["minute"] - captured_minute
        return {"verified": True, "published": True, "recovery": recovery,
                "simulated_data_loss_minutes": gap, "rpo_budget_minutes": rpo, "rpo_met": gap <= rpo,
                "local_recovery_elapsed_ms": round(elapsed, 3), "rto_budget_ms": rto, "rto_met": elapsed <= rto,
                "manifest_chain": chain, "expected": expected, "observed": observed, "journal": steps}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--restore", required=True, choices=[r[0] for r in REVISIONS])
    p.add_argument("--rpo-minutes", type=int, default=60)
    p.add_argument("--rto-ms", type=int, default=1000)
    p.add_argument("--fault", choices=["none","corrupt"], default="none")
    a = p.parse_args()
    if a.rpo_minutes < 0 or a.rto_ms <= 0:
        p.error("budgets must be nonnegative RPO and positive RTO")
    result = drill(a.restore, a.rpo_minutes, a.rto_ms, a.fault)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if all(result.get(k) for k in ("verified", "rpo_met", "rto_met")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
