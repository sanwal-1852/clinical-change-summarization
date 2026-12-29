"""The extended configuration of the comparison of two visits.

The base comparison of transitions.py runs after the mentions of both visits are grouped by identity across names.
Three extensions then correct labels: the direction of a value from its flag, the medication changes from the two
discharge medication lists, and stated stability.
"""
import copy
import re
from collections import defaultdict

import medication_lists
import stated_stability
import value_direction
import visit_store
from clinical_lexicon import SECTION_CANONICAL
from identity import group_mentions
from transitions import diff_visits, snapshot

ASSERTION_TEXT_FIELDS = ("assertion_id", "doc_id", "section", "subject", "subject_type", "relation", "object",
                         "object_type", "surface_form", "polarity", "experiencer", "temporality", "course",
                         "sentence", "cui", "source")


class _Row:
    pass


def assertion_object(row):
    """An object with the attributes of an Assertion, filled from a stored assertion row."""
    item = _Row()
    for name, value in row.items():
        setattr(item, name, value)
    for name in ASSERTION_TEXT_FIELDS:
        if not hasattr(item, name):
            setattr(item, name, "")
    for name in ("char_start", "char_end"):
        if not hasattr(item, name):
            setattr(item, name, -1)
    if not hasattr(item, "qualifiers"):
        item.qualifiers = {}
    for name in ("match_similarity", "match_coverage"):
        if not hasattr(item, name):
            setattr(item, name, 0.0)
    if not hasattr(item, "match_exact"):
        item.match_exact = False
    return item


def canonical_section(raw):
    key = re.sub(r"\s+", " ", raw).strip().lower().rstrip(":")
    return SECTION_CANONICAL.get(key, raw.strip().upper())


def compare_two_visits(visits, patient_id, index):
    """The changes of one patient with all extensions.

    visits: {"V1": {"assertions": [rows], "visit_date": str, "sections": {name: text}}, "V2": {...}}, where the rows are
    the stored assertions of the rule-based system. Returns the changes as dicts and the assertion rows of each visit.
    """
    rows = {visit: copy.deepcopy(visits[visit]["assertions"]) for visit in ("V1", "V2")}
    every_mention = rows["V1"] + rows["V2"]
    groups = group_mentions(every_mention, index)
    names_of_group = defaultdict(set)
    for position, mention in enumerate(every_mention):
        mention["cui"] = f"SYNTHID{groups[position]:04d}"
        names_of_group[mention["cui"]].update(name for name in (mention.get("object"), mention.get("surface_form"))
                                              if name)
    snapshots = []
    for visit in ("V1", "V2"):
        assertions = [visit_store.assertion_from_triple(
            visit_store.triple_from_assertion(assertion_object(row), "accepted")) for row in rows[visit]]
        snapshots.append(snapshot(assertions, visit, visits[visit]["visit_date"]))
    changes = [change.to_dict() for change in diff_visits(*snapshots, patient_id=patient_id)]
    changes, _ = value_direction.apply(changes, visits["V1"]["sections"], visits["V2"]["sections"], enabled=True,
                                       names_of=lambda change: names_of_group.get(change.get("cui") or "", set()))
    changes, _ = medication_lists.apply(changes, rows, canonical_section, enabled=True)
    changes, _ = stated_stability.apply(changes, rows, enabled=True)
    return changes, rows
