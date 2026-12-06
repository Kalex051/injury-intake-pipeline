"""Cross-document discrepancy detection (FR-03).

Flag types:
  CONFLICT   (BLOCKING) a single-valued category has >1 distinct value
  MISSING    (BLOCKING) a required category has no value anywhere in the bundle
  DUPLICATE  (INFO)     the same value appears in 2+ documents (never blocks sign-off)
"""
from collections import defaultdict

from .extraction import MULTI_VALUED, REQUIRED_CATEGORIES, normalize_for_compare


def compute_flags(facts: list) -> list:
    """`facts` are dicts with fact_id, category, value, doc_id, review_state."""
    by_cat = defaultdict(list)
    for f in facts:
        if f["review_state"] != "REJECTED":
            by_cat[f["category"]].append(f)

    flags = []
    for category in REQUIRED_CATEGORIES:
        if not by_cat.get(category):
            flags.append({
                "flag_type": "MISSING", "severity": "BLOCKING", "category": category,
                "description": f"Required fact '{category}' was not found in any document.",
                "affected_fact_ids": [],
            })

    for category, items in by_cat.items():
        groups = defaultdict(list)
        for f in items:
            groups[normalize_for_compare(category, f["value"])].append(f)

        if category not in MULTI_VALUED and len(groups) > 1:
            parts = ", ".join(f"{f['doc_id']} ({f['value']})" for f in items)
            flags.append({
                "flag_type": "CONFLICT", "severity": "BLOCKING", "category": category,
                "description": f"{category} conflicts across documents: {parts}.",
                "affected_fact_ids": [f["fact_id"] for f in items],
            })

        for group in groups.values():
            if len({f["doc_id"] for f in group}) > 1:
                docs = ", ".join(sorted({f["doc_id"] for f in group}))
                flags.append({
                    "flag_type": "DUPLICATE", "severity": "INFO", "category": category,
                    "description": f"{category} '{group[0]['value']}' repeated in {docs}.",
                    "affected_fact_ids": [f["fact_id"] for f in group],
                })
    return flags
