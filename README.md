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
