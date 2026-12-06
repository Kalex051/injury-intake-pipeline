import unittest

from intake.flagging import compute_flags


def fact(fid, cat, val, doc, state="UNREVIEWED_CANDIDATE"):
    return {"fact_id": fid, "category": cat, "value": val, "doc_id": doc, "review_state": state}


FULL = [fact("a", "Client_Name", "X", "doc_01"), fact("b", "Incident_Location", "Y", "doc_01"),
        fact("c", "Injury_Description", "Z", "doc_01"), fact("d", "Provider", "Dr. P", "doc_01"),
        fact("e", "Incident_Date", "2026-03-12", "doc_01")]


class FlaggingTests(unittest.TestCase):
    def kinds(self, facts):
        return sorted((f["flag_type"], f["category"]) for f in compute_flags(facts))

    def test_clean_bundle_has_no_flags(self):
        self.assertEqual(self.kinds(FULL), [])

    def test_conflict(self):
        facts = FULL + [fact("f", "Incident_Date", "2026-03-14", "doc_02")]
        self.assertIn(("CONFLICT", "Incident_Date"), self.kinds(facts))

    def test_missing(self):
        self.assertEqual(self.kinds(FULL[:-1]), [("MISSING", "Incident_Date")])

    def test_duplicate_is_info_only(self):
        facts = FULL + [fact("f", "Incident_Date", "2026-03-12", "doc_02")]
        flags = compute_flags(facts)
        self.assertEqual([(f["flag_type"], f["severity"]) for f in flags], [("DUPLICATE", "INFO")])

    def test_multiple_providers_are_not_a_conflict(self):
        facts = FULL + [fact("f", "Provider", "Dr. Q", "doc_02")]
        self.assertEqual(self.kinds(facts), [])

    def test_rejected_facts_are_ignored(self):
        facts = FULL + [fact("f", "Incident_Date", "2026-03-14", "doc_02", "REJECTED")]
        self.assertEqual(self.kinds(facts), [])


if __name__ == "__main__":
    unittest.main()
