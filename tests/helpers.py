from intake.db import Database
from intake.samples import load_sample
from intake.workflow import Actor, IntakeService

STAFF = Actor("usr_staff_01", "staff")
ATTORNEY = Actor("usr_atty_01", "attorney")


def new_service():
    return IntakeService(Database())


def ingest(svc, sample):
    return svc.ingest_bundle(STAFF, load_sample(sample))["matter_id"]


def facts_by_category(svc, matter_id, category):
    review = svc.get_review(STAFF, matter_id)
    return [f for f in review["candidate_facts"] if f["category"] == category]


def clear_all_flags_and_sign(svc, matter_id):
    """Resolve whatever blocks the matter in the sample bundles, then sign off."""
    review = svc.get_review(STAFF, matter_id)
    for fl in review["discrepancy_flags"]:
        if fl["status"] != "OPEN" or fl["severity"] != "BLOCKING":
            continue
        if fl["flag_type"] == "CONFLICT":
            keep = fl["affected_fact_ids"][0]
            svc.resolve_fact(STAFF, matter_id, keep, "APPROVE", resolution_note="Checked source")
        elif fl["flag_type"] == "MISSING":
            value = "2026-04-02" if "Date" in fl["category"] else "Verified value"
            svc.add_missing_fact(STAFF, matter_id, fl["category"], value, "Phone call with client")
    svc.approve_all_unflagged(STAFF, matter_id)
    return svc.sign_off(STAFF, matter_id)
