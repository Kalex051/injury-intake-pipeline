"""Matter-intake report generation (FR-05) and readability check (NFR-05)."""
import re

from .guards import assert_no_legal_advice

APPROVED_STATES = ("STAFF_APPROVED", "STAFF_MODIFIED")


def _syllables(word: str) -> int:
    word = word.lower()
    groups = re.findall(r"[aeiouy]+", word)
    count = len(groups)
    if word.endswith("e") and count > 1 and not word.endswith("le"):
        count -= 1
    return max(count, 1)


def flesch_reading_ease(text: str) -> float:
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    words = re.findall(r"[A-Za-z']+", text)
    if not sentences or not words:
        return 0.0
    syllables = sum(_syllables(w) for w in words)
    return 206.835 - 1.015 * (len(words) / len(sentences)) - 84.6 * (syllables / len(words))


def build_narrative(matter_id: str, facts: list) -> str:
    approved = [f for f in facts if f["review_state"] in APPROVED_STATES]
    changed = [f for f in approved if f["review_state"] == "STAFF_MODIFIED"]
    rejected = [f for f in facts if f["review_state"] == "REJECTED"]
    return (
        f"This report covers matter {matter_id}. "
        f"Staff approved {len(approved)} facts. "
        f"Staff changed {len(changed)} of them. "
        f"Staff set aside {len(rejected)} facts that did not match. "
        "The attorney decides whether to take the matter."
    )


def _source(f: dict) -> str:
    if f["source_type"] == "STAFF_ENTERED":
        return "Entered by staff"
    start, _, end = f["line_range"].partition("-")
    lines = f"line {start}" if start == end else f"lines {start}-{end}"
    return f"{f['doc_id']}, page {f['page']}, {lines}"


def build_report(matter: dict, documents: list, facts: list, flags: list) -> str:
    narrative = build_narrative(matter["matter_id"], facts)
    assert_no_legal_advice(narrative)  # NFR-06: guard every generated sentence

    approved = [f for f in facts if f["review_state"] in APPROVED_STATES]
    rejected = [f for f in facts if f["review_state"] == "REJECTED"]
    info_flags = [fl for fl in flags if fl["severity"] == "INFO"]
    resolved = [fl for fl in flags if fl["severity"] == "BLOCKING" and fl["status"] == "RESOLVED"]

    lines = [
        f"# Matter Intake Report: {matter['matter_id']}", "",
        "**Review status:** STAFF APPROVED (ready for attorney review)", "",
        narrative, "",
        "## Source documents", "",
    ]
    lines += [f"- `{d['doc_id']}`: {d['file_name']} (sha256 `{d['sha256'][:12]}...`)" for d in documents]
    lines += ["", "## Approved facts", "",
              "| Category | Value | Review state | Source |", "|---|---|---|---|"]
    for f in sorted(approved, key=lambda x: x["category"]):
        lines.append(f"| {f['category']} | {f['value']} | {f['review_state']} | {_source(f)} |")

    lines += ["", "## Open questions", ""]
    if info_flags:
        lines += [f"- (Info) {fl['description']}" for fl in info_flags]
    else:
        lines.append("- None.")

    lines += ["", "## Discrepancies resolved by staff", ""]
    if resolved:
        lines += [f"- {fl['description']} Note: {fl['resolution_note'] or 'n/a'}" for fl in resolved]
    else:
        lines.append("- None.")

    lines += ["", "## Facts set aside by staff", ""]
    if rejected:
        lines += [f"- {f['category']}: {f['value']} ({_source(f)})" for f in rejected]
    else:
        lines.append("- None.")
    lines += ["", "_AI extracted the candidate facts. Staff reviewed every fact. "
              "This report gives no legal advice._"]
    return "\n".join(lines)
