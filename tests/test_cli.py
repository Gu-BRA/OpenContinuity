import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/source.csv"
TARGET = ROOT / "examples/target.csv"


class CliTests(unittest.TestCase):
    def run_cli(self, source=SOURCE, target=TARGET, source_profile="decimal_comma",
                target_profile="decimal_point", mode="preflight", extra=()):
        return subprocess.run(
            [sys.executable, "-m", "opencontinuity", "audit", str(source), str(target),
             "--source-profile", source_profile, "--target-profile", target_profile,
             "--mode", mode, *extra],
            cwd=ROOT, capture_output=True, text=True, timeout=10, check=False,
        )

    def test_demo_discrepancies_exit_one_with_json(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(result.stdout)
        self.assertFalse(data["passed"])
        self.assertEqual(data["summary"]["findings"], {"equivalent": 1, "missing": 1, "modified": 1, "unexpected": 1})
        self.assertEqual(data["summary"]["source_accounted"], 3)
        self.assertEqual(data["summary"]["target_accounted"], 3)
        self.assertEqual(data["verification_mode"], "preflight")
        self.assertIn("not independent evidence", " ".join(data["limitations"]))

    def test_matching_files_exit_zero_but_mode_is_explicit(self):
        for mode in ("preflight", "supplied-destination"):
            result = self.run_cli(target=SOURCE, target_profile="decimal_comma", mode=mode)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            self.assertTrue(data["passed"])
            self.assertEqual(data["verification_mode"], mode)
            self.assertEqual(data["summary"]["findings"], {"identical": 3})

    def test_invalid_path_and_schema_exit_two_without_pass(self):
        with tempfile.TemporaryDirectory() as path:
            bad = Path(path) / "bad.csv"
            bad.write_text("wrong,header\none,two\n")
            for source in (bad, Path(path)/"missing.csv"):
                result = self.run_cli(source=source)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn("source", result.stderr)

    def test_receipt_digest_versions_and_reproducibility(self):
        first, second = self.run_cli(), self.run_cli()
        self.assertEqual(first.stdout, second.stdout)
        data = json.loads(first.stdout)
        self.assertEqual(data["artifacts"]["source"]["sha256"], hashlib.sha256(SOURCE.read_bytes()).hexdigest())
        self.assertEqual(data["artifacts"]["target"]["sha256"], hashlib.sha256(TARGET.read_bytes()).hexdigest())
        self.assertEqual(data["receipt_version"], "0.1")
        self.assertTrue(data["software_version"])
        self.assertTrue(data["policy_id"])

    def test_default_report_does_not_expose_private_values(self):
        result = self.run_cli()
        self.assertNotIn("mass-001", result.stdout)
        self.assertNotIn("72.4", result.stdout)
        self.assertNotIn("2026-01-01", result.stdout)
        self.assertNotIn(str(ROOT), result.stdout)
        data = json.loads(result.stdout)
        self.assertFalse(data["includes_record_values"])

    def test_explicit_values_option(self):
        result = self.run_cli(extra=("--include-values",))
        data = json.loads(result.stdout)
        modified = next(f for f in data["findings"] if f["outcome"] == "modified")
        self.assertTrue(data["includes_record_values"])
        self.assertEqual(modified["record_id"], "mass-001")
        self.assertEqual(modified["source_records"][0]["value"], "72.4")
        self.assertEqual(modified["target_records"][0]["value"], "0")

    def test_no_mode_argument_is_rejected(self):
        result = subprocess.run([sys.executable, "-m", "opencontinuity", "audit", str(SOURCE), str(TARGET),
                                 "--source-profile", "decimal_comma", "--target-profile", "decimal_point"],
                                cwd=ROOT, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 2)

    def test_unit_equivalences_declared_in_receipt_and_conversion_reported(self):
        with tempfile.TemporaryDirectory() as path:
            kg = Path(path) / "kg.csv"
            lb = Path(path) / "lb.csv"
            kg.write_text("record_id,type,observed_at,value,unit\nm-1,body_mass,2026-01-01T11:00:00Z,349.43268555530,kg\n")
            lb.write_text("record_id,type,observed_at,value,unit\nm-1,body_mass,2026-01-01T11:00:00Z,158.5,lb\n")
            result = self.run_cli(source=kg, target=lb, source_profile="decimal_point",
                                  target_profile="decimal_point", extra=("--include-values",))
            data = json.loads(result.stdout)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(data["summary"]["findings"], {"equivalent": 1})
            self.assertEqual(data["artifacts"]["target"]["unit_equivalences"]["body_mass"]["lb"], "2.2046226218")
            converted = next(f for f in data["findings"] if f["outcome"] == "equivalent")
            self.assertTrue(converted["target_records"][0]["unit_converted"])
            self.assertNotIn("unit_converted", converted["source_records"][0])
            self.assertIn("exact declared lb equivalence", " ".join(data["limitations"]))
