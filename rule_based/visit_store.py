"""Storage of the assertions of each visit between the extraction and the comparison of two visits."""
from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import date, datetime
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from clinical_extractor import Assertion

SCHEMA_VERSION = 2

ACCEPTED     = "accepted"
WRONG        = "wrong"
NOT_RELEVANT = "not_relevant"
REVIEW_STATUSES = frozenset({ACCEPTED, WRONG, NOT_RELEVANT})

REQUIRED_TRIPLE_KEYS = (
    "assertion_id", "section", "object",
    "polarity", "experiencer", "temporality", "course",
    "qualifiers", "cui", "source", "review_status",
)

EXTRACTOR_TRUTH_KEYS = (
    "cui", "char_start", "char_end", "surface_form", "doc_id", "subject_type",
)


class UnreadableVisit(ValueError):
    """A stored record the diff engine cannot consume.  Says why."""


def _missing_keys(triple: dict) -> List[str]:
    return [k for k in REQUIRED_TRIPLE_KEYS if k not in triple]


def assertion_from_triple(t: dict) -> Assertion:
    """One saved triple → one `Assertion`.  Strict: a missing key raises."""
    missing = _missing_keys(t)
    if missing:
        raise UnreadableVisit(
            f"assertion {t.get('assertion_id', '<no id>')!r} is missing "
            f"{missing} — written by a pre-reification schema. Refusing to "
            f"default the assertion axes."
        )
    status = t["review_status"]
    if status not in REVIEW_STATUSES:
        raise UnreadableVisit(
            f"assertion {t['assertion_id']!r} has review_status {status!r}, "
            f"expected one of {sorted(REVIEW_STATUSES)}"
        )
    return Assertion(
        assertion_id = t["assertion_id"],
        doc_id       = t.get("doc_id", ""),
        section      = t["section"] or "GENERAL",
        subject      = t.get("subject", "Patient") or "Patient",
        subject_type = t.get("subject_type", ""),
        relation     = t.get("relation", ""),
        object       = t["object"],
        object_type  = t.get("object_type") or t.get("category", ""),
        surface_form = t.get("surface_form", ""),
        polarity     = t["polarity"],
        experiencer  = t["experiencer"],
        temporality  = t["temporality"],
        course       = t["course"],
        qualifiers   = dict(t["qualifiers"] or {}),
        sentence     = t.get("sentence") or t.get("original_sentence", ""),
        char_start   = int(t.get("char_start", -1)),
        char_end     = int(t.get("char_end", -1)),
        source       = t["source"],
        cui          = t["cui"],
    )


def assertions_from_visit(visit: dict) -> Tuple[List[Assertion], Dict[str, str]]:
    """THE ADAPTER.  A stored visit record → exactly what `snapshot()` consumes."""
    triples = visit.get("triples")
    if not isinstance(triples, list):
        raise UnreadableVisit("record has no `triples` list")
    if not triples:
        raise UnreadableVisit("record has zero triples")

    assertions = [assertion_from_triple(t) for t in triples]
    review     = {a.assertion_id: t["review_status"]
                  for a, t in zip(assertions, triples)}

    ids = [a.assertion_id for a in assertions]
    if len(set(ids)) != len(ids):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        raise UnreadableVisit(f"duplicate assertion_ids in record: {dupes}")
    return assertions, review


def is_readable(visit: dict) -> Tuple[bool, str]:
    """(readable, reason) — for callers that want to report, not crash."""
    try:
        assertions_from_visit(visit)
        return True, ""
    except UnreadableVisit as e:
        return False, str(e)


def _check_date(visit_date: str) -> str:
    """A visit_date is a calendar date.  `datetime.now()` is not one."""
    try:
        return date.fromisoformat(str(visit_date).strip()).isoformat()
    except ValueError:
        raise UnreadableVisit(
            f"visit_date {visit_date!r} is not an ISO date (YYYY-MM-DD). "
            f"The diff is computed over an interval; a note has a clinical date, "
            f"and the time it happened to be typed is not it."
        )


def triple_from_assertion(a: Assertion, review_status: str = ACCEPTED) -> dict:
    """The inverse of `assertion_from_triple`, in v2 shape with no human deltas."""
    if review_status not in REVIEW_STATUSES:
        raise ValueError(f"bad review_status {review_status!r}")
    return {
        "assertion_id":      a.assertion_id,
        "section":           a.section,
        "original_sentence": a.sentence,
        "sentence":          a.sentence,
        "subject":           a.subject,
        "object":            a.object,
        "original_object":   a.object,
        "corrected_object":  "",
        "category":          a.object_type,
        "object_type":       a.object_type,
        "subject_type":      a.subject_type,

        "original_relation":  a.relation,
        "corrected_relation": "",
        "relation":           a.relation,

        "original_polarity":     a.polarity,
        "corrected_polarity":    "",
        "polarity":              a.polarity,
        "original_experiencer":  a.experiencer,
        "corrected_experiencer": "",
        "experiencer":           a.experiencer,
        "original_temporality":  a.temporality,
        "corrected_temporality": "",
        "temporality":           a.temporality,
        "original_course":       a.course,
        "corrected_course":      "",
        "course":                a.course,

        "qualifiers":           dict(a.qualifiers),
        "original_qualifiers":  dict(a.qualifiers),
        "corrected_qualifiers": {},

        "cui":          a.cui,
        "char_start":   a.char_start,
        "char_end":     a.char_end,
        "surface_form": a.surface_form,
        "doc_id":       a.doc_id,
        "source":       a.source,

        "review_status": review_status,
    }


