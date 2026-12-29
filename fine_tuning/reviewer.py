"""The simulated reviewer: rebuilds a change list against the reference checklist of the patient.

An entry is matched to a reference change by its quotes (a quote overlaps a quoted mention of the change) or else by
its name (a shared content word). A matched entry takes the label of the change; an unmatched entry is deleted; a
reference change without an entry is added with the first context of each visit.
"""
import re

from matching import content_words, jaccard, reference_vocabulary, words
from reference import first_context, first_words, target_entry


def normalized_with_positions(text):
    """The text in lower case with white space runs as one space, and the original position of each character."""
    characters, positions = [], []
    previous_was_space = False
    for position, character in enumerate(text):
        if character.isspace():
            if previous_was_space:
                continue
            characters.append(" ")
            positions.append(position)
            previous_was_space = True
        else:
            lower = character.lower()
            characters.append(lower if len(lower) == 1 else character)
            positions.append(position)
            previous_was_space = False
    return "".join(characters), positions


def quote_spans(quote, visit, text, normalized):
    """Every place of a quote in the note text: exact matches first, else matches after normalization."""
    if not quote or not isinstance(quote, str) or not quote.strip():
        return []
    spans = []
    found = text.find(quote)
    while found >= 0:
        spans.append((visit, found, found + len(quote)))
        found = text.find(quote, found + 1)
    if spans:
        return spans
    normalized_text, positions = normalized
    normalized_quote = " ".join(quote.lower().split())
    if not normalized_quote:
        return []
    found = normalized_text.find(normalized_quote)
    while found >= 0:
        spans.append((visit, positions[found], positions[found + len(normalized_quote) - 1] + 1))
        found = normalized_text.find(normalized_quote, found + 1)
    return spans


def overlaps(first_spans, second_spans):
    return sum(a[0] == b[0] and a[1] < b[2] and b[1] < a[2] for a in first_spans for b in second_spans)


def name_parts(concept):
    """The parts of a joined concept such as 'hypertension and diabetes' that have a content word."""
    parts = [part.strip() for part in re.split(r" and | / |/|, ", concept.lower())]
    return [part for part in parts if part and content_words(part)]


class Reviewer:
    def __init__(self, reference, note_texts):
        """reference: the changes of load_reference; note_texts: {"V1": text, "V2": text}."""
        self.reference = reference
        self.texts = note_texts
        self.normalized = {visit: normalized_with_positions(text) for visit, text in note_texts.items()}
        self.vocabularies = [reference_vocabulary(change) for change in reference]
        self.parts = [name_parts(change["concept"]) for change in reference]
        self.capacity = [len(parts) if len(parts) >= 2 else 1 for parts in self.parts]

    def entry_spans(self, entry):
        spans = []
        for visit, field in (("V1", "visit1_quote"), ("V2", "visit2_quote")):
            spans += quote_spans(entry.get(field, ""), visit, self.texts[visit], self.normalized[visit])
        return spans

    def candidate_pairs(self, entries):
        """Pairs allowed by the quote rule and by the name rule, in the order in which they are tried."""
        spans = [self.entry_spans(entry) for entry in entries]
        by_quote, by_name = [], []
        for change_index, change in enumerate(self.reference):
            change_words = words(change["concept"])
            for entry_index, entry in enumerate(entries):
                concept = entry.get("concept", "")
                shared = len(content_words(concept) & self.vocabularies[change_index])
                similarity = jaccard(words(concept), change_words)
                overlap = overlaps(spans[entry_index], change["spans"])
                same_label = entry.get("label") == change["label"]
                if overlap > 0:
                    by_quote.append((-shared, -similarity, -same_label, -overlap, change_index, entry_index))
                if shared > 0:
                    by_name.append((-shared, -similarity, -same_label, change_index, entry_index))
        return sorted(by_quote), sorted(by_name)

    def match(self, entries):
        """{entry index: (change index, rule)}. A joined concept can take one entry for each of its parts."""
        by_quote, by_name = self.candidate_pairs(entries)
        matches = {}
        taken = [0] * len(self.reference)
        used_parts = [set() for _ in self.reference]

        def take(change_index, entry_index, rule):
            if entry_index in matches or taken[change_index] >= self.capacity[change_index]:
                return
            part = None
            if self.capacity[change_index] > 1:
                entry_words = content_words(entries[entry_index].get("concept", ""))
                overlap_by_part = [len(entry_words & content_words(p)) for p in self.parts[change_index]]
                if taken[change_index] >= 1:
                    free = [(overlap_by_part[j], j) for j in range(len(self.parts[change_index]))
                            if j not in used_parts[change_index] and overlap_by_part[j] > 0]
                    if not free:
                        return
                    part = max(free, key=lambda pair: (pair[0], -pair[1]))[1]
                elif max(overlap_by_part) > 0:
                    part = overlap_by_part.index(max(overlap_by_part))
            matches[entry_index] = (change_index, rule)
            taken[change_index] += 1
            if part is not None:
                used_parts[change_index].add(part)

        for pair in by_quote:
            take(pair[-2], pair[-1], "quote")
        for pair in by_name:
            take(pair[-2], pair[-1], "name")
        return matches

    def review(self, entries):
        """The corrected list and one decision per entry and per added change."""
        matches = self.match(entries)
        corrected, decisions = [], []
        for entry_index, entry in enumerate(entries):
            if entry_index not in matches:
                decisions.append({"action": "DELETE", "entry": entry_index})
                continue
            change_index, rule = matches[entry_index]
            change = self.reference[change_index]
            concept = entry.get("concept", "")
            renamed = (rule == "quote" and not (content_words(concept) & self.vocabularies[change_index])
                       and concept != change["concept"])
            new_entry = {"concept": change["concept"] if renamed else concept, "label": change["label"]}
            for visit, field in (("V1", "visit1_quote"), ("V2", "visit2_quote")):
                quote = entry.get(field, "") or ""
                if quote_spans(quote, visit, self.texts[visit], self.normalized[visit]):
                    new_entry[field] = first_words(quote)
                else:
                    new_entry[field] = first_words(first_context(change, visit))
            corrected.append(new_entry)
            action = "KEEP" if entry.get("label") == change["label"] else "RELABEL"
            decisions.append({"action": action, "entry": entry_index, "change": change["id"], "rule": rule,
                              "renamed": renamed})
        matched = {change_index for change_index, _ in matches.values()}
        for change_index, change in enumerate(self.reference):
            if change_index not in matched:
                corrected.append(target_entry(change))
                decisions.append({"action": "ADD", "change": change["id"]})
        return corrected, decisions
