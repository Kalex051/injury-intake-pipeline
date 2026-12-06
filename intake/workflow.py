"""Workflow Orchestrator: state machine, RBAC, review actions, attorney gate.

Matter states (planned design, Section 7.4, plus two refinements - see docs/DESIGN_CHANGES.md):
REGISTERED -> CANDIDATE_PARSED -> FLAGGED_REVIEW <-> READY_FOR_REVIEW
-> APPROVED_REPORT -> ATTORNEY_REVIEW -> ATTORNEY_DECIDED
"""
import json
from dataclasses import dataclass
from datetime import datetime

from .db import Database, sha256_text, utcnow
from .errors import AccessDenied, ValidationError, WorkflowError
from .extraction import (DATE_CATEGORIES, MULTI_VALUED, REQUIRED_CATEGORIES, extract_facts,
                         normalize_date, normalize_for_compare)
from .flagging import compute_flags
from .loaders import check_extension, get_lines, load_text
from .report import APPROVED_STATES, build_report

ALLOWED_TRANSITIONS = {
    "REGISTERED": {"CANDIDATE_PARSED"},
    "CANDIDATE_PARSED": {"FLAGGED_REVIEW", "READY_FOR_REVIEW"},
    "FLAGGED_REVIEW": {"READY_FOR_REVIEW"},
    "READY_FOR_REVIEW": {"FLAGGED_REVIEW", "APPROVED_REPORT"},
    "APPROVED_REPORT": {"ATTORNEY_REVIEW"},
    "ATTORNEY_REVIEW": {"ATTORNEY_DECIDED"},
    "ATTORNEY_DECIDED": set(),
}
REVIEW_STATUSES = ("FLAGGED_REVIEW", "READY_FOR_REVIEW")
ATTORNEY_VISIBLE = ("ATTORNEY_REVIEW", "ATTORNEY_DECIDED")
ACTIONS = {"APPROVE", "EDIT_AND_APPROVE", "REJECT"}
DECISIONS = {"ACCEPT", "REJECT", "REFER"}


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str  # "staff" or "attorney"


