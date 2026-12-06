import sqlite3
import time
import unittest

from intake.errors import AccessDenied, LegalAdviceBlocked, ValidationError, WorkflowError
from intake.guards import assert_no_legal_advice
from intake.report import flesch_reading_ease
from tests.helpers import (ATTORNEY, STAFF, clear_all_flags_and_sign, facts_by_category, ingest,
                           new_service)


class HappyPathTests(unittest.TestCase):
    def test_consistent_bundle_registers_three_docs_and_is_fast(self):
        """FR-01 and NFR-01."""
        svc = new_service()
        start = time.perf_counter()
        matter_id = ingest(svc, "consistent_bundle")
        self.assertLess(time.perf_counter() - start, 30)
        self.assertEqual(svc.db.one("SELECT COUNT(*) n FROM documents WHERE matter_id=?",
                                    (matter_id,))["n"], 3)
        review = svc.get_review(STAFF, matter_id)
        self.assertEqual(review["review_status"], "READY_FOR_REVIEW")
        self.assertTrue(all(f["severity"] == "INFO" for f in review["discrepancy_flags"]))

    def test_full_flow_to_attorney_decision(self):
        svc = new_service()
        m = ingest(svc, "consistent_bundle")
        svc.approve_all_unflagged(STAFF, m)
        svc.sign_off(STAFF, m)
        report = svc.get_attorney_report(ATTORNEY, m)
        self.assertIn("Matter Intake Report", report)
        self.assertIn("doc_01, page 1", report)
        result = svc.record_attorney_decision(ATTORNEY, m, "ACCEPT", "Looks good")
        self.assertEqual(result["status"], "ATTORNEY_DECIDED")


class DiscrepancyTests(unittest.TestCase):
    def test_conflicting_dates_flag_and_state(self):
        """FR-03: conflicting incident dates -> Conflict flag, FLAGGED_REVIEW."""
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        review = svc.get_review(STAFF, m)
        self.assertEqual(review["review_status"], "FLAGGED_REVIEW")
        types = {(f["flag_type"], f["category"]) for f in review["discrepancy_flags"]}
        self.assertIn(("CONFLICT", "Incident_Date"), types)
        self.assertIn(("CONFLICT", "Injury_Description"), types)

    def test_missing_info_flags(self):
        svc = new_service()
        m = ingest(svc, "missing_info_bundle")
        types = {(f["flag_type"], f["category"])
                 for f in svc.get_review(STAFF, m)["discrepancy_flags"]}
        self.assertIn(("MISSING", "Incident_Location"), types)
        self.assertIn(("MISSING", "Provider"), types)

    def test_resolving_conflict_rejects_other_value_and_unblocks(self):
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        dates = facts_by_category(svc, m, "Incident_Date")
        keep = next(f for f in dates if f["value"] == "2026-03-14")
        svc.resolve_fact(STAFF, m, keep["fact_id"], "APPROVE", resolution_note="Matches police report")
        states = {f["value"]: f["review_state"] for f in facts_by_category(svc, m, "Incident_Date")}
        self.assertEqual(states, {"2026-03-14": "STAFF_APPROVED", "2026-03-12": "REJECTED"})

    def test_conflict_needs_resolution_note(self):
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        fid = facts_by_category(svc, m, "Incident_Date")[0]["fact_id"]
        with self.assertRaises(ValidationError):
            svc.resolve_fact(STAFF, m, fid, "APPROVE", resolution_note=" ")

    def test_edit_and_approve_marks_staff_modified_and_logs_prior_value(self):
        """FR-04 and NFR-04 (Test Case 4)."""
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        fid = facts_by_category(svc, m, "Incident_Date")[0]["fact_id"]
        svc.resolve_fact(STAFF, m, fid, "EDIT_AND_APPROVE", corrected_value="March 13, 2026",
                         resolution_note="Client confirmed by phone")
        fact = next(f for f in facts_by_category(svc, m, "Incident_Date")
                    if f["fact_id"] == fid)
        self.assertEqual((fact["value"], fact["review_state"]), ("2026-03-13", "STAFF_MODIFIED"))
        entry = [a for a in svc.get_audit(m) if a["event"] == "FACT_STAFF_MODIFIED"][0]
        self.assertEqual(entry["user_id"], STAFF.user_id)
        self.assertEqual(entry["prior_value"], "2026-03-12")
        self.assertEqual(entry["new_value"], "2026-03-13")
        self.assertTrue(entry["ts"])

    def test_invalid_date_edit_rejected(self):
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        fid = facts_by_category(svc, m, "Incident_Date")[0]["fact_id"]
        with self.assertRaises(ValidationError):
            svc.resolve_fact(STAFF, m, fid, "EDIT_AND_APPROVE", corrected_value="last spring",
                             resolution_note="x")

    def test_adding_missing_fact_clears_flag(self):
        svc = new_service()
        m = ingest(svc, "missing_info_bundle")
        svc.add_missing_fact(STAFF, m, "Incident_Location", "Main St, Miami", "Client phone call")
        svc.add_missing_fact(STAFF, m, "Provider", "Dr. Lee", "Records request")
        self.assertEqual(svc.get_review(STAFF, m)["review_status"], "READY_FOR_REVIEW")

    def test_rejecting_only_value_recreates_missing_flag(self):
        svc = new_service()
        m = ingest(svc, "consistent_bundle")
        for f in facts_by_category(svc, m, "Injury_Description"):
            svc.resolve_fact(STAFF, m, f["fact_id"], "REJECT", resolution_note="wrong")
        review = svc.get_review(STAFF, m)
        self.assertEqual(review["review_status"], "FLAGGED_REVIEW")
        self.assertTrue(any(f["flag_type"] == "MISSING" and f["category"] == "Injury_Description"
                            and f["status"] == "OPEN" for f in review["discrepancy_flags"]))


