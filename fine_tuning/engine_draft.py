"""The engine draft: the change list of the rule-based system, used as a draft by the engine checker.

The rule-based system writes change sentences for the discharge diagnoses and medications (record.change_sentences
of the augmented summary) and, in this study, also for laboratory values, procedures and test findings. Each item of
a sentence becomes one entry of the draft, with the stored evidence as its quotes. A quote is kept only when it is
found in its note, and it is cut to at most twenty words.

The folders augmented_summary/ and rule_based/ must be on the Python path, and each patient must be registered with
augment.prepare_patient first.
"""
import re

import finding_changes
import lab_changes
import procedure_changes
import record
import semtypes
from change_list import LABELS, note_to_text

MAX_QUOTE_WORDS = 20
VISITS = ("V1", "V2")
LIST_LABELS = {"dx_second_not_first": "new_onset", "dx_both_lists": "persisted", "med_added": "started",
               "med_removed": "stopped", "med_dose": "dose_changed"}


def prepare_group(notes, assertions, transitions, mrsty):
    """What the lab, procedure and finding rules share across a group of patients.

    notes: {pid: {visit: sections}}; assertions: {pid: {visit: rows}}; transitions: {pid: rows of the comparison}.
    The resolver needs the QuickUMLS index and the GLiNER model of the rule-based system.
    """
    concept_map = lab_changes.build_concept_map(
        [row for pid in assertions for visit in VISITS for row in assertions[pid][visit]])
    analyte_keys = set()
    for pid in notes:
        for visit, sections in notes[pid].items():
            for value in lab_changes.read_values(visit, sections, None):
                if value["kind"] == "row":
                    analyte_keys.add(lab_changes.name_key(value["name"]))
    concepts = {row["cui"].strip() for pid in transitions for row in transitions[pid] if row.get("cui")}
    return {"resolver": lab_changes.Resolver(concept_map), "analyte_keys": analyte_keys,
            "semantic_types": semtypes.load(concepts, mrsty)}


def change_sentences(pid, notes, assertions, transitions, group):
    """All change sentences of one patient: diagnoses and medications, then labs, procedures and findings."""
    sentences = [dict(sentence) for sentence in record.change_sentences(pid)]
    lab, _ = lab_changes.lab_change_sentences_v21(
        notes, assertions, group["resolver"], group["analyte_keys"], use_r=True, use_p=True,
        max_names=record.MAX_NAMES, f22=True)
    sentences += lab
    names, clusters = procedure_changes.written_names(sentences, ("dx_", "med_"))
    procedures, _ = procedure_changes.procedure_sentences(
        notes, assertions, transitions, record, True, names, clusters, record.MAX_NAMES,
        sty=group["semantic_types"])
    sentences += procedures
    names, clusters = procedure_changes.written_names(sentences, ("dx_", "lab_", "proc_"))
    findings, _ = finding_changes.finding_sentences(
        notes, assertions, transitions, record, True, names, clusters, record.MAX_NAMES,
        sty=group["semantic_types"])
    return sentences + findings


def sentence_entries(sentence):
    """(concept, label, visit-1 evidence, visit-2 evidence) for each item of a change sentence."""
    kind = sentence["kind"]
    evidence = sentence["evidence"]
    label = LIST_LABELS.get(kind) or sentence.get("label")
    if kind == "med_dose":
        first, second = evidence["v1"], evidence["v2"]
        name = second.get("name") or first.get("name") or (sentence["items"][0] if sentence["items"] else "")
        return [(name, label, first.get("entry") or "", second.get("entry") or "")]
    entries = []
    for item in evidence["entries"]:
        if kind in ("dx_second_not_first", "med_added"):
            entries.append((item["name"], label, "", item.get("entry") or ""))
        elif kind == "dx_both_lists":
            entries.append((item["name"], label, item.get("v1_match") or "", item.get("entry") or ""))
        elif kind == "med_removed":
            entries.append((item["name"], label, item.get("entry") or "", ""))
        elif kind.startswith("lab_"):
            first = ((item.get("v1") or {}).get("tokens") or [""])[0]
            second = ((item.get("v2") or {}).get("tokens") or [""])[0]
            entries.append((item["name"], item.get("label") or sentence.get("label"), first, second))
        elif kind.startswith("proc_") or kind.startswith("find_"):
            first = (item.get("V1") or {}).get("sentence") or ""
            second = (item.get("V2") or {}).get("sentence") or ""
            entries.append((item["name"], item.get("label") or sentence.get("label"), first, second))
        else:
            raise ValueError(f"unknown kind of change sentence: {kind}")
    return entries


def find_in_note(quote, text):
    """The quote as it stands in the note: an exact match, or else a match after lower case and joined spaces."""
    if not quote or not quote.strip():
        return ""
    if quote in text:
        return quote
    positions = []
    normalized = []
    for index, character in enumerate(text):
        if character.isspace():
            if normalized and normalized[-1] == " ":
                continue
            normalized.append(" ")
        else:
            lower = character.lower()
            normalized.append(lower if len(lower) == 1 else character)
        positions.append(index)
    wanted = re.sub(r"\s+", " ", quote).strip().lower()
    start = "".join(normalized).find(wanted) if wanted else -1
    if start < 0:
        return ""
    return text[positions[start]:positions[start + len(wanted) - 1] + 1]


def first_words(quote, limit=MAX_QUOTE_WORDS):
    words = list(re.finditer(r"\S+", quote))
    return quote if len(words) <= limit else quote[:words[limit - 1].end()]


def clean_concept(name):
    """The name without spaces, stray punctuation or unmatched brackets at either end."""
    name = (name or "").strip()
    pairs = {"(": ")", "[": "]", "{": "}"}
    closers = {close: open_ for open_, close in pairs.items()}
    stray = set(".,;:!?*_\"'`-/\\|<>=+~")
    while True:
        trimmed = name
        if trimmed and trimmed[0] in stray:
            trimmed = trimmed[1:].strip()
        if trimmed and trimmed[-1] in stray:
            trimmed = trimmed[:-1].strip()
        if trimmed and trimmed[0] in pairs and pairs[trimmed[0]] not in trimmed:
            trimmed = trimmed[1:].strip()
        if trimmed and trimmed[-1] in closers and closers[trimmed[-1]] not in trimmed:
            trimmed = trimmed[:-1].strip()
        if trimmed == name:
            return name
        name = trimmed


def engine_draft(sentences, notes):
    """The draft entries of one patient, in the order of the sentences."""
    texts = {visit: note_to_text(notes[visit]) for visit in VISITS}
    entries = []
    for sentence in sentences:
        for concept, label, first, second in sentence_entries(sentence):
            if label not in LABELS:
                raise ValueError(f"label {label!r} is not one of the sixteen labels")
            quotes = []
            for visit, quote in (("V1", first), ("V2", second)):
                found = find_in_note(quote, texts[visit])
                quotes.append(first_words(found) if found else "")
            entries.append({"concept": clean_concept(concept), "label": label,
                            "visit1_quote": quotes[0], "visit2_quote": quotes[1]})
    return entries
