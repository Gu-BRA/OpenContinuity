import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from opencontinuity.csv_adapter import CsvInputError, parse_csv
from opencontinuity.models import CsvProfile, ParseLimits

ROOT = Path(__file__).resolve().parents[1]
HEADER = "record_id,type,observed_at,value,unit\n"
TIME = "2026-01-01T11:00:00Z"


def make_csv(rows, header=HEADER):
    return header + "\n".join(rows) + "\n"


class CsvAdapterTests(unittest.TestCase):
    def parse_text(self, content, *, profile=CsvProfile.DECIMAL_POINT, limits=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.csv"
            path.write_bytes(content.encode("utf-8"))
            return parse_csv(path, profile, limits=limits)

    def test_source_fixture_exact_decimal_and_utc(self):
        path = ROOT / "examples/source.csv"
        dataset = parse_csv(path, CsvProfile.DECIMAL_COMMA)
        self.assertEqual(dataset.input_sha256, hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(dataset.input_count, 3)
        self.assertEqual(len(dataset.records), 3)
        first = dataset.records[0]
        self.assertEqual(first.record_id, "mass-001")
        self.assertEqual(first.value, Decimal("72.4"))
        self.assertEqual(first.unit, "kg")
        self.assertEqual(first.observed_at, datetime(2026, 1, 1, 11, tzinfo=timezone.utc))
        self.assertEqual(first.row, 2)

    def test_zero_is_not_missing(self):
        data = self.parse_text(make_csv([f"zero,body_mass,{TIME},0,kg", f"missing,body_mass,{TIME},,kg"]))
        self.assertEqual(data.records[0].value, Decimal(0))
        self.assertEqual(data.input_count, 2)
        self.assertEqual([issue.code for issue in data.issues], ["invalid_value"])

    def test_bad_decimal_and_nonfinite_values(self):
        vals = ['"72,400"', '1.2.3', 'NaN', 'Infinity', '2e3', ' 72']
        data = self.parse_text(make_csv([f"{i},body_mass,{TIME},{v},kg" for i, v in enumerate(vals)]))
        self.assertEqual(len(data.records), 0)
        self.assertEqual(len(data.issues), len(vals))
        self.assertTrue(all(issue.code == "invalid_value" for issue in data.issues))

    def test_timestamp_requires_explicit_offset_and_supported_precision(self):
        times = ["2026-01-01T11:00:00", "2026-01-01", "2026-01-01T11:00:00.1234567Z", "2026-02-30T11:00:00Z", "2026-01-01T11:00:00+01:60", "0001-01-01T00:00:00+23:00"]
        data = self.parse_text(make_csv([f"{i},body_mass,{time},72,kg" for i, time in enumerate(times)]))
        self.assertEqual([issue.code for issue in data.issues], ["invalid_timestamp"] * len(times))

    def test_unknown_type_and_unit_reported(self):
        data = self.parse_text(make_csv([f"a,unknown,{TIME},72,kg", f"b,body_mass,{TIME},72,g", f"c,body_fat_percentage,{TIME},20,%"]))
        self.assertEqual(len(data.records), 1)
        self.assertEqual([i.code for i in data.issues], ["unsupported_type", "unsupported_unit"])
        self.assertEqual(data.input_count, 3)

    def test_declared_unit_equivalences(self):
        # 158.5 lb must normalize to exactly 158.5 * 2.2046226218 kg.
        data = self.parse_text(make_csv([f"a,body_mass,{TIME},158.5,lb", f"b,body_mass,{TIME},72,kg",
                                         f"c,body_fat_percentage,{TIME},20,percent"]))
        self.assertEqual(len(data.records), 2)
        self.assertEqual(data.records[0].value, Decimal("158.5") * Decimal("2.2046226218"))
        self.assertTrue(data.records[0].unit_converted)
        self.assertEqual(data.records[0].unit, "lb")
        self.assertFalse(data.records[1].unit_converted)
        # Unknown units stay unsupported rather than silently normalized.
        self.assertEqual([i.code for i in data.issues], ["unsupported_unit"])
        self.assertEqual(data.input_count, 3)

    def test_zero_converts_exactly_and_is_not_a_null(self):
        data = self.parse_text(make_csv([f"z,body_mass,{TIME},0,lb", f"p,body_fat_percentage,{TIME},0,%"]))
        self.assertEqual(len(data.records), 2)
        self.assertEqual(data.records[0].value, Decimal(0))
        self.assertTrue(data.records[0].unit_converted)
        self.assertFalse(data.records[1].unit_converted)

    def test_undeclared_unit_is_never_guessed(self):
        # 'kilogram' is not declared even though kg is; it stays unsupported.
        data = self.parse_text(make_csv([f"a,body_mass,{TIME},72,kilogram"]))
        self.assertEqual(len(data.records), 0)
        self.assertEqual([i.code for i in data.issues], ["unsupported_unit"])

    def test_missing_identity_and_wrong_column_count(self):
        data = self.parse_text(make_csv([f",body_mass,{TIME},72,kg", "a,body_mass"]))
        self.assertEqual([i.code for i in data.issues], ["invalid_identity", "column_count"])

    def test_duplicate_headers_unknown_headers_and_missing_headers_are_fatal(self):
        for header in ("record_id,record_id,observed_at,value,unit\n", "record_id,type,value,unit\n", HEADER.rstrip()+" ,other\n"):
            with self.subTest(header=header), self.assertRaises(CsvInputError):
                self.parse_text(header)

    def test_repeated_ids_are_retained(self):
        data = self.parse_text(make_csv([f"a,body_mass,{TIME},72,kg",f"a,body_mass,{TIME},73,kg"]))
        self.assertEqual(len(data.records), 2)
        self.assertEqual(data.duplicate_ids, ("a",))

    def test_resource_limits_never_truncate(self):
        content = make_csv([f"a,body_mass,{TIME},72,kg", f"b,body_mass,{TIME},73,kg"])
        for limits in (ParseLimits(max_bytes=20), ParseLimits(max_rows=1), ParseLimits(max_field_chars=10)):
            with self.subTest(limits=limits), self.assertRaises(CsvInputError):
                self.parse_text(content, limits=limits)

    def test_malformed_csv_is_fatal(self):
        with self.assertRaises(CsvInputError):
            self.parse_text(HEADER+'a,body_mass,"unterminated\n')

    def test_bare_quote_in_unquoted_field_is_fatal(self):
        with self.assertRaises(CsvInputError):
            self.parse_text(HEADER + f'r"1,body_mass,{TIME},72,kg\n')

    def test_properly_escaped_quote_in_quoted_field_is_valid(self):
        parsed = self.parse_text(HEADER + f'"r""1",body_mass,{TIME},72,kg\n')
        self.assertEqual(parsed.records[0].record_id, 'r"1')

    def test_special_file_is_rejected_before_reading(self):
        with self.assertRaisesRegex(CsvInputError, "regular file"):
            parse_csv(Path(os.devnull), CsvProfile.DECIMAL_POINT)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX FIFO")
    def test_fifo_is_rejected_without_blocking(self):
        with tempfile.TemporaryDirectory() as folder:
            fifo = Path(folder) / "pipe"
            os.mkfifo(fifo)
            command = [sys.executable, "-m", "opencontinuity", "audit", str(fifo),
                       str(ROOT / "examples/target.csv"), "--source-profile", "decimal_point",
                       "--target-profile", "decimal_point", "--mode", "preflight"]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=1.0)
            self.assertEqual(result.returncode, 2)
            self.assertIn("regular file", result.stderr)

    def test_empty_dataset_is_not_a_verified_success(self):
        data = self.parse_text(HEADER)
        self.assertEqual(data.input_count, 0)
        self.assertEqual(data.records, ())
