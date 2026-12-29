"""The facts of a note: its sections are found by their headings, list sections give one fact per item, and the
other sections give one fact per claim."""
import re

from claims import atomise, unwrap

SECTION_HEADINGS = {
    "chief_complaint": ["chief complaint"],
    "hpi": ["history of present illness"],
    "procedures": ["major surgical or invasive procedure"],
    "hospital_course": ["brief hospital course", "hospital course"],
    "discharge_diagnosis": ["discharge diagnosis", "discharge diagnoses", "final diagnosis", "final diagnoses"],
    "discharge_medications": ["discharge medications"],
    "allergies": ["allergies"],
    "past_medical_history": ["past medical history"],
    "social_history": ["social history"],
    "family_history": ["family history"],
    "physical_exam": ["physical exam", "physical examination"],
    "pertinent_results": ["pertinent results"],
    "medications_on_admission": ["medications on admission"],
    "discharge_condition": ["discharge condition"],
    "discharge_disposition": ["discharge disposition"],
    "discharge_instructions": ["discharge instructions"],
    "followup_instructions": ["followup instructions", "follow-up instructions"],
    "service": ["service"],
    "attending": ["attending"],
}
EXCLUDED_SECTIONS = ["discharge_instructions", "followup_instructions", "service", "attending", "preamble"]

_HEADING = re.compile(r"^\s*([A-Za-z][A-Za-z /\-]{2,50}):\s*(.*)$")
_CANON = {h: key for key, heads in SECTION_HEADINGS.items() for h in heads}


def parse_sections(text: str) -> dict:
    """Split a cleaned note into canonical sections; unknown headings stay body."""
    sections, current = {"preamble": []}, "preamble"
    for line in text.splitlines():
        m = _HEADING.match(line)
        key = _CANON.get(m.group(1).strip().lower()) if m else None
        if key:
            current = key
            sections.setdefault(current, [])
            if m.group(2).strip():
                sections[current].append(m.group(2).strip())
        else:
            sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


_ITEM_PREFIX = re.compile(r"^\s*(?:\d+[.)]|[-*])\s*")

LIST_SECTIONS = {
    "chief_complaint": "Chief complaint", "procedures": "Procedure",
    "discharge_diagnosis": "Discharge diagnosis",
    "discharge_medications": "Discharge medication", "allergies": "Allergy",
    "past_medical_history": "Past medical history",
    "medications_on_admission": "Medication on admission",
    "discharge_condition": "Discharge condition",
    "discharge_disposition": "Discharge disposition",
}


_NUMBERED = re.compile(r"^\s*\d+[.)]\s")
_DISPENSING = re.compile(r"\s*Disp:.*$")


def list_items(body: str) -> list:
    """One item per line; in a numbered list an unnumbered line is the wrapped continuation of the item above it. A plain one-per-line list (a past medical history) never merges, because its items often start in lower case and a merged history would hide separate conditions in one fact."""
    lines = [l.strip() for l in (body or "").splitlines() if l.strip()]
    numbered = any(_NUMBERED.match(l) for l in lines)
    items = []
    for l in lines:
        if numbered and not _NUMBERED.match(l) and items:
            items[-1] = f"{items[-1]} {l}"
        else:
            items.append(l)
    return items


def list_facts(key: str, body: str) -> list:
    out = []
    for line in list_items(body):
        item = _DISPENSING.sub("", _ITEM_PREFIX.sub("", line)).strip(" ,;")
        if key == "allergies":
            parts = [p.strip() for p in item.split(" / ")]
        elif key.endswith("medications") or key == "medications_on_admission":
            parts = [p.strip() for p in item.split(", ")] if not _NUMBERED.match(line) and item.count(", ") >= 2 else [item]
        else:
            parts = [item]
        out.extend(f"{LIST_SECTIONS[key]}: {p}" for p in parts if p)
    return out


def note_facts(sections: dict) -> dict:
    """Facts per clinical section; excluded sections are never listed."""
    return {k: list_facts(k, body) if k in LIST_SECTIONS else atomise(unwrap(body))
            for k, body in sections.items() if k not in EXCLUDED_SECTIONS}
