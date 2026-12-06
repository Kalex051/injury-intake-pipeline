"""Streamlit front end: Staff Review Workbench (UI-01) and Attorney Portal (UI-02).

Run with:  streamlit run app.py
Roles are chosen in the sidebar for demonstration. A production system would use
OAuth2/JWT through the API gateway instead.
"""
import streamlit as st

from intake.db import Database
from intake.errors import IntakeError
from intake.samples import list_samples, load_sample
from intake.workflow import Actor, IntakeService

st.set_page_config(page_title="Injure Law Office - Matter Intake", layout="wide")


@st.cache_resource
def get_service() -> IntakeService:
    return IntakeService(Database("data/intake.db"))


svc = get_service()

# ---------------------------------------------------------------- sidebar
st.sidebar.title("Matter Intake")
role = st.sidebar.radio("Signed in as", ["Paralegal (staff)", "Attorney"])
default_id = "usr_staff_01" if role.startswith("Paralegal") else "usr_atty_01"
user_id = st.sidebar.text_input("User ID", value=default_id, key=f"uid_{role}")
actor = Actor(user_id, "staff" if role.startswith("Paralegal") else "attorney")
st.sidebar.caption("AI extracts candidate facts only. Humans approve. "
                   "No legal advice is generated anywhere in this system.")


def guarded(fn, *args, success=None, **kwargs):
    """Run a service call and show any expected error nicely instead of a stack trace."""
    try:
        result = fn(*args, **kwargs)
        if success:
            st.success(success)
        return result
    except IntakeError as exc:
        st.error(str(exc))
        return None


def matter_label(m: dict) -> str:
    return f"{m['matter_id']}  [{m['status']}]"


