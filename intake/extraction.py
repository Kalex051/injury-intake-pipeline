"""Candidate-fact extraction with page/line citations (FR-02).

Prototype note: extraction is deterministic and rule-based (labelled fields plus one
narrative date rule). It stands in for the planned LLM extractor behind the same
output contract, so an LLM can replace `extract_facts` later without changing callers.
"""
import re
from datetime import datetime

from .loaders import split_pages

LABEL_TO_CATEGORY = {
    "client name": "Client_Name", "name": "Client_Name", "patient": "Client_Name",
    "patient name": "Client_Name",
    "date of incident": "Incident_Date", "incident date": "Incident_Date",
    "date of accident": "Incident_Date", "date of loss": "Incident_Date",
    "location": "Incident_Location", "incident location": "Incident_Location",
    "accident location": "Incident_Location",
    "injury": "Injury_Description", "injury description": "Injury_Description",
    "diagnosis": "Injury_Description",
    "provider": "Provider", "treating provider": "Provider", "physician": "Provider",
    "date of service": "Date_of_Service",
    "insurer": "Insurer", "insurance carrier": "Insurer",
    "claim number": "Claim_Number", "claim #": "Claim_Number",
}

REQUIRED_CATEGORIES = [
    "Client_Name", "Incident_Date", "Incident_Location", "Injury_Description", "Provider",
]
# Categories where several different values are normal (two providers, two visits).
MULTI_VALUED = {"Provider", "Date_of_Service"}
DATE_CATEGORIES = {"Incident_Date", "Date_of_Service"}

DATE_FORMATS = ["%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%m/%d/%Y", "%m/%d/%y"]
DATE_SEARCH = re.compile(
    r"(\d{4}-\d{2}-\d{2}|[A-Z][a-z]{2,8}\.? \d{1,2}, \d{4}|\d{1,2}/\d{1,2}/\d{2,4})"
)
LABEL_LINE = re.compile(r"^\s*([A-Za-z# ]{2,30}):\s*(.+?)\s*$")
INCIDENT_WORDS = re.compile(r"accident|collision|crash|incident", re.IGNORECASE)


def normalize_date(value: str):
    """Return ISO date string, or None if the value is not a recognised date."""
    cleaned = value.strip().rstrip(".")
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def normalize_for_compare(category: str, value: str) -> str:
    if category in DATE_CATEGORIES:
        return normalize_date(value) or value.strip().lower()
    return re.sub(r"\s+", " ", value.strip().lower()).rstrip(".")


def extract_facts(doc_id: str, text: str) -> list:
    facts, labelled = [], set()
    narrative = None
    for page_no, lines in split_pages(text):
        for idx, line in enumerate(lines, start=1):
            m = LABEL_LINE.match(line)
            if m:
                category = LABEL_TO_CATEGORY.get(m.group(1).strip().lower())
                if category:
                    value = m.group(2).strip()
                    confidence = 0.95
                    if category in DATE_CATEGORIES:
                        iso = normalize_date(value)
                        value, confidence = (iso, 0.95) if iso else (value, 0.5)
                    labelled.add(category)
                    facts.append(_fact(doc_id, category, value, line, page_no, idx, confidence))
                    continue
            if narrative is None and INCIDENT_WORDS.search(line):
                d = DATE_SEARCH.search(line)
                iso = normalize_date(d.group(1)) if d else None
                if iso:
                    narrative = _fact(doc_id, "Incident_Date", iso, line, page_no, idx, 0.6)
    if narrative and "Incident_Date" not in labelled:
        facts.append(narrative)
    return facts


def _fact(doc_id, category, value, line, page, idx, confidence) -> dict:
    return {
        "category": category, "value": value, "raw_text": line.strip(),
        "doc_id": doc_id, "page": page, "line_range": f"{idx}-{idx}",
        "confidence": confidence,
    }
