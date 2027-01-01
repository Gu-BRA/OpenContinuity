"""SDK contract tests: the public surface of ``opencontinuity``."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import opencontinuity as oc

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/source.csv"
TARGET = ROOT / "examples/target.csv"
XML_SOURCE = ROOT / "examples/apple-health-source.xml"


class PublicSurfaceTests(unittest.TestCase):
    def test_all_names_resolve(self):
        for name in oc.__all__:
            self.assertTrue(hasattr(oc, name), f"{name} missing from opencontinuity")
        self.assertIn("__version__", oc.__all__)
        self.assertRegex(oc.__version__, r"^\d+\.\d+\.\d+")

    def test_version_matches_package_metadata(self):
        from importlib.metadata import version as pkg_version
        try:
            self.assertEqual(oc.__version__, pkg_version("opencontinuity"))
        except Exception:  # not installed (repo checkout); fall back to pyproject
            text = (ROOT / "pyproject.toml").read_text()
            self.assertIn(f'version = "{oc.__version__}"', text)

    def test_audit_pipeline(self):
        source = oc.parse_csv(SOURCE, oc.CsvProfile.DECIMAL_COMMA)
        target = oc.parse_csv(TARGET, oc.CsvProfile.DECIMAL_POINT)
        self.assertEqual(source.input_count, 3)
        self.assertEqual(target.input_count, 3)
        audit = oc.reconcile(source, target)
        self.assertFalse(audit.passed)
        self.assertEqual(audit.counts, {"equivalent": 1, "missing": 1,
                                        "modified": 1, "unexpected": 1})
        self.assertEqual(audit.coverage, "complete-for-declared-scope")
        self.assertEqual((audit.source_accounted, audit.target_accounted), (3, 3))

    def test_receipt_pipeline(self):
        source = oc.parse_csv(SOURCE, oc.CsvProfile.DECIMAL_COMMA)
        target = oc.parse_csv(TARGET, oc.CsvProfile.DECIMAL_POINT)
        receipt = oc.build_receipt(oc.reconcile(source, target), oc.VerificationMode.PREFLIGHT)
        self.assertEqual(receipt["summary"]["findings"],
                         {"equivalent": 1, "missing": 1, "modified": 1, "unexpected": 1})
        self.assertNotIn("mass-001", json.dumps(receipt))  # minimized by default
        with_values = oc.build_receipt(oc.reconcile(source, target), oc.VerificationMode.PREFLIGHT,
                                       include_values=True)
        self.assertIn("mass-001", json.dumps(with_values))

    def test_workspace_pipeline_matches_engine(self):
        report = oc.build_workspace(SOURCE, TARGET, source_profile="decimal_comma",
                                    target_profile="decimal_point", mode="preflight")
        self.assertFalse(report.passed)
        self.assertEqual(len(report.findings), 4)
        self.assertEqual(report.source_accounted, 3)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            oc.export_receipt(report, path)
            self.assertEqual(json.loads(path.read_text()), report.receipt)

    def test_verify_pipeline(self):
        report = oc.build_workspace(SOURCE, TARGET, source_profile="decimal_comma",
                                    target_profile="decimal_point", mode="preflight")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            oc.export_receipt(report, path)
            result = oc.verify_receipt(path, SOURCE, TARGET)
            self.assertTrue(result.passed)
            self.assertEqual(result.mismatches, ())
            tampered = Path(tmp) / "tampered.csv"
            tampered.write_text(TARGET.read_text().replace("71.8", "71.9"))
            bad = oc.verify_receipt(path, SOURCE, tampered)
            self.assertFalse(bad.passed)
            self.assertTrue(bad.mismatches)

    def test_load_dataset_dispatch(self):
        csv_ds = oc.load_dataset(SOURCE, "decimal_comma")
        self.assertEqual(csv_ds.input_count, 3)
        xml_ds = oc.load_dataset(XML_SOURCE, "apple_health_xml")
        self.assertEqual(xml_ds.input_count, 3)

    def test_sdk_usable_from_installed_package(self):
        """The SDK works through the installed entry point, not just the checkout."""
        code = (
            "import opencontinuity as oc, json;"
            "r = oc.build_workspace('examples/source.csv', 'examples/target.csv',"
            " source_profile='decimal_comma', target_profile='decimal_point', mode='preflight');"
            "print(json.dumps({'passed': r.passed, 'findings': len(r.findings)}))"
        )
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"passed": False, "findings": 4})


if __name__ == "__main__":
    unittest.main()