def make_visit(patient_id: str, visit_id: str, visit_date: str, note_text: str,
               triples: Sequence[dict], *,
               doc_id: str = "",
               assertion_links: Optional[Sequence[dict]] = None,
               transitions: Optional[Sequence[dict]] = None,
               original_summary: str = "", edited_summary: str = "",
               constraint_block: str = "") -> dict:
    """Build a v2 visit record.  `triples` are already in v2 shape (the GUI merges its table edits with the extractor-truth fields; headless callers use `triple_from_assertion`)."""
    patient_id = str(patient_id).strip()
    visit_id   = str(visit_id).strip()
    if not patient_id:
        raise UnreadableVisit("patient_id is required — it is the join key")
    if not visit_id:
        raise UnreadableVisit("visit_id is required — it is half the upsert key")

    record = {
        "schema_version": SCHEMA_VERSION,
        "patient_id":     patient_id,
        "visit_id":       visit_id,
        "visit_date":     _check_date(visit_date),
        "doc_id":         doc_id,
        "saved_at":       datetime.now().isoformat(),
        "timestamp":      datetime.now().isoformat(),
        "note_text":      note_text,
        "triples":        [dict(t) for t in triples],
        "assertion_links": [dict(l) for l in (assertion_links or [])],
        "transitions":    [dict(t) for t in (transitions or [])],
        "constraint_block":   constraint_block,
        "original_summary":   original_summary,
        "edited_summary":     edited_summary,
        "summary_was_edited": original_summary != edited_summary,
    }
    assertions_from_visit(record)
    return record


def visit_key(v: dict) -> Tuple[str, str]:
    return (str(v.get("patient_id", "")), str(v.get("visit_id", "")))


def upsert_visit(db: List[dict], visit: dict) -> Tuple[List[dict], str]:
    """Replace the visit with the same (patient_id, visit_id); else append. Returns (db, "inserted" | "updated")."""
    key = visit_key(visit)
    if key[0] == "" or key[1] == "":
        raise UnreadableVisit("cannot upsert a visit with no patient_id/visit_id")

    for other in db:
        if visit_key(other) == key:
            continue
        if (str(other.get("patient_id", "")) == key[0]
                and other.get("visit_date") == visit["visit_date"]):
            raise UnreadableVisit(
                f"patient {key[0]} already has visit "
                f"{other.get('visit_id')!r} dated {visit['visit_date']}. "
                f"Two visits cannot share a date — the interval would be zero. "
                f"To correct that visit, save it under its own visit_id."
            )

    for i, other in enumerate(db):
        if visit_key(other) == key:
            db[i] = visit
            return db, "updated"
    db.append(visit)
    return db, "inserted"


def visits_for_patient(db: Sequence[dict], patient_id: str) -> List[dict]:
    """Every stored visit for a patient, oldest first.  Legacy records included — the caller decides whether to report them or read them."""
    pid = str(patient_id).strip()
    hits = [v for v in db if str(v.get("patient_id", "")).strip() == pid]
    return sorted(hits, key=lambda v: (str(v.get("visit_date") or ""),
                                       str(v.get("visit_id") or "")))


def readable_visits_for_patient(db: Sequence[dict], patient_id: str
                                ) -> Tuple[List[dict], List[Tuple[dict, str]]]:
    """(readable, [(record, why_not)]) — never silently hides an unusable record."""
    ok, bad = [], []
    for v in visits_for_patient(db, patient_id):
        readable, why = is_readable(v)
        (ok if readable else bad).append(v if readable else (v, why))
    return ok, bad


def load_db(path: str) -> List[dict]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        content = f.read().strip()
    if not content:
        return []
    data = json.loads(content)
    if not isinstance(data, list):
        raise UnreadableVisit(f"{path} is not a list of visit records")
    return data


def save_db(path: str, db: Sequence[dict]) -> None:
    """Write via a temp file + atomic rename: a crash mid-write must not leave a truncated JSON array where the annotation history used to be."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(list(db), f, indent=4)
    os.replace(tmp, path)
