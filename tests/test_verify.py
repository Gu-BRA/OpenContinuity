"""Synthetic receipt-verification tests; no personal Health records."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from opencontinuity.verify import VerifyInputError, verify_receipt

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/source.csv"
TARGET = ROOT / "examples/target.csv"


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "opencontinuity", *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=15, check=False)


class VerifyReceiptTests(unittest.TestCase):
    def make_receipt(self, tmp, source=SOURCE, target=TARGET, extra=()):
        receipt_path = Path(tmp) / "receipt.json"
        result = run_cli("audit", str(source), str(target), "--source-profile", "decimal_comma",
                         "--target-profile", "decimal_point", "--mode", "preflight", *extra)
        self.assertIn(result.returncode, (0, 1))
        receipt_path.write_text(result.stdout)
        return receipt_path

    def test_matching_receipt_passes_without_exposing_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            result = verify_receipt(receipt_path, SOURCE, TARGET)
            self.assertTrue(result.passed)
            self.assertEqual(result.mismatches, ())
            self.assertFalse(result.audit.passed)  # fixture audit itself fails; verify still passes

    def test_tampered_target_digest_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            tampered = Path(tmp) / "target.csv"
            tampered.write_text(TARGET.read_text().replace("mass-004", "mass-999"))
            result = verify_receipt(receipt_path, SOURCE, tampered)
            self.assertFalse(result.passed)
            self.assertTrue(any("target: sha256 mismatch" in item for item in result.mismatches))

    def test_rewritten_file_with_changed_content_is_reported(self):
        # A file rewritten with different bytes must fail the digest check,
        # not merely the profile mismatch when locales differ.
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            rewritten = Path(tmp) / "source.csv"
            rewritten.write_bytes(SOURCE.read_bytes())  # same profile, same bytes
            result = verify_receipt(receipt_path, rewritten, TARGET)
            self.assertTrue(result.passed)
            rewritten.write_bytes(SOURCE.read_bytes().replace(b"mass-002", b"mass-005"))
            result = verify_receipt(receipt_path, rewritten, TARGET)
            self.assertFalse(result.passed)
            self.assertTrue(any("source: sha256 mismatch" in item for item in result.mismatches))

    def test_edited_receipt_fields_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            receipt = json.loads(receipt_path.read_text())
            receipt["summary"]["findings"] = {"identical": 4}
            receipt["passed"] = True
            receipt_path.write_text(json.dumps(receipt))
            result = verify_receipt(receipt_path, SOURCE, TARGET)
            self.assertFalse(result.passed)
            joined = " ".join(result.mismatches)
            self.assertIn("summary", joined)
            self.assertIn("passed", joined)

    def test_coverage_mismatch_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            receipt = json.loads(receipt_path.read_text())
            receipt["coverage"] = "partial"
            receipt_path.write_text(json.dumps(receipt))
            result = verify_receipt(receipt_path, SOURCE, TARGET)
            self.assertFalse(result.passed)
            self.assertTrue(any("coverage" in item for item in result.mismatches))

    def test_unknown_receipt_version_or_policy_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            for field, value in (("receipt_version", "9.9"), ("identity_policy", "guess-v1"),
                                 ("verification_mode", "vibes")):
                receipt = json.loads(receipt_path.read_text())
                receipt[field] = value
                receipt_path.write_text(json.dumps(receipt))
                with self.subTest(field=field):
                    # Unknown enums fail closed as fatal input errors; an
                    # unknown receipt_version is a reported mismatch.
                    if field == "receipt_version":
                        result = verify_receipt(receipt_path, SOURCE, TARGET)
                        self.assertFalse(result.passed)
                        self.assertTrue(any("receipt_version" in item for item in result.mismatches))
                    else:
                        with self.assertRaises(VerifyInputError):
                            verify_receipt(receipt_path, SOURCE, TARGET)

    def test_malformed_and_oversized_receipts_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bad = folder / "bad.json"
            bad.write_text("not json")
            with self.assertRaises(VerifyInputError):
                verify_receipt(bad, SOURCE, TARGET)
            missing = folder / "missing.json"
            with self.assertRaises(VerifyInputError):
                verify_receipt(missing, SOURCE, TARGET)
            big = folder / "big.json"
            big.write_text('{"x": "' + "a" * (8 * 1024 * 1024) + '"}')
            with self.assertRaises(VerifyInputError):
                verify_receipt(big, SOURCE, TARGET)

    def test_cli_verify_exit_codes_and_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = self.make_receipt(tmp)
            good = run_cli("verify", str(receipt_path), str(SOURCE), str(TARGET))
            self.assertEqual(good.returncode, 0, good.stderr)
            data = json.loads(good.stdout)
            self.assertTrue(data["passed"])
            self.assertEqual(data["mismatches"], [])
            self.assertNotIn("mass-001", good.stdout)

            tampered = Path(tmp) / "target.csv"
            tampered.write_text(TARGET.read_text().replace("mass-004", "mass-999"))
            bad = run_cli("verify", str(receipt_path), str(SOURCE), str(tampered))
            self.assertEqual(bad.returncode, 1, bad.stderr)
            data = json.loads(bad.stdout)
            self.assertFalse(data["passed"])
            self.assertTrue(data["mismatches"])

            missing = run_cli("verify", str(Path(tmp) / "nope.json"), str(SOURCE), str(TARGET))
            self.assertEqual(missing.returncode, 2)
            self.assertEqual(missing.stdout, "")
            self.assertIn("verify", missing.stderr)

    def test_cli_verify_xml_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt_path = Path(tmp) / "receipt.json"
            result = run_cli("audit", str(ROOT / "examples/apple-health-source.xml"),
                             str(ROOT / "examples/apple-health-target.xml"),
                             "--source-profile", "apple_health_xml", "--target-profile", "apple_health_xml",
                             "--mode", "supplied-destination", "--match-by", "point-time")
            self.assertEqual(result.returncode, 1, result.stderr)
            receipt_path.write_text(result.stdout)
            verified = run_cli("verify", str(receipt_path), str(ROOT / "examples/apple-health-source.xml"),
                               str(ROOT / "examples/apple-health-target.xml"))
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertTrue(json.loads(verified.stdout)["passed"])


if __name__ == "__main__":
    unittest.main()