class IntakeService:
    def __init__(self, db: Database):
        self.db = db

    # ------------------------------------------------------------------ helpers
    def _audit(self, matter_id, user_id, event, entity_id=None, prior=None, new=None, detail=None):
        self.db.run(
            "INSERT INTO audit_log (ts, matter_id, user_id, event, entity_id, prior_value, "
            "new_value, detail) VALUES (?,?,?,?,?,?,?,?)",
            (utcnow(), matter_id, user_id, event, entity_id, prior, new, detail),
        )

    def _require(self, actor: Actor, role: str, matter_id=None):
        if actor.role != role:
            self._audit(matter_id, actor.user_id, "ACCESS_DENIED", detail=f"needs role '{role}'")
            raise AccessDenied(f"403 Access Denied: this action requires the '{role}' role.")

    def _matter(self, matter_id: str) -> dict:
        m = self.db.one("SELECT * FROM matters WHERE matter_id=?", (matter_id,))
        if not m:
            raise WorkflowError(f"Unknown matter '{matter_id}'.")
        return m

    def _transition(self, matter_id, new_status, user_id, detail=""):
        current = self._matter(matter_id)["status"]
        if new_status not in ALLOWED_TRANSITIONS[current]:
            raise WorkflowError(f"Illegal transition {current} -> {new_status}.")
        self.db.run("UPDATE matters SET status=? WHERE matter_id=?", (new_status, matter_id))
        self._audit(matter_id, user_id, "STATE_CHANGE", matter_id, current, new_status, detail)

    def _next_id(self, table: str, prefix: str, start: int) -> str:
        n = self.db.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]
        return f"{prefix}{start + n}"

    def _insert_fact(self, matter_id, f: dict, source_type, state) -> str:
        fact_id = self._next_id("facts", "f_", 101)
        self.db.run(
            "INSERT INTO facts (fact_id, matter_id, category, value, raw_text, doc_id, page, "
            "line_range, confidence, source_type, review_state) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (fact_id, matter_id, f["category"], f["value"], f.get("raw_text"), f.get("doc_id"),
             f.get("page"), f.get("line_range"), f.get("confidence"), source_type, state),
        )
        return fact_id

    def _insert_flag(self, matter_id, fl: dict) -> str:
        flag_id = self._next_id("flags", "fl_", 1)
        self.db.run(
            "INSERT INTO flags (flag_id, matter_id, flag_type, severity, category, description, "
            "affected_fact_ids, status) VALUES (?,?,?,?,?,?,?,'OPEN')",
            (flag_id, matter_id, fl["flag_type"], fl["severity"], fl["category"],
             fl["description"], json.dumps(fl["affected_fact_ids"])),
        )
        return flag_id

    def _active_facts(self, matter_id):
        return self.db.all(
            "SELECT * FROM facts WHERE matter_id=? AND review_state != 'REJECTED' ORDER BY fact_id",
            (matter_id,))

    def _open_blocking(self, matter_id):
        return self.db.all(
            "SELECT * FROM flags WHERE matter_id=? AND status='OPEN' AND severity='BLOCKING'",
            (matter_id,))

    def _resolve_flag(self, flag_id, user_id, note, matter_id):
        self.db.run("UPDATE flags SET status='RESOLVED', resolved_by=?, resolution_note=? "
                    "WHERE flag_id=?", (user_id, note, flag_id))
        self._audit(matter_id, user_id, "FLAG_RESOLVED", flag_id, "OPEN", "RESOLVED", note)

    def _refresh_flags(self, matter_id, user_id, note=""):
        """Re-evaluate open blocking flags after any staff action and move the matter state."""
        active = self._active_facts(matter_id)
        for fl in self._open_blocking(matter_id):
            cat_facts = [f for f in active if f["category"] == fl["category"]]
            if fl["flag_type"] == "CONFLICT":
                distinct = {normalize_for_compare(fl["category"], f["value"]) for f in cat_facts}
                if len(distinct) <= 1:
                    self._resolve_flag(fl["flag_id"], user_id, note, matter_id)
            elif fl["flag_type"] == "MISSING" and cat_facts:
                self._resolve_flag(fl["flag_id"], user_id, note, matter_id)
        open_missing = {f["category"] for f in self._open_blocking(matter_id)
                        if f["flag_type"] == "MISSING"}
        for cat in REQUIRED_CATEGORIES:  # a rejection can re-create a missing item
            if cat not in open_missing and not any(f["category"] == cat for f in active):
                self._insert_flag(matter_id, {
                    "flag_type": "MISSING", "severity": "BLOCKING", "category": cat,
                    "description": f"Required fact '{cat}' has no active value.",
                    "affected_fact_ids": []})
        status = self._matter(matter_id)["status"]
        blocking = len(self._open_blocking(matter_id))
        if status == "FLAGGED_REVIEW" and blocking == 0:
            self._transition(matter_id, "READY_FOR_REVIEW", user_id, "all blocking flags cleared")
        elif status == "READY_FOR_REVIEW" and blocking > 0:
            self._transition(matter_id, "FLAGGED_REVIEW", user_id, "new blocking flag")

    # ------------------------------------------------------------------ ingest
    def ingest_bundle(self, actor: Actor, documents: list) -> dict:
        """documents: [{"file_name": str, "content": bytes} or {"file_name": str, "text": str}]"""
        self._require(actor, "staff")
        if not 2 <= len(documents) <= 4:
            raise ValidationError(f"A bundle must contain 2 to 4 files (got {len(documents)}).")
        loaded = []
        for d in documents:
            name = d.get("file_name", "")
            check_extension(name)
            text = d["text"] if d.get("text") is not None else load_text(name, d.get("content", b""))
            if not text.strip():
                raise ValidationError(f"File '{name}' is empty.")
            loaded.append((name, text))

        n = self.db.one("SELECT COUNT(*) AS n FROM matters")["n"] + 1
        matter_id = f"mat_{n:04d}_{datetime.now().year}"
        self.db.run("INSERT INTO matters (matter_id, status, created_at, created_by) "
                    "VALUES (?,?,?,?)", (matter_id, "REGISTERED", utcnow(), actor.user_id))
        self._audit(matter_id, actor.user_id, "MATTER_REGISTERED", matter_id, None, "REGISTERED",
                    f"{len(loaded)} documents")

        registered = []
        for i, (name, text) in enumerate(loaded, start=1):
            doc_id = f"doc_{i:02d}"
            self.db.run("INSERT INTO documents (matter_id, doc_id, file_name, sha256, text) "
                        "VALUES (?,?,?,?,?)", (matter_id, doc_id, name, sha256_text(text), text))
            registered.append({"doc_id": doc_id, "file_name": name})

        for doc in registered:
            text = self.db.one("SELECT text FROM documents WHERE matter_id=? AND doc_id=?",
                               (matter_id, doc["doc_id"]))["text"]
            for fact in extract_facts(doc["doc_id"], text):
                self._insert_fact(matter_id, fact, "AI_EXTRACTED", "UNREVIEWED_CANDIDATE")
        self._transition(matter_id, "CANDIDATE_PARSED", "system", "extraction complete")

        flags = compute_flags(self._active_facts(matter_id))
        for fl in flags:
            self._insert_flag(matter_id, fl)
        self._audit(matter_id, "system", "FLAGS_GENERATED", None, None, str(len(flags)))
        blocking = any(f["severity"] == "BLOCKING" for f in flags)
        self._transition(matter_id, "FLAGGED_REVIEW" if blocking else "READY_FOR_REVIEW",
                         "system", "flagging complete")
        return {"matter_id": matter_id, "status": self._matter(matter_id)["status"],
                "registered_documents": registered}

    # ------------------------------------------------------------------ reads
    def list_matters(self) -> list:
        return self.db.all("SELECT matter_id, status, created_at FROM matters ORDER BY matter_id")

    def get_review(self, actor: Actor, matter_id: str) -> dict:
        self._require(actor, "staff", matter_id)
        m = self._matter(matter_id)
        facts = self.db.all("SELECT * FROM facts WHERE matter_id=? ORDER BY fact_id", (matter_id,))
        flags = self.db.all("SELECT * FROM flags WHERE matter_id=? ORDER BY flag_id", (matter_id,))
        return {
            "matter_id": matter_id, "review_status": m["status"],
            "candidate_facts": [{
                "fact_id": f["fact_id"], "category": f["category"], "value": f["value"],
                "confidence": f["confidence"], "source_type": f["source_type"],
                "source_reference": {"doc_id": f["doc_id"], "page": f["page"],
                                     "line_range": f["line_range"]},
                "review_state": f["review_state"]} for f in facts],
            "discrepancy_flags": [{
                "flag_id": fl["flag_id"], "flag_type": fl["flag_type"],
                "severity": fl["severity"], "category": fl["category"],
                "description": fl["description"], "status": fl["status"],
                "affected_fact_ids": json.loads(fl["affected_fact_ids"])} for fl in flags],
        }

    def get_source_excerpt(self, matter_id, doc_id, page, line_range) -> list:
        """Resolve a citation to [(line_no, text)] - powers click-to-source (NFR-02)."""
        doc = self.db.one("SELECT text FROM documents WHERE matter_id=? AND doc_id=?",
                          (matter_id, doc_id))
        return get_lines(doc["text"], page, line_range) if doc else []

    def get_audit(self, matter_id: str) -> list:
        return self.db.all("SELECT * FROM audit_log WHERE matter_id=? ORDER BY id", (matter_id,))

    # ------------------------------------------------------------------ staff review
    def resolve_fact(self, actor: Actor, matter_id, fact_id, action,
                     corrected_value=None, resolution_note="") -> dict:
        self._require(actor, "staff", matter_id)
        m = self._matter(matter_id)
        if m["status"] not in REVIEW_STATUSES:
            raise WorkflowError(f"Matter is in {m['status']}; review actions are not allowed.")
        if action not in ACTIONS:
            raise ValidationError(f"Unknown action '{action}'.")
        fact = self.db.one("SELECT * FROM facts WHERE fact_id=? AND matter_id=?",
                           (fact_id, matter_id))
        if not fact:
            raise WorkflowError(f"Unknown fact '{fact_id}'.")
        if fact["review_state"] == "REJECTED":
            raise WorkflowError("That fact was already rejected.")

        cat = fact["category"]
        in_conflict = any(f["flag_type"] == "CONFLICT" and f["category"] == cat
                          for f in self._open_blocking(matter_id))
        if in_conflict and action != "REJECT" and not resolution_note.strip():
            raise ValidationError("A resolution note is required when resolving a conflict.")

        if action == "REJECT":
            self.db.run("UPDATE facts SET review_state='REJECTED' WHERE fact_id=?", (fact_id,))
            self._audit(matter_id, actor.user_id, "FACT_REJECTED", fact_id,
                        fact["value"], None, resolution_note)
        else:
            new_value = fact["value"]
            if action == "EDIT_AND_APPROVE":
                if not (corrected_value or "").strip():
                    raise ValidationError("A corrected value is required.")
                new_value = corrected_value.strip()
                if cat in DATE_CATEGORIES:
                    iso = normalize_date(new_value)
                    if not iso:
                        raise ValidationError("Dates must look like 2026-03-12 or March 12, 2026.")
                    new_value = iso
            state = "STAFF_MODIFIED" if new_value != fact["value"] else "STAFF_APPROVED"
            self.db.run("UPDATE facts SET value=?, review_state=? WHERE fact_id=?",
                        (new_value, state, fact_id))
            self._audit(matter_id, actor.user_id, "FACT_" + state, fact_id,
                        fact["value"], new_value, resolution_note)
            if in_conflict and cat not in MULTI_VALUED:
                keep = normalize_for_compare(cat, new_value)
                for other in self._active_facts(matter_id):
                    if (other["category"] == cat and other["fact_id"] != fact_id
                            and normalize_for_compare(cat, other["value"]) != keep):
                        self.db.run("UPDATE facts SET review_state='REJECTED' WHERE fact_id=?",
                                    (other["fact_id"],))
                        self._audit(matter_id, actor.user_id, "FACT_REJECTED", other["fact_id"],
                                    other["value"], None, f"superseded by {fact_id}")
        self._refresh_flags(matter_id, actor.user_id, resolution_note)
        return {"fact_id": fact_id, "matter_status": self._matter(matter_id)["status"],
                "fact": self.db.one("SELECT * FROM facts WHERE fact_id=?", (fact_id,))}

    def add_missing_fact(self, actor: Actor, matter_id, category, value, source_note) -> str:
        self._require(actor, "staff", matter_id)
        m = self._matter(matter_id)
        if m["status"] not in REVIEW_STATUSES:
            raise WorkflowError(f"Matter is in {m['status']}; review actions are not allowed.")
        if category not in REQUIRED_CATEGORIES:
            raise ValidationError(f"'{category}' is not a required category.")
        if any(f["category"] == category for f in self._active_facts(matter_id)):
            raise WorkflowError(f"'{category}' already has a value; edit it instead.")
        if not value.strip() or not source_note.strip():
            raise ValidationError("A value and a source note are both required.")
        value = value.strip()
        if category in DATE_CATEGORIES:
            value = normalize_date(value) or ""
            if not value:
                raise ValidationError("Dates must look like 2026-03-12 or March 12, 2026.")
        fact_id = self._insert_fact(matter_id, {"category": category, "value": value,
                                                "confidence": 1.0}, "STAFF_ENTERED", "STAFF_APPROVED")
        self._audit(matter_id, actor.user_id, "FACT_ADDED_BY_STAFF", fact_id, None, value, source_note)
        self._refresh_flags(matter_id, actor.user_id, source_note)
        return fact_id

    def approve_all_unflagged(self, actor: Actor, matter_id) -> int:
        self._require(actor, "staff", matter_id)
        m = self._matter(matter_id)
        if m["status"] not in REVIEW_STATUSES:
            raise WorkflowError(f"Matter is in {m['status']}; review actions are not allowed.")
        blocked = {f["category"] for f in self._open_blocking(matter_id)}
        count = 0
        for f in self._active_facts(matter_id):
            if f["review_state"] == "UNREVIEWED_CANDIDATE" and f["category"] not in blocked:
                self.db.run("UPDATE facts SET review_state='STAFF_APPROVED' WHERE fact_id=?",
                            (f["fact_id"],))
                self._audit(matter_id, actor.user_id, "FACT_STAFF_APPROVED", f["fact_id"],
                            "UNREVIEWED_CANDIDATE", "STAFF_APPROVED", "bulk approve (unflagged)")
                count += 1
        return count

    def sign_off(self, actor: Actor, matter_id) -> dict:
        self._require(actor, "staff", matter_id)
        m = self._matter(matter_id)
        if m["status"] != "READY_FOR_REVIEW":
            raise WorkflowError(
                f"Sign-off blocked: matter is {m['status']}. Clear all blocking flags first.")
        pending = [f for f in self._active_facts(matter_id)
                   if f["review_state"] == "UNREVIEWED_CANDIDATE"]
        if pending:
            raise WorkflowError(f"Sign-off blocked: {len(pending)} fact(s) are still unreviewed.")
        docs = self.db.all("SELECT doc_id, file_name, sha256 FROM documents WHERE matter_id=? "
                           "ORDER BY doc_id", (matter_id,))
        facts = self.db.all("SELECT * FROM facts WHERE matter_id=? ORDER BY fact_id", (matter_id,))
        flags = self.db.all("SELECT * FROM flags WHERE matter_id=? ORDER BY flag_id", (matter_id,))
        report = build_report(m, docs, facts, flags)  # may raise LegalAdviceBlocked
        self.db.run("UPDATE matters SET report_md=? WHERE matter_id=?", (report, matter_id))
        self._transition(matter_id, "APPROVED_REPORT", actor.user_id, "staff sign-off")
        self._audit(matter_id, actor.user_id, "SIGN_OFF", matter_id)
        self._transition(matter_id, "ATTORNEY_REVIEW", "system", "report unlocked for attorney")
        return {"matter_id": matter_id, "status": "ATTORNEY_REVIEW"}

    # ------------------------------------------------------------------ attorney
    def get_attorney_report(self, actor: Actor, matter_id) -> str:
        self._require(actor, "attorney", matter_id)
        m = self._matter(matter_id)
        if m["status"] not in ATTORNEY_VISIBLE:
            self._audit(matter_id, actor.user_id, "ACCESS_DENIED", matter_id,
                        detail=f"matter is {m['status']}")
            raise AccessDenied(
                f"403 Access Denied: matter {matter_id} is {m['status']} (not staff-approved).")
        return m["report_md"]

    def record_attorney_decision(self, actor: Actor, matter_id, decision, note="") -> dict:
        self._require(actor, "attorney", matter_id)
        m = self._matter(matter_id)
        if m["status"] != "ATTORNEY_REVIEW":
            raise AccessDenied(f"403 Access Denied: matter is {m['status']}.")
        if decision not in DECISIONS:
            raise ValidationError(f"Decision must be one of {sorted(DECISIONS)}.")
        self.db.run("UPDATE matters SET attorney_decision=?, attorney_user=?, attorney_note=?, "
                    "decided_at=? WHERE matter_id=?",
                    (decision, actor.user_id, note, utcnow(), matter_id))
        self._audit(matter_id, actor.user_id, "ATTORNEY_DECISION", matter_id, None, decision, note)
        self._transition(matter_id, "ATTORNEY_DECIDED", actor.user_id, decision)
        return {"matter_id": matter_id, "status": "ATTORNEY_DECIDED", "decision": decision}