class GateAndSecurityTests(unittest.TestCase):
    def test_attorney_blocked_until_sign_off(self):
        """FR-06 / Test Case 3: unapproved matter -> 403."""
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        with self.assertRaises(AccessDenied) as ctx:
            svc.get_attorney_report(ATTORNEY, m)
        self.assertIn("403", str(ctx.exception))

    def test_sign_off_blocked_while_flagged(self):
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        with self.assertRaises(WorkflowError):
            svc.sign_off(STAFF, m)

    def test_sign_off_blocked_with_unreviewed_facts(self):
        svc = new_service()
        m = ingest(svc, "consistent_bundle")
        with self.assertRaises(WorkflowError):
            svc.sign_off(STAFF, m)

    def test_flagged_matter_can_be_cleared_and_released(self):
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        clear_all_flags_and_sign(svc, m)
        self.assertIn("Approved facts", svc.get_attorney_report(ATTORNEY, m))

    def test_role_separation(self):
        svc = new_service()
        m = ingest(svc, "consistent_bundle")
        with self.assertRaises(AccessDenied):
            svc.get_review(ATTORNEY, m)          # attorney cannot use staff workbench
        with self.assertRaises(AccessDenied):
            svc.sign_off(ATTORNEY, m)
        svc.approve_all_unflagged(STAFF, m)
        svc.sign_off(STAFF, m)
        with self.assertRaises(AccessDenied):
            svc.record_attorney_decision(STAFF, m, "ACCEPT")   # staff cannot decide

    def test_denied_attempts_are_audited(self):
        svc = new_service()
        m = ingest(svc, "conflict_bundle")
        with self.assertRaises(AccessDenied):
            svc.get_attorney_report(ATTORNEY, m)
        self.assertTrue(any(a["event"] == "ACCESS_DENIED" for a in svc.get_audit(m)))

    def test_audit_log_is_append_only(self):
        svc = new_service()
        ingest(svc, "consistent_bundle")
        with self.assertRaises(sqlite3.DatabaseError):
            svc.db.run("UPDATE audit_log SET user_id='x'")
        with self.assertRaises(sqlite3.DatabaseError):
            svc.db.run("DELETE FROM audit_log")

    def test_cannot_decide_twice(self):
        svc = new_service()
        m = ingest(svc, "consistent_bundle")
        svc.approve_all_unflagged(STAFF, m)
        svc.sign_off(STAFF, m)
        svc.record_attorney_decision(ATTORNEY, m, "REFER")
        with self.assertRaises(AccessDenied):
            svc.record_attorney_decision(ATTORNEY, m, "ACCEPT")


class InputFailureTests(unittest.TestCase):
    def test_bundle_size_limits(self):
        svc = new_service()
        one = [{"file_name": "a.txt", "text": "Client Name: A"}]
        with self.assertRaises(ValidationError):
            svc.ingest_bundle(STAFF, one)
        five = [{"file_name": f"{i}.txt", "text": "Client Name: A"} for i in range(5)]
        with self.assertRaises(ValidationError):
            svc.ingest_bundle(STAFF, five)

    def test_unsupported_and_empty_files(self):
        svc = new_service()
        with self.assertRaises(ValidationError):
            svc.ingest_bundle(STAFF, [{"file_name": "a.exe", "text": "x"},
                                      {"file_name": "b.txt", "text": "y"}])
        with self.assertRaises(ValidationError):
            svc.ingest_bundle(STAFF, [{"file_name": "a.txt", "text": "  "},
                                      {"file_name": "b.txt", "text": "y"}])
        self.assertEqual(svc.list_matters(), [])  # failed ingests register nothing

    def test_corrupt_pdf_rejected(self):
        svc = new_service()
        with self.assertRaises(ValidationError):
            svc.ingest_bundle(STAFF, [{"file_name": "a.pdf", "content": b"not a pdf"},
                                      {"file_name": "b.txt", "text": "y"}])

    def test_unreadable_documents_produce_missing_flags_not_a_crash(self):
        svc = new_service()
        r = svc.ingest_bundle(STAFF, [{"file_name": "a.txt", "text": "random words"},
                                      {"file_name": "b.txt", "text": "more words"}])
        self.assertEqual(r["status"], "FLAGGED_REVIEW")


class GuardAndReadabilityTests(unittest.TestCase):
    def test_guard_blocks_legal_advice(self):
        for bad in ["The client is liable.", "You should sue the driver.",
                    "This is a strong case.", "Expected settlement value is high."]:
            with self.assertRaises(LegalAdviceBlocked):
                assert_no_legal_advice(bad)
        assert_no_legal_advice("Staff approved 5 facts.")

    def test_report_readability_and_no_legal_advice(self):
        """NFR-05 (Flesch >= 50) and NFR-06 on a real generated report."""
        svc = new_service()
        m = ingest(svc, "consistent_bundle")
        svc.approve_all_unflagged(STAFF, m)
        svc.sign_off(STAFF, m)
        report = svc.get_attorney_report(ATTORNEY, m)
        narrative = next(p for p in report.split("\n\n") if p.startswith("This report covers"))
        self.assertGreaterEqual(flesch_reading_ease(narrative), 50)
        assert_no_legal_advice(report)


if __name__ == "__main__":
    unittest.main()
