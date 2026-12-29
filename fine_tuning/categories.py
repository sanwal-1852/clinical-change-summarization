"""Categories of the patient history: medication, surgery and procedures, cardiology, and other.

The rules are applied in this order. A change is a medication when its label is a medication label or its checklist
item is a medication. It belongs to surgery and procedures when its item is a procedure or the UMLS gives its name a
procedure type. It belongs to cardiology when its name contains a term of a fixed list. Every other change is other.
Entries of a system have no checklist item; for them a UMLS drug type also counts as a medication.
"""
import re

from change_list import MEDICATION_LABELS

PROCEDURE_TYPES = {"T060", "T061", "T058"}
DRUG_TYPES = {"T121", "T200", "T195"}
CARDIOLOGY_PARTS = ("cardi", "myocard", "ventric", "valv", "arrhythm")
CARDIOLOGY_WORDS = {"heart", "coronary", "atrial", "atrium", "aortic", "mitral", "tricuspid", "angina", "fibrillation",
                    "flutter", "chf", "cad", "mi", "nstemi", "stemi", "afib", "a-fib", "af", "hypertension", "htn",
                    "ef", "troponin", "pacemaker", "icd", "cabg", "pci", "stent", "bnp"}
CARDIOLOGY_PHRASES = ("ejection fraction",)


class SemanticTypes:
    """UMLS semantic types of a name, looked up with a local QuickUMLS index."""

    def __init__(self, index_path):
        from quickumls import QuickUMLS
        self.matcher = QuickUMLS(str(index_path), threshold=0.85, similarity_name="jaccard", window=5)
        self.cache = {}

    def __call__(self, name):
        key = str(name).strip().lower()
        if key not in self.cache:
            types = set()
            if key:
                for group in self.matcher.match(key, best_match=True, ignore_syntax=True):
                    for candidate in group:
                        types |= set(candidate["semtypes"])
            self.cache[key] = types
        return self.cache[key]


def is_cardiology(name):
    text = str(name).lower()
    if any(phrase in text for phrase in CARDIOLOGY_PHRASES) or any(part in text for part in CARDIOLOGY_PARTS):
        return True
    return bool(set(re.findall(r"[a-z][a-z\-]*", text)) & CARDIOLOGY_WORDS)


def category(label, item_kind, name, semantic_types):
    """The category of a reference change (item_kind given) or of a system entry (item_kind None)."""
    if label in MEDICATION_LABELS or item_kind == "medication":
        return "medication"
    types = semantic_types(name)
    if item_kind is None and types & DRUG_TYPES:
        return "medication"
    if item_kind == "procedure" or types & PROCEDURE_TYPES:
        return "surgery"
    if is_cardiology(name):
        return "cardiology"
    return "other"
