"""Identity across names: whether two mentions of two visits name the same concept.

Two mentions of the same experiencer and of compatible types are the same concept when their names are equal after
canonicalization, when they share a UMLS concept, when one is listed as the trade name of the other, or when one is
the acronym of the other. The UMLS look-ups use a small index built by build_umls_index.py.
"""
import json
import re
from pathlib import Path

from clinical_extractor import canonicalize

FUNCTION_WORDS = {"of", "to", "the", "and", "in", "on", "a", "an", "for", "with"}
LOOSE_TYPES = {"ENTITY", "", None}


class UmlsIndex:
    """Strings to UMLS concepts, and the trade-name links between concepts."""

    def __init__(self, path):
        data = json.loads(Path(path).read_text())
        self.concepts_of_string = data["str2cui"]
        self.trade_name_links = data["bridge"]

    def candidates(self, mention):
        """Every UMLS concept that the mention could be."""
        found = set()
        own = (mention.get("cui") or "").strip()
        if own:
            found.add(own)
        for field in ("object", "surface_form"):
            found.update(self.concepts_of_string.get(normalize(mention.get(field, "")), []))
        return found

    def trade_name_link(self, first, second):
        """True when a concept of one side is listed as a trade name of a concept of the other side."""
        for concept in first:
            if set(self.trade_name_links.get(concept, [])) & second:
                return True
        for concept in second:
            if set(self.trade_name_links.get(concept, [])) & first:
                return True
        return False


def normalize(text):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())).strip()


def words(text):
    return [word for word in normalize(text).split() if word not in FUNCTION_WORDS]


def mostly_vowels(token):
    return sum(character in "aeiou" for character in token) > len(token) / 3


def initial_forms(word_list):
    """Initials of every run of two or more words; a short word without many vowels can stand for itself."""
    forms = set()
    for start in range(len(word_list)):
        for end in range(start + 2, len(word_list) + 1):
            run = word_list[start:end]
            forms.add("".join(word[0] for word in run))
            forms.add("".join(word if len(word) <= 3 and not mostly_vowels(word) else word[0] for word in run))
    return forms


def is_acronym(short, long):
    """True when short is the initials of long or of a run of words inside it."""
    letters = re.sub(r"[^a-z0-9]", "", (short or "").lower())
    long_words = words(long)
    if len(letters) < 2 or len(long_words) < 2:
        return False
    if long_words[0][:1].isdigit() or re.match(r"^[\d.]", long.strip()):
        return False
    forms = initial_forms(long_words)
    if letters in forms:
        return True
    if len(letters) > 3 and short[:1].islower() and short[1:2].isupper() and letters[1:] in forms:
        return True
    return False


def looks_like_abbreviation(mention):
    text = (mention.get("surface_form") or mention.get("object") or "").strip()
    core = re.sub(r"[^A-Za-z0-9]", "", text)
    return 2 <= len(core) <= 5 and core.upper() == core


def types_compatible(first, second):
    """Types must agree, unless a type is loose or one side is a bare abbreviation."""
    type1 = (first.get("object_type") or "").upper()
    type2 = (second.get("object_type") or "").upper()
    if type1 == type2 or type1 in LOOSE_TYPES or type2 in LOOSE_TYPES:
        return True
    return looks_like_abbreviation(first) or looks_like_abbreviation(second)


def same_concept(first, second, index):
    """The identity decision for two mentions (dicts with object, surface_form, object_type, experiencer, cui)."""
    if (first.get("experiencer") or "patient") != (second.get("experiencer") or "patient"):
        return False
    if not types_compatible(first, second):
        return False
    name1 = first.get("object") or first.get("surface_form") or ""
    name2 = second.get("object") or second.get("surface_form") or ""
    if canonicalize(name1) == canonicalize(name2):
        return True
    concepts1, concepts2 = index.candidates(first), index.candidates(second)
    if concepts1 & concepts2 or index.trade_name_link(concepts1, concepts2):
        return True
    for short, long, other_surface in ((name1, name2, second.get("surface_form", "")),
                                       (name2, name1, first.get("surface_form", ""))):
        if is_acronym(short, long) or is_acronym(short, other_surface):
            return True
    return False


def group_mentions(mentions, index):
    """{mention position: group number}: mentions joined by same_concept, directly or through other mentions."""
    parent = list(range(len(mentions)))

    def root(position):
        while parent[position] != position:
            parent[position] = parent[parent[position]]
            position = parent[position]
        return position

    for i in range(len(mentions)):
        for j in range(i + 1, len(mentions)):
            if root(i) != root(j) and same_concept(mentions[i], mentions[j], index):
                parent[root(j)] = root(i)
    return {position: root(position) for position in range(len(mentions))}
