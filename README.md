# Restore Proof Sandbox

Run an isolated recovery drill and compare expected and restored bytes. The CLI creates and removes its own synthetic files under a temporary directory.

## Quick start

Python 3.11+; no dependencies or network.

```sh
python main.py --fault none
python -m unittest -v
```

Try --fault corruption, --fault missing or --fault unexpected. A healthy drill exits 0; verification differences exit 1; operational errors exit 2. Output includes expected and restored hashes and the exact differences.

## Scope and limitations

Models a local file copy, not a production backup product. Does not read any user files or verify data centers, permissions, metadata, RTO or chained backups.

AI-assisted portfolio starter; verified against local synthetic fixtures, not deployed.

## Versioned recovery drill

```sh
python versions.py --restore update --rpo-minutes 60 --rto-ms 3000
python versions.py --restore baseline --rpo-minutes 60 --rto-ms 3000
python versions.py --restore latest --fault corrupt
```

The second run should exit 1 (90 simulated minutes of data loss); the third
should exit 1 without publishing anything. Versions chain parent IDs and
incremental path changes, using tombstones for deletes and deduplicating byte
storage by SHA-256. The selected version materializes into a staged directory;
files are hashed again before an atomic rename. The returned journal records
selection, staging and verification. Time is measured locally from selection
through verification and rename; it does not predict a real system's RTO. The
whole drill stays in an auto-cleaned temp directory. Versioned recovery does not
resume a crashed process, verify signed manifests or preserve OS metadata.

## Verify a staged local restore, without writing to it

Use `python3 verify_workspace.py AUTHORIZED_STAGE TRUSTED_MANIFEST.json` where the manifest is a JSON object from canonical relative POSIX paths to lowercase SHA-256 hashes independently captured from known-good files. Choose a stable directory you own or are authorized to read, and freeze changes during each scan. Example with disposable local data:

```sh
demo=$(mktemp -d)
mkdir "$demo/restored"
printf 'restored test bytes\n' > "$demo/restored/demo.txt"
python3 -c 'from hashlib import sha256; from pathlib import Path; import json,sys; print(json.dumps({"demo.txt": sha256(Path(sys.argv[1]).read_bytes()).hexdigest()}))' "$demo/restored/demo.txt" > "$demo/manifest.json"
printf 'scan\n' | python3 verify_workspace.py "$demo/restored" "$demo/manifest.json" --on-request
```

Expect verified. An edited file reports hash_mismatch, and an absent expected file reports missing. Symlinks, non-regular files and over-limit data are not accepted as evidence. The verifier reads at most 64 listed files of 8 MiB each, with a 64 KiB manifest cap. It only audits listed names: it does not discover unexpected files, verify a signature or metadata, restore anything, establish RTO/RPO, or publish data. The original sandbox still never reads user data.

With --on-request each scan command returns immediately in a live pipe after reading current bytes; the manifest is fixed until a restart and verdicts are in the JSON. Without it, differences exit 1, valid success exits 0 and initialization errors exit 2. Do not use with a concurrently changing or hostile directory; reads across multiple files are not a filesystem snapshot.
