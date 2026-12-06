"""Command-line demonstration: runs all three sample bundles end to end.

Usage:  python demo.py
"""
from intake.db import Database
from intake.errors import AccessDenied
from intake.samples import list_samples, load_sample
from intake.workflow import Actor, IntakeService

STAFF = Actor("usr_staff_01", "staff")
ATTORNEY = Actor("usr_atty_01", "attorney")


def banner(text):
    print("\n" + "=" * 70 + f"\n{text}\n" + "=" * 70)


def main():
    svc = IntakeService(Database())  # in-memory: nothing is saved
    for sample in list_samples():
        banner(f"BUNDLE: {sample}")
        result = svc.ingest_bundle(STAFF, load_sample(sample))
        mid = result["matter_id"]
        review = svc.get_review(STAFF, mid)
        print(f"Matter {mid} -> status {review['review_status']}")
        for fl in review["discrepancy_flags"]:
            print(f"  [{fl['severity']:8}] {fl['flag_type']:9} {fl['description']}")

        try:
            svc.get_attorney_report(ATTORNEY, mid)
            print("Attorney access: ALLOWED")
        except AccessDenied as exc:
            print(f"Attorney access: {exc}")

        # Staff clear every blocking flag the way a paralegal would.
        for fl in review["discrepancy_flags"]:
            if fl["severity"] != "BLOCKING":
                continue
            if fl["flag_type"] == "CONFLICT":
                svc.resolve_fact(STAFF, mid, fl["affected_fact_ids"][0], "APPROVE",
                                 resolution_note="Demo: verified against source")
            else:
                value = "2026-04-02" if "Date" in fl["category"] else "Demo value"
                svc.add_missing_fact(STAFF, mid, fl["category"], value, "Demo: client call")
        svc.approve_all_unflagged(STAFF, mid)
        svc.sign_off(STAFF, mid)
        print("\nStaff signed off. Attorney now sees:\n")
        print(svc.get_attorney_report(ATTORNEY, mid))
        svc.record_attorney_decision(ATTORNEY, mid, "ACCEPT", "Demo decision")
        print(f"\nAudit entries recorded: {len(svc.get_audit(mid))}")


if __name__ == "__main__":
    main()
