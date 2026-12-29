"""Matching the entries of a change list with the changes of a reference by the words of their names."""
import re

FUNCTION_WORDS = {"of", "and", "the", "a", "an", "with", "to", "in", "on", "for", "at", "by",
                  "dose", "doses", "status", "s", "p"}
GENERAL_WORDS = {"medication", "medications", "drug", "drugs", "diagnosis", "diagnoses", "problem", "problems",
                 "procedure", "procedures", "status", "condition", "conditions", "finding", "findings",
                 "change", "changes", "treatment", "treatments", "regimen", "regimens", "therapy", "therapies",
                 "history", "exam", "exams", "examination", "examinations", "physical", "neurological",
                 "discharge", "lab", "labs", "result", "results", "test", "tests", "level", "levels",
                 "function", "management", "event", "events"}


def words(text):
    """The lower-case words of a text without function words."""
    return {word for word in re.findall(r"[a-z0-9]+", str(text).lower()) if word not in FUNCTION_WORDS}


def content_words(text):
    """The words of a text without function words and general clinical words such as 'medication'."""
    return words(text) - GENERAL_WORDS


def jaccard(first, second):
    union = first | second
    return len(first & second) / len(union) if union else 0.0


def reference_vocabulary(change):
    """The content words of a reference change: its concept and every quoted mention."""
    vocabulary = content_words(change["concept"])
    for mention in change["mentions"]:
        vocabulary |= content_words(mention[2])
    return vocabulary


def match_names(reference, names):
    """One-to-one links {reference index: name index}.

    A name can be linked to a reference change when they share a content word. Pairs with more shared words come
    first, then pairs with a higher Jaccard similarity of their words; ties keep the order of the reference and of
    the list.
    """
    vocabularies = [reference_vocabulary(change) for change in reference]
    candidates = []
    for change_index, change in enumerate(reference):
        change_words = words(change["concept"])
        for name_index, name in enumerate(names):
            shared = content_words(name) & vocabularies[change_index]
            if shared:
                candidates.append((-len(shared), -jaccard(change_words, words(name)), change_index, name_index))
    links = {}
    used_names = set()
    for _, _, change_index, name_index in sorted(candidates):
        if change_index in links or name_index in used_names:
            continue
        links[change_index] = name_index
        used_names.add(name_index)
    return links
