"""Benchmark suite tests: every manifest matches engine output exactly."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

from benchmarks.run import DATASETS, _read_manifest, run_dataset

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "benchmarks.run", *args],
                          cwd=ROOT, capture_output=True, text=True, timeout=60, check=False)


class BenchmarkSuiteTests(unittest.TestCase):
    def test_all_datasets_match_manifests(self):
        manifests = [_read_manifest(path) for path in sorted(DATASETS.glob("*/manifest.json"))]
        self.assertGreaterEqual(len(manifests), 4)
        for manifest in manifests:
            with self.subTest(dataset=manifest.name):
                result = run_dataset(manifest)
                self.assertEqual(result.missed, set(), f"{manifest.name} missed")
                self.assertEqual(result.wrong_outcome, set(), f"{manifest.name} wrong outcome")
                self.assertEqual(result.false_positives, set(), f"{manifest.name} false positives")
                self.assertEqual(result.unexpected_findings, 0, f"{manifest.name} id-less findings")
                self.assertEqual(result.passed, manifest.expected_unconditional_pass,
                                 f"{manifest.name} pass flag")

    def test_b04_is_the_only_unconditional_pass(self):
        passes = []
        for path in sorted(DATASETS.glob("*/manifest.json")):
            manifest = _read_manifest(path)
            result = run_dataset(manifest)
            if result.passed:
                passes.append(manifest.name)
        self.assertEqual(passes, ["b04-clean-pass"])

    def test_cli_text_and_json_modes(self):
        text = run_cli()
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("recall: 100.00%", text.stdout)
        self.assertIn("false-positive rate: 0.00%", text.stdout)
        self.assertIn("4 dataset(s)", text.stdout)

        payload = json.loads(run_cli("--json").stdout)
        self.assertEqual(payload["dataset_count"], 4)
        self.assertEqual(payload["recall"], 1.0)
        self.assertEqual(payload["false_positive_rate"], 0.0)
        names = {d["name"] for d in payload["datasets"]}
        self.assertEqual(names, {"b01-locale-precision", "b02-unit-conversion",
                                 "b03-timestamp-offsets", "b04-clean-pass"})

    def test_single_dataset_filter(self):
        result = run_cli("--dataset", "b04-clean-pass")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("b04-clean-pass", result.stdout)
        self.assertNotIn("b01-locale-precision", result.stdout)

    def test_missing_dataset_exits_2(self):
        result = run_cli("--dataset", "does-not-exist")
        self.assertEqual(result.returncode, 2)

    def test_manifests_declare_synthetic_scope(self):
        for path in sorted(DATASETS.glob("*/manifest.json")):
            data = json.loads(path.read_text())
            self.assertIn(data["source_profile"], {"decimal_comma", "decimal_point", "apple_health_xml"})
            self.assertIn(data["target_profile"], {"decimal_comma", "decimal_point", "apple_health_xml"})
            self.assertIn(data["match_by"], {"explicit-id", "point-time"})
            self.assertTrue(data.get("notes"))


if __name__ == "__main__":
    unittest.main()