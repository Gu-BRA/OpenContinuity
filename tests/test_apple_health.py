"""Tests use synthetic exports only; no personal Health records."""
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from opencontinuity.apple_health import XmlInputError, parse_apple_health
from opencontinuity.models import AppleHealthProfile, CsvProfile, ParseLimits
from opencontinuity.csv_adapter import parse_csv
from opencontinuity.reconcile import IdentityPolicy, reconcile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "examples/apple-health-source.xml"
TGT = ROOT / "examples/apple-health-target.xml"
RECORD = '<Record type="HKQuantityTypeIdentifierBodyMass" unit="kg" startDate="2026-01-01 08:00:00 -0300" endDate="2026-01-01 08:00:00 -0300" value="72.4"/>'


class AppleHealthTests(unittest.TestCase):
    def parse_text(self, text, **kwargs):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "input.xml"
            path.write_bytes(text.encode("utf-8"))
            return parse_apple_health(path, **kwargs)

    def test_synthetic_export_with_internal_dtd(self):
        data = parse_apple_health(SRC)
        self.assertEqual(data.profile, AppleHealthProfile.XML)
        self.assertEqual(data.input_count, 3)
        self.assertEqual(len(data.records), 3)
        self.assertEqual(data.input_sha256, hashlib.sha256(SRC.read_bytes()).hexdigest())
        self.assertEqual(data.records[0].observed_at, datetime(2026, 1, 1, 11, tzinfo=timezone.utc))
        self.assertEqual(data.records[0].value, Decimal("72.4"))
        self.assertEqual(data.records[2].record_type, "body_fat_percentage")

    def test_unsupported_top_level_and_types_are_accounted(self):
        src = '<HealthData><Me/><ExportDate/>'+RECORD+'<Record type="HKQuantityTypeIdentifierStepCount"/><Workout/><Correlation><Record/></Correlation></HealthData>'
        data = self.parse_text(src)
        self.assertEqual(data.input_count, 4)
        self.assertEqual(len(data.records), 1)
        self.assertEqual([i.code for i in data.issues], ["unsupported_type", "unsupported_element", "unsupported_element"])

    def test_invalid_and_interval_points_are_not_guessed(self):
        rows = [RECORD.replace('value="72.4"', 'value="NaN"'),
                RECORD.replace('endDate="2026-01-01 08:00:00 -0300"', 'endDate="2026-01-01 09:00:00 -0300"'),
                RECORD.replace('-0300', '-0000'),
                RECORD.replace('unit="kg"', 'unit="lb"')]
        data = self.parse_text('<HealthData>'+''.join(rows)+'</HealthData>')
        self.assertEqual(data.input_count, 4)
        # lb is now a declared body-mass equivalence, so the fourth row is a
        # converted record, not an unsupported unit issue.
        self.assertEqual([i.code for i in data.issues], ["invalid_value", "unsupported_interval", "invalid_timestamp"])
        self.assertEqual(len(data.records), 1)
        self.assertEqual(data.records[0].unit, "lb")
        self.assertTrue(data.records[0].unit_converted)

    def test_dtd_cannot_inject_default_measurement(self):
        text = '<!DOCTYPE HealthData [<!ELEMENT HealthData ANY><!ELEMENT Record EMPTY><!ATTLIST Record value CDATA "72.4">]><HealthData>'+RECORD.replace(' value="72.4"','')+'</HealthData>'
        data = self.parse_text(text)
        self.assertEqual(len(data.records), 0)
        self.assertEqual(data.issues[0].code, "invalid_value")

    def test_entity_declaration_external_dtd_and_wrong_root_are_rejected(self):
        for x in [
            '<!DOCTYPE HealthData [<!ENTITY x "72.4">]><HealthData>'+RECORD.replace('72.4','&x;')+'</HealthData>',
            '<!DOCTYPE HealthData SYSTEM "file:///etc/passwd"><HealthData/>',
            '<!DOCTYPE HealthData [<!ENTITY % p SYSTEM "file:///etc/passwd">%p;]><HealthData/>',
            '<Other/>',
            '<HealthData><Record></HealthData>',
        ]:
            with self.subTest(xml=x), self.assertRaises(XmlInputError):
                self.parse_text(x)

    def test_nested_measurement_or_unexpected_text_cannot_silently_pass(self):
        hidden = RECORD.replace('72.4', '99.9')
        supported = RECORD[:-2] + '>' + hidden + '</Record>'
        malformed = [
            '<HealthData>'+supported+'</HealthData>',
            '<HealthData><Me>'+hidden+'</Me>'+RECORD+'</HealthData>',
            '<HealthData><ExportDate>'+hidden+'</ExportDate>'+RECORD+'</HealthData>',
            '<HealthData>unexpected'+RECORD+'</HealthData>',
            '<HealthData>'+RECORD[:-2]+'>unexpected</Record></HealthData>',
            '<HealthData>'+RECORD[:-2]+'><MetadataEntry key="a" value="b"><Record/></MetadataEntry></Record></HealthData>',
        ]
        for text in malformed:
            with self.subTest(xml=text), self.assertRaises(XmlInputError):
                self.parse_text(text)

    def test_metadata_entry_allowed_but_excluded_from_scalar_comparison(self):
        text = '<HealthData>'+RECORD[:-2]+'><MetadataEntry key="synthetic" value="example"/></Record></HealthData>'
        data = self.parse_text(text)
        self.assertEqual(data.input_count, 1)
        self.assertEqual(len(data.records), 1)
        self.assertEqual(data.issues, ())

    def test_utf16_without_bom_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"input.xml"
            for enc in ("utf-16-le", "utf-16-be"):
                path.write_bytes(('<HealthData>'+RECORD+'</HealthData>').encode(enc))
                with self.subTest(encoding=enc), self.assertRaises(XmlInputError):
                    parse_apple_health(path)

    def test_dtd_may_not_retype_measurement_fields(self):
        text = '<!DOCTYPE HealthData [<!ELEMENT HealthData ANY><!ELEMENT Record EMPTY><!ATTLIST Record value NMTOKENS #REQUIRED>]><HealthData>'+RECORD.replace('72.4',' 72.4 ')+'</HealthData>'
        with self.assertRaises(XmlInputError):
            self.parse_text(text)

    def test_unrelated_namespace_is_not_an_apple_health_record(self):
        with self.assertRaises(XmlInputError):
            self.parse_text('<HealthData xmlns="urn:unrelated">'+RECORD+'</HealthData>')
        data = self.parse_text('<HealthData>'+RECORD.replace('<Record ', '<Record xmlns="urn:unrelated" ')+'</HealthData>')
        self.assertEqual(len(data.records), 0)
        self.assertEqual(data.issues[0].code, "unsupported_element")

    def test_resource_limits(self):
        text = '<HealthData>'+RECORD+RECORD+'</HealthData>'
        for limits in (ParseLimits(max_bytes=20), ParseLimits(max_rows=1), ParseLimits(max_field_chars=10)):
            with self.subTest(limits=limits), self.assertRaises(XmlInputError):
                self.parse_text(text, limits=limits)
        with self.assertRaises(XmlInputError):
            self.parse_text('<HealthData>'+'<x>'*40+'</x>'*40+'</HealthData>')
        with self.assertRaises(XmlInputError):
            self.parse_text('<HealthData>'+(' <x/>'*12)+'</HealthData>', max_elements=10)

    def test_reconcile_requires_explicit_candidate_policy(self):
        source, target = parse_apple_health(SRC), parse_apple_health(TGT)
        with self.assertRaises(ValueError):
            reconcile(source, target)
        result = reconcile(source, target, identity_policy=IdentityPolicy.POINT_TIME)
        self.assertFalse(result.passed)
        self.assertEqual(result.counts, {"equivalent": 1, "missing": 1, "modified": 1, "unexpected": 1})
        self.assertEqual(result.source_accounted, 3)
        self.assertEqual(result.target_accounted, 3)

    def test_same_type_and_time_is_ambiguous_even_if_values_agree(self):
        source = self.parse_text('<HealthData>'+RECORD+RECORD+'</HealthData>')
        target = self.parse_text('<HealthData>'+RECORD+'</HealthData>')
        result = reconcile(source, target, identity_policy=IdentityPolicy.POINT_TIME)
        self.assertEqual(result.counts, {"duplicate": 1})
        self.assertEqual(result.coverage, "partial")
        self.assertFalse(result.passed)

    def test_csv_can_be_candidate_matched_to_xml_with_explicit_policy(self):
        source = parse_apple_health(SRC)
        target = parse_csv(ROOT / "examples/target.csv", CsvProfile.DECIMAL_POINT)
        audit = reconcile(source, target, identity_policy=IdentityPolicy.POINT_TIME)
        self.assertEqual(audit.counts, {"equivalent": 1, "missing": 1, "modified": 1, "unexpected": 1})

    def test_cli_xml_receipt_has_candidate_and_metadata_limits(self):
        args = [sys.executable, "-m", "opencontinuity", "audit", str(SRC), str(TGT),
                "--source-profile", "apple_health_xml", "--target-profile", "apple_health_xml", "--mode", "supplied-destination"]
        without = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=10)
        self.assertEqual(without.returncode, 2)
        with_policy = subprocess.run(args+["--match-by", "point-time"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        self.assertEqual(with_policy.returncode, 1, with_policy.stderr)
        r = json.loads(with_policy.stdout)
        self.assertEqual(r["identity_policy"], "point-time")
        self.assertEqual(r["artifacts"]["source"]["adapter"], "apple-health-xml")
        self.assertEqual(r["artifacts"]["source"]["locator_kind"], "top-level-record-ordinal")
        self.assertIn("candidate", " ".join(r["limitations"]).lower())
        self.assertNotIn("72.4", with_policy.stdout)
        self.assertNotIn("Synthetic example", with_policy.stdout)
