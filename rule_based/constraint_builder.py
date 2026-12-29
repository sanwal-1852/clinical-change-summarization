"""A structured block of assertions for the prompt of a language model."""

from collections import defaultdict
from typing import List

from shared_types import ClinicalTriple


CATEGORY_HEADERS: dict[str, str] = {
    "CHRONIC_CONDITION" : "📋 Chronic / Background Conditions",
    "ACUTE_FINDING"     : "🚨 Acute Findings / Active Problems",
    "SYMPTOM"           : "🩺 Presenting Symptoms",
    "NEGATED"           : "❌ Explicitly Denied / Absent",
    "TREATMENT"         : "💊 Treatments & Interventions",
    "LAB_VALUE"         : "🔬 Laboratory Values",
    "VITAL_SIGN"        : "📈 Vital Signs",
}

CATEGORY_ORDER = [
    "CHRONIC_CONDITION",
    "ACUTE_FINDING",
    "SYMPTOM",
    "NEGATED",
    "TREATMENT",
    "LAB_VALUE",
    "VITAL_SIGN",
]


def build_constraint_block(
    triples        : List[ClinicalTriple],
    min_confidence : float = 0.60,
    include_source : bool  = False,
) -> str:
    """Convert a list of ClinicalTriples into a structured constraint block for injection into the DeepSeekSummarizer prompt."""
    if not triples:
        return "[No clinical facts extracted — proceeding without constraints.]"

    by_category: dict[str, List[ClinicalTriple]] = defaultdict(list)
    for t in triples:
        if t.confidence >= min_confidence:
            by_category[t.category].append(t)

    if not by_category:
        return "[All triples below confidence threshold — proceeding without constraints.]"

    lines: List[str] = []
    total_facts = 0

    for cat in CATEGORY_ORDER:
        items = by_category.get(cat, [])
        if not items:
            continue

        seen: dict[str, ClinicalTriple] = {}
        for t in items:
            key = t.object.lower()
            if key not in seen or t.confidence > seen[key].confidence:
                seen[key] = t

        lines.append(f"\n{CATEGORY_HEADERS[cat]}")
        lines.append("─" * 50)

        for t in sorted(seen.values(), key=lambda x: -x.confidence):
            conf_str = f"[conf: {t.confidence:.2f}]"
            lines.append(f"  • {t.subject} — {t.relation} — {t.object} {conf_str}")
            if include_source:
                lines.append(f'    Source: "{t.sentence}"')
            total_facts += 1

    header = f"[Stage 3 Constraint Block | {total_facts} verified clinical facts]"
    return header + "\n" + "═" * 60 + "\n".join(lines)