# ---------------------------------------------------------------- staff workbench
def staff_view():
    st.title("Staff Review Workbench")

    with st.expander("1. Ingest a document bundle (2 to 4 files)", expanded=True):
        left, right = st.columns(2)
        with left:
            uploads = st.file_uploader("Upload .txt, .md or .pdf files",
                                       type=["txt", "md", "pdf"], accept_multiple_files=True)
            if st.button("Ingest uploaded bundle"):
                docs = [{"file_name": u.name, "content": u.getvalue()} for u in uploads]
                res = guarded(svc.ingest_bundle, actor, docs)
                if res:
                    st.session_state["matter"] = res["matter_id"]
                    st.success(f"Registered {res['matter_id']} ({res['status']})")
        with right:
            sample = st.selectbox("...or load a synthetic sample bundle", list_samples())
            if st.button("Ingest sample bundle"):
                res = guarded(svc.ingest_bundle, actor, load_sample(sample))
                if res:
                    st.session_state["matter"] = res["matter_id"]
                    st.success(f"Registered {res['matter_id']} ({res['status']})")

    matters = svc.list_matters()
    if not matters:
        st.info("No matters yet. Ingest a bundle above.")
        return
    ids = [m["matter_id"] for m in matters]
    default = ids.index(st.session_state["matter"]) if st.session_state.get("matter") in ids else 0
    labels = {m["matter_id"]: matter_label(m) for m in matters}
    matter_id = st.selectbox("2. Select a matter", ids, index=default,
                             format_func=lambda i: labels[i])
    review = svc.get_review(actor, matter_id)
    status = review["review_status"]
    st.subheader(f"{matter_id}: {status}")

    facts = review["candidate_facts"]
    st.markdown("**Candidate facts** (every fact is cited to a document, page and line)")
    st.dataframe(
        [{"Fact": f["fact_id"], "Category": f["category"], "Value": f["value"],
          "State": f["review_state"], "Confidence": f["confidence"],
          "Source": ("staff entered" if f["source_type"] == "STAFF_ENTERED" else
                     f"{f['source_reference']['doc_id']} p{f['source_reference']['page']} "
                     f"L{f['source_reference']['line_range']}")} for f in facts],
        use_container_width=True, hide_index=True)

    # click-to-source viewer
    cited = [f for f in facts if f["source_type"] == "AI_EXTRACTED"]
    if cited:
        cited_by_id = {f["fact_id"]: f for f in cited}
        pick_id = st.selectbox("Show source for fact", list(cited_by_id),
                               format_func=lambda i: f"{i} {cited_by_id[i]['category']} = "
                                                     f"{cited_by_id[i]['value']}")
        ref = cited_by_id[pick_id]["source_reference"]
        lines = svc.get_source_excerpt(matter_id, ref["doc_id"], ref["page"], ref["line_range"])
        st.code("\n".join(f">> {n}: {t}" for n, t in lines) or "(source not found)")

    in_review = status in ("FLAGGED_REVIEW", "READY_FOR_REVIEW")
    flags = review["discrepancy_flags"]
    open_flags = [f for f in flags if f["status"] == "OPEN"]

    st.markdown("**Discrepancy flags**")
    if not flags:
        st.write("None.")
    for fl in flags:
        icon = {"CONFLICT": "🔴", "MISSING": "🟠", "DUPLICATE": "🔵"}[fl["flag_type"]]
        done = " (resolved)" if fl["status"] == "RESOLVED" else ""
        with st.expander(f"{icon} {fl['flag_type']} - {fl['category']}{done}",
                         expanded=fl["status"] == "OPEN" and fl["severity"] == "BLOCKING"):
            st.write(fl["description"])
            if not (in_review and fl["status"] == "OPEN" and fl["severity"] == "BLOCKING"):
                continue
            key = fl["flag_id"]
            if fl["flag_type"] == "CONFLICT":
                by_id = {f["fact_id"]: f for f in facts}
                options = [i for i in fl["affected_fact_ids"] if by_id[i]["review_state"] != "REJECTED"]
                keep = st.radio("Keep which value?", options, key=f"keep_{key}",
                                format_func=lambda i: f"{by_id[i]['value']}  ({by_id[i]['source_reference']['doc_id']})")
                corrected = st.text_input("Corrected value (optional - leave blank to keep as is)",
                                          key=f"corr_{key}")
                note = st.text_input("Resolution note (required)", key=f"note_{key}")
                if st.button("Resolve conflict", key=f"res_{key}"):
                    action = "EDIT_AND_APPROVE" if corrected.strip() else "APPROVE"
                    if guarded(svc.resolve_fact, actor, matter_id, keep, action,
                               corrected_value=corrected, resolution_note=note):
                        st.rerun()
            elif fl["flag_type"] == "MISSING":
                value = st.text_input("Value", key=f"val_{key}")
                note = st.text_input("Where did this come from? (required)", key=f"src_{key}")
                if st.button("Add missing fact", key=f"add_{key}"):
                    if guarded(svc.add_missing_fact, actor, matter_id, fl["category"], value, note):
                        st.rerun()

    if in_review:
        st.markdown("**Review actions**")
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Approve all unflagged facts"):
                n = guarded(svc.approve_all_unflagged, actor, matter_id)
                if n is not None:
                    st.rerun()
        with c2:
            if st.button("Sign off and send to attorney", type="primary",
                         disabled=bool([f for f in open_flags if f["severity"] == "BLOCKING"])):
                if guarded(svc.sign_off, actor, matter_id):
                    st.rerun()
        with st.expander("Reject or edit a single fact"):
            active = [f for f in facts if f["review_state"] != "REJECTED"]
            if active:
                active_by_id = {f["fact_id"]: f for f in active}
                fact_id = st.selectbox("Fact", list(active_by_id), key="single_fact",
                                       format_func=lambda i: f"{i} {active_by_id[i]['category']} = "
                                                             f"{active_by_id[i]['value']}")
                fact = active_by_id[fact_id]
                new_val = st.text_input("New value (only for edit)", key="single_val")
                note = st.text_input("Note", key="single_note")
                a, b, c = st.columns(3)
                if a.button("Approve"):
                    if guarded(svc.resolve_fact, actor, matter_id, fact["fact_id"], "APPROVE",
                               resolution_note=note):
                        st.rerun()
                if b.button("Edit and approve"):
                    if guarded(svc.resolve_fact, actor, matter_id, fact["fact_id"],
                               "EDIT_AND_APPROVE", corrected_value=new_val, resolution_note=note):
                        st.rerun()
                if c.button("Reject"):
                    if guarded(svc.resolve_fact, actor, matter_id, fact["fact_id"], "REJECT",
                               resolution_note=note):
                        st.rerun()
    else:
        st.info(f"Matter is {status}. Review actions are closed.")

    with st.expander("Audit log"):
        st.dataframe(svc.get_audit(matter_id), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------- attorney portal
def attorney_view():
    st.title("Attorney Portal")
    matters = svc.list_matters()
    if not matters:
        st.info("No matters yet.")
        return
    labels = {m["matter_id"]: matter_label(m) for m in matters}
    status_of = {m["matter_id"]: m["status"] for m in matters}
    matter_id = st.selectbox("Matter", list(labels), format_func=lambda i: labels[i])
    report = guarded(svc.get_attorney_report, actor, matter_id)
    if report is None:
        return  # AccessDenied already displayed (FR-06)
    st.markdown(report)
    st.divider()
    if status_of[matter_id] == "ATTORNEY_REVIEW":
        decision = st.radio("Decision", ["ACCEPT", "REJECT", "REFER"], horizontal=True)
        note = st.text_input("Note")
        if st.button("Record decision", type="primary"):
            if guarded(svc.record_attorney_decision, actor, matter_id, decision, note):
                st.rerun()
    else:
        st.info("A decision has already been recorded for this matter.")


if actor.role == "staff":
    staff_view()
else:
    attorney_view()
