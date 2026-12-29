"""Reference checklists: the changes of one patient with their kind and the places where the notes mention them."""
import json
import re
from collections import Counter
from pathlib import Path

from change_list import note_to_text



def read_note(path):
    """The two visits of a note.json file: {"V1": sections, "V2": sections}."""
    records = json.loads(Path(path).read_text())
    visits = {visit["visit_id"]: visit["sections"] for visit in records[0]["visits"]}
    return {"V1": visits["V1"], "V2": visits["V2"]}


def section_starts(sections):
    """For each section, the position in note_to_text(sections) where its body begins."""
    text = note_to_text(sections)
    starts = {}
    search_from = 0
    for name, body in sections.items():
        found = text.find(f"{name}:\n{body}", search_from)
        if found < 0:
            continue
        starts[name] = found + len(name) + 2
        search_from = found
    return starts


def mention_span(visit, occurrence, sections, starts):
    """(visit, start, end) of one quoted mention in the note text, or None when it cannot be placed."""
    try:
        body = sections[occurrence["section"]]
        inside = body.index(occurrence["context"]) + occurrence["context"].index(occurrence["mention"])
        begin = starts[occurrence["section"]] + inside
    except (KeyError, ValueError):
        return None
    return (visit, begin, begin + len(occurrence["mention"]))


def item_kinds(checklist):
    """The kinds of the checklist items, keyed by each place where an item is mentioned."""
    kinds = {}
    for visit in ("V1", "V2"):
        for item in checklist[visit]["major_items"]:
            for occurrence in item.get("occurrences", []):
                key = (visit, occurrence["section"], occurrence["mention"], occurrence["context"])
                kinds.setdefault(key, []).append(item.get("kind", "unknown"))
    return kinds


def load_reference(checklist_path, note_path, excluded_ids=()):
    """The reference changes of one patient.

    Each change has its id, concept, label, the quoted mentions of both visits, their positions in the note text,
    and the kind of the checklist items that are mentioned at the same places ("unknown" when there is none).
    """
    checklist = json.loads(Path(checklist_path).read_text())
    note = read_note(note_path)
    starts = {visit: section_starts(note[visit]) for visit in ("V1", "V2")}
    kinds_at = item_kinds(checklist)
    changes = []
    for change in checklist["changes"]:
        if change["id"] in excluded_ids:
            continue
        mentions, spans = [], []
        for visit in ("V1", "V2"):
            for occurrence in change["occurrences"][visit]:
                mentions.append((visit, occurrence["section"], occurrence["mention"], occurrence["context"]))
                span = mention_span(visit, occurrence, note[visit], starts[visit])
                if span:
                    spans.append(span)
        kinds = Counter(kind for mention in mentions for kind in kinds_at.get(mention, []))
        changes.append({
            "id": change["id"],
            "concept": change["concept"],
            "label": change["label"],
            "mentions": mentions,
            "spans": spans,
            "kind": kinds.most_common(1)[0][0] if kinds else "unknown",
        })
    return changes


def first_context(change, visit):
    """The context of the first mention of a change in one visit, or an empty string."""
    for mention in change["mentions"]:
        if mention[0] == visit:
            return mention[3]
    return ""


def first_words(text, limit=20):
    """The text up to the end of its limit-th word."""
    if not text:
        return ""
    words = list(re.finditer(r"\S+", text))
    if len(words) > limit:
        return text[:words[limit - 1].end()]
    return text


def target_entry(change):
    """A reference change as a change-list entry, quoted with the first context of each visit."""
    return {"concept": change["concept"], "label": change["label"],
            "visit1_quote": first_words(first_context(change, "V1")),
            "visit2_quote": first_words(first_context(change, "V2"))}
