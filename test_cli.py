import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent


def run(*args):
    return subprocess.run([sys.executable, "main.py", *args], cwd=HERE,
                          capture_output=True, text=True)


class CliTest(unittest.TestCase):
    def test_demo(self):
        a = run()
        self.assertEqual(a.returncode, 0, a.stderr)
        report = json.loads(a.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["observed"], report["expected"])
        self.assertEqual(len(report["manifest_sha256"]), 64)

    def test_failure_or_variation(self):
        for fault, key, filename in [
            ("missing", "missing", "data/readme.txt"),
            ("corruption", "changed", "app/settings.json"),
            ("unexpected", "unexpected", "extraneous-demo.txt"),
        ]:
            with self.subTest(fault=fault):
                a = run("--fault", fault)
                self.assertEqual(a.returncode, 1, a.stderr)
                proof = json.loads(a.stdout)
                self.assertFalse(proof["ok"])
                self.assertEqual(proof["verification"][key], [filename])

    def test_invalid_input(self):
        self.assertEqual(run("--fault", "unknown").returncode, 2)

class VersionDrillTests(unittest.TestCase):
    def run_drill(self, *args):
        return subprocess.run([sys.executable, "versions.py", *args], cwd=HERE,
                              text=True, capture_output=True)

    def test_incremental_restore_point_and_tombstone(self):
        a = self.run_drill("--restore", "update", "--rto-ms", "5000")
        self.assertEqual(a.returncode, 0, a.stderr)
        report = json.loads(a.stdout)
        self.assertEqual(report["simulated_data_loss_minutes"], 50)
        self.assertEqual(report["manifest_chain"][1]["delta"]["data/drop.txt"], None)
        self.assertEqual(report["expected"], report["observed"])
        self.assertEqual(report["journal"][-1]["stage"], "published_in_sandbox")

    def test_budget_and_corruption_have_distinct_results(self):
        r = self.run_drill("--restore", "baseline", "--rpo-minutes", "20")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(json.loads(r.stdout)["rpo_met"])
        r = self.run_drill("--restore", "latest", "--fault", "corrupt")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(json.loads(r.stdout)["published"])
