import hashlib
import json
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class LiveFileCheck(unittest.TestCase):
    def test_checks_actual_changed_bytes_in_one_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            artifact = path / "payload.txt"
            artifact.write_bytes(b"local restored bytes")
            manifest = path / "manifest.json"
            manifest.write_text(json.dumps({artifact.name: hashlib.sha256(artifact.read_bytes()).hexdigest()}))
            args = [path, manifest, "--on-request"]
            with subprocess.Popen([sys.executable, ROOT / 'verify_workspace.py', *args], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True) as process, selectors.DefaultSelector() as ready:
                ready.register(process.stdout, selectors.EVENT_READ)
                try:
                    def invoke(command):
                        process.stdin.write(command + "\n")
                        process.stdin.flush()
                        self.assertTrue(ready.select(timeout=4), "no reply during open pipe")
                        return json.loads(process.stdout.readline())

                    original = artifact.read_bytes()
                    first = invoke('scan')
                    artifact.write_bytes(original + b"modified")
                    second = invoke('scan')
                    artifact.write_bytes(original)
                    self.assertEqual(first, invoke('scan'))
                    self.assertIn("error", invoke("typo"))
                    self.assertEqual(first["status"], "verified")
                    self.assertEqual(second["differences"], [{"path": artifact.name, "reason": "hash_mismatch"}])
                    artifact.unlink()
                    self.assertEqual(invoke("scan")["differences"][0]["reason"], "missing")
                    process.stdin.close()
                    self.assertEqual(process.wait(timeout=4), 0)
                finally:
                    if process.poll() is None:
                        process.kill()
