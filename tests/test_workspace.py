"""Synthetic headless tests for the workspace view model and CLI."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from opencontinuity.workspace import PROFILE_CHOICES, WorkspaceInputError, build_workspace, export_receipt

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/source.csv"
TARGET = ROOT / "examples/target.csv"
XML_SOURCE = ROOT / "examples/apple-health-source.xml"
XML_TARGET = ROOT / "examples/apple-health-target.xml"


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "opencontinuity", *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=15, check=False)


class WorkspaceTests(unittest.TestCase):
    def test_fixture_report_shape(self):
        report = build_workspace(SOURCE, TARGET, source_profile="decimal_comma",
                                 target_profile="decimal_point", mode="preflight")
        self.assertFalse(report.passed)
        self.assertEqual(report.coverage, "complete-for-declared-scope")
        self.assertEqual(report.counts, {"equivalent": 1, "missing": 1, "modified": 1, "unexpected": 1})
        self.assertEqual((report.source_accounted, report.target_accounted), (3, 3))
        self.assertEqual(report.identity_policy, "explicit-id")
        from opencontinuity import __version__
        self.assertEqual(report.software_version, __version__)
        self.assertTrue(report.source_artifact["sha256"])
        self.assertEqual(report.target_artifact["adapter"], "csv")
        outcomes = {f.outcome for f in report.findings}
        self.assertEqual(outcomes, {"equivalent", "missing", "modified", "unexpected"})

    def test_receipt_export_matches_cli_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = build_workspace(SOURCE, TARGET, source_profile="decimal_comma",
                                     target_profile="decimal_point", mode="preflight")
            path = Path(tmp) / "receipt.json"
            export_receipt(report, path)
            exported = json.loads(path.read_text())
            self.assertEqual(exported, report.receipt)
            self.assertNotIn("mass-001", path.read_text())  # minimized by default

    def test_include_values_marks_findings(self):
        report = build_workspace(SOURCE, TARGET, source_profile="decimal_comma",
                                 target_profile="decimal_point", mode="preflight", include_values=True)
        modified = next(f for f in report.findings if f.outcome == "modified")
        self.assertTrue(report.includes_record_values)
        self.assertEqual(modified.record_id, "mass-001")
        self.assertTrue(modified.source_records)
        self.assertEqual(modified.source_records[0]["value"], "72.4")

    def test_xml_requires_point_time_policy(self):
        with self.assertRaises(WorkspaceInputError):
            build_workspace(XML_SOURCE, XML_TARGET, source_profile="apple_health_xml",
                            target_profile="apple_health_xml", mode="preflight")
        report = build_workspace(XML_SOURCE, XML_TARGET, source_profile="apple_health_xml",
                                 target_profile="apple_health_xml", mode="preflight",
                                 match_by="point-time")
        self.assertEqual(report.identity_policy, "point-time")
        self.assertEqual(report.counts, {"equivalent": 1, "missing": 1, "modified": 1, "unexpected": 1})

    def test_bad_input_is_fatal_not_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.csv"
            bad.write_text("wrong,header\n")
            with self.assertRaises(WorkspaceInputError):
                build_workspace(bad, TARGET, source_profile="decimal_comma",
                                target_profile="decimal_point", mode="preflight")

    def test_cli_workspace_exit_codes_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt = Path(tmp) / "receipt.json"
            result = run_cli("workspace", str(SOURCE), str(TARGET), "--source-profile", "decimal_comma",
                             "--target-profile", "decimal_point", "--mode", "preflight",
                             "--export-receipt", str(receipt))
            self.assertEqual(result.returncode, 1, result.stderr)
            data = json.loads(result.stdout)
            self.assertFalse(data["passed"])
            self.assertEqual(data["finding_count"], 4)
            self.assertTrue(receipt.exists())
            exported = json.loads(receipt.read_text())
            self.assertEqual(exported["summary"]["findings"], data["findings"])

            passing = run_cli("workspace", str(SOURCE), str(SOURCE), "--source-profile", "decimal_comma",
                              "--target-profile", "decimal_comma", "--mode", "preflight")
            self.assertEqual(passing.returncode, 0, passing.stderr)
            self.assertTrue(json.loads(passing.stdout)["passed"])

            bad = run_cli("workspace", str(SOURCE), str(TARGET), "--source-profile", "decimal_comma",
                          "--target-profile", "decimal_point")
            self.assertEqual(bad.returncode, 2)

    def test_profile_choices_cover_adapters(self):
        self.assertEqual(set(PROFILE_CHOICES), {"decimal_comma", "decimal_point", "apple_health_xml"})


if __name__ == "__main__":
    unittest.main()