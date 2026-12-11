from unittest import TestCase

from app.domain.contracts import DEMOS, MAIN, POLICY, RECORDS
from app.domain.engine import evaluate
from app.domain.workflow import apply


ACTOR = {"actor": "archive-qa", "role": "publisher", "generation": 1}
DISPUTE = {"id": "EV-002", "edition": "PN-22", "edition_revision": 1, "reason": "Voucher refers to another edition"}


def merge(*changes):
    rows = {row["id"]: row for row in RECORDS}
    rows.update({row["id"]: row for row in changes})
    return list(rows.values())


class AttributionTests(TestCase):
    def test_seed(self):
        for query, expected in DEMOS:
            self.assertEqual(next((row["id"] for row in evaluate(query, RECORDS, POLICY, ACTOR)["items"]), None), expected)

    def test_duplicate_reference_counts_only_strongest(self):
        row = evaluate(MAIN, RECORDS, POLICY, ACTOR)["items"][0]
        self.assertEqual({source["id"] for source in row["sources"]}, {"EV-001", "EV-002"})
        self.assertEqual(row["attribution"], "supported")

    def test_same_source_with_opposing_claim_is_excluded(self):
        opposition = {**RECORDS[3], "id": "EV-005", "supports": False}
        row = evaluate({**MAIN, "confidence": "any"}, merge(opposition), POLICY, ACTOR)["items"][0]
        self.assertEqual(row["mixed_origins"], ["museum-ledger-9"])
        self.assertEqual(row["attribution"], "plausible")

    def test_dispute_changes_live_supported_result(self):
        changed = apply("dispute_provenance", DISPUTE, RECORDS, POLICY, ACTOR)["changes"][0]
        self.assertFalse(evaluate(MAIN, merge(changed), POLICY, ACTOR)["items"])
        self.assertEqual(changed["review_generation"], 2)

    def test_new_edition_does_not_inherit_old_attribution(self):
        rows = merge({**RECORDS[0], "revision": 2})
        self.assertFalse(evaluate(MAIN, rows, POLICY, ACTOR)["items"])

    def test_ambiguous_translation_alias_requires_clarification(self):
        vocabulary = {**POLICY, "terms": {**POLICY["terms"], "garden-gate": ["月橋"]}}
        self.assertEqual(evaluate(MAIN, RECORDS, vocabulary, ACTOR)["status"], "clarify_series")

    def test_numeric_syntax_avoids_cross_edition_fuzzy_match(self):
        self.assertFalse(evaluate({"text": "MB-021"}, RECORDS, POLICY, ACTOR)["items"])

    def test_conflicting_certificate_type_cannot_enter_catalog(self):
        change = {**DISPUTE, "id": "EV-050", "origin": "letter-nine", "locator": "A-4", "type": "unknown", "supports": True}
        with self.assertRaisesRegex(ValueError, "grade"):
            apply("add_provenance_evidence", change, RECORDS, POLICY, ACTOR)

    def test_stale_provenance_dispute_rejected(self):
        with self.assertRaisesRegex(ValueError, "edition changed"):
            apply("dispute_provenance", {**DISPUTE, "edition_revision": 2}, RECORDS, POLICY, ACTOR)
