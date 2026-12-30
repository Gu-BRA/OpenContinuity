import json
import unittest
from dataclasses import replace
from pathlib import Path

from opencontinuity.csv_adapter import parse_csv
from opencontinuity.models import CsvProfile, InputIssue
from opencontinuity.reconcile import reconcile

ROOT = Path(__file__).resolve().parents[1]


class ReconcileTests(unittest.TestCase):
    def setUp(self):
        self.source = parse_csv(ROOT / "examples/source.csv", CsvProfile.DECIMAL_COMMA)
        self.target = parse_csv(ROOT / "examples/target.csv", CsvProfile.DECIMAL_POINT)

    def test_public_fixture(self):
        expected = json.loads((ROOT / "examples/expected-outcomes.json").read_text())
        audit = reconcile(self.source, self.target)
        self.assertFalse(audit.passed)
        self.assertEqual({f.record_id: f.outcome for f in audit.findings},
                         {f["record_id"]: f["outcome"] for f in expected["findings"]})
        self.assertEqual(audit.source_accounted, 3)
        self.assertEqual(audit.target_accounted, 3)
        self.assertEqual(audit.coverage, "complete-for-declared-scope")

    def test_identical_dataset_passes(self):
        audit = reconcile(self.source, self.source)
        self.assertTrue(audit.passed)
        self.assertEqual(audit.counts, {"identical": 3})

    def test_normalized_timestamp_and_locale_are_equivalent(self):
        audit = reconcile(self.source, self.target)
        item = next(f for f in audit.findings if f.record_id == "mass-002")
        self.assertEqual(item.outcome, "equivalent")
        self.assertEqual(item.source[0].observed_at, item.target[0].observed_at)

    def test_type_time_value_and_unit_changes_are_modified(self):
        from datetime import timedelta
        from decimal import Decimal
        first = self.source.records[0]
        for changes, field in [({"record_type": "body_fat_percentage"}, "type"),
                               ({"observed_at": first.observed_at + timedelta(seconds=1)}, "timestamp"),
                               ({"value": Decimal(0)}, "value"), ({"unit": "lb"}, "unit")]:
            with self.subTest(changes=changes):
                changed = replace(first, **changes)
                target = replace(self.source, records=(changed, *self.source.records[1:]))
                audit = reconcile(self.source, target)
                item = next(f for f in audit.findings if f.record_id == first.record_id)
                self.assertEqual(item.outcome, "modified")
                self.assertIn(field, item.changed_fields)
                self.assertFalse(audit.passed)

    def test_duplicate_group_accounts_for_all_members_without_pairing(self):
        duplicate = replace(self.source.records[0], row=9)
        source = replace(self.source, input_count=4, records=(*self.source.records, duplicate))
        audit = reconcile(source, self.source)
        finding = next(f for f in audit.findings if f.record_id == duplicate.record_id)
        self.assertEqual(finding.outcome, "duplicate")
        self.assertEqual(len(finding.source), 2)
        self.assertEqual(len(finding.target), 1)
        self.assertEqual(audit.source_accounted, 4)
        self.assertEqual(audit.target_accounted, 3)
        self.assertEqual(audit.coverage, "partial")
        self.assertFalse(audit.passed)

    def test_invalid_and_unsupported_rows_both_accounted(self):
        source = replace(self.source, input_count=5,
                         issues=(InputIssue(5, "invalid_value"), InputIssue(6, "unsupported_type", "unsupported")))
        audit = reconcile(source, self.source)
        self.assertEqual(audit.source_accounted, 5)
        self.assertEqual(audit.target_accounted, 3)
        self.assertEqual(audit.counts["invalid"], 1)
        self.assertEqual(audit.counts["unsupported"], 1)
        self.assertFalse(audit.passed)
        self.assertEqual(audit.coverage, "partial")

    def test_order_does_not_change_findings(self):
        src = replace(self.source, records=tuple(reversed(self.source.records)))
        tgt = replace(self.target, records=tuple(reversed(self.target.records)))
        self.assertEqual(reconcile(src, tgt).findings, reconcile(self.source, self.target).findings)

    def test_header_only_files_do_not_pass(self):
        empty = replace(self.source, input_count=0, records=())
        audit = reconcile(empty, empty)
        self.assertFalse(audit.passed)
        self.assertEqual(audit.coverage, "partial")
        self.assertEqual(audit.counts, {"empty_scope": 1})

    def test_unaccounted_inputs_fail_closed(self):
        broken = replace(self.source, input_count=4)
        audit = reconcile(broken, self.source)
        self.assertFalse(audit.passed)
        self.assertEqual(audit.coverage, "partial")
        self.assertEqual(audit.counts["accounting_error"], 1)
