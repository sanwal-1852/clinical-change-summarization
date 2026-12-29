"""Rule-based extraction of clinical assertions from one discharge note: sections, sentences, mentions, the four context axes (polarity, experiencer, temporality, course), qualifiers and links. Every assertion keeps the sentence it comes from."""

from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

warnings.filterwarnings("ignore")

import spacy
from spacy.language import Language
from spacy.tokens import Span, Token
from spacy.util import filter_spans

import medspacy
from medspacy.context import ConTextRule

from clinical_lexicon import (
    CONCEPT_CANONICAL, CONTEXT_AXIS_MAP, CONTEXT_TERMINATORS, COURSE_TRIGGERS,
    COMPARATIVE_DIRECTION, DURATION_UNIT_CODE, EVIDENCE_RELATIONS,
    EXTRA_CONTEXT_RULES,
    GENERIC_BLOCKLIST, LINK_HEDGE_CUES, LINK_NEGATION_CUES,
    LINK_PHRASE_TRIGGERS, LINK_PASSIVE_TRIGGERS, LINK_REVERSIBLE,
    DOSE_UNITS, DOSING_NOTATION, ROUTE_TOKENS, is_dispensing_scaffold,
    EPISTEMIC_ADJ, EPISTEMIC_MODALS, EVIDENTIAL_VERBS,
    MEDICATION_CONTEXT_VERBS, MEDICATION_SECTION_MARKERS,
    ALLERGY_SECTION_MARKERS, ALLERGEN_SOURCE_TYPES,
    MISTYPABLE_BY_ORDER, MISTYPABLE_BY_SECTION,
    LINK_TYPE_CONSTRAINTS, NEGATED_EVIDENCE_RELATION, NUMBER_WORDS, ORDER_VERBS,
    QUALIFIER_PATTERNS, RULE_OUT_LEMMAS, SECTION_CANONICAL, SECTION_EXPERIENCER,
    SECTION_TEMPORALITY, SITE_TERMS, SKIP_SECTIONS,
    SUPPRESS_ON_NEGATED_OBJECT, TARGET_RULE_GROUPS, TIME_AGO_PATTERN,
    TYPE_RELATION, UNIT_PATTERN,
)
from clinical_typing import ConceptTyper


def canonicalize(text: str) -> str:
    """Map a surface form onto one preferred concept name."""
    key = re.sub(r"[\(\)]", "", text).strip().lower()
    key = re.sub(r"\s+", " ", key)
    return CONCEPT_CANONICAL.get(key, key)


_MEASUREMENT_TAIL = re.compile(
    r"""\s+
        (?:of\s+|at\s+|[<>=~]\s*)?                       # connector / comparator
        (?P<value>\d+(?:[.,]\d+)?                        # a number …
                  (?:\s*[/:xX–-]\s*\d+(?:[.,]\d+)?)*)  # … fraction/ratio/range
        \+?                                              # trailing '+'  (ketones 4+)
        (?:\s+(?P<unit>%|[A-Za-zµ][A-Za-z0-9µ/%.\-]*))?   # optional unit
        \s*[.,;:]?\s*$""",
    re.IGNORECASE | re.VERBOSE)


def strip_measurement(text: str, compact: bool = False) -> Tuple[str, str, str]:
    """('Bicarbonate 21 mEq/L') -> ('Bicarbonate', '21', 'mEq/L')."""
    m = _MEASUREMENT_TAIL.search(text)
    if m:
        core = text[:m.start()].strip()
        if re.search(r"[A-Za-z]", core):
            unit = (m.group("unit") or "").strip().rstrip(".")
            return core, m.group("value").strip(), unit
    if compact:
        cm = _COMPACT_TAIL.search(text)
        if cm:
            core = text[:cm.start()].strip()
            if re.search(r"[A-Za-z]", core):
                return core, cm.group().strip("-*#+ "), ""
    return text, "", ""


_MEASUREMENT_SECTIONS: Dict[str, str] = {
    "LABORATORY RESULTS":   "LAB",
    "VITAL SIGNS":          "VITAL_SIGN",
    "PHYSICAL EXAMINATION": "VITAL_SIGN",
}

_MEAS_STOPNAMES = frozenset({
    "day", "days", "phase", "grade", "stage", "week", "weeks", "cycle", "level",
    "item", "step", "visit", "age", "year", "years", "number", "no", "type",
    "point", "line", "room", "bed", "gcs",
})

_MEAS_SEGMENT = re.compile(r"[,;\n]|\.(?=\s|$)")
_MEAS_ITEM = re.compile(
    r"""^\s*
        (?P<name>[A-Za-z][A-Za-z0-9-]*(?:\s+[A-Za-z][A-Za-z0-9-]*){0,2}?)
        \s*[:=]?\s*(?:(?:of|was|is|at|were|reads?)\s+)?
        (?P<val>[<>]?\s*(?:minus\s+|negative\s+)?-?\d+(?:\.\d+)?
                (?:\s*/\s*\d+(?:\.\d+)?)?)\+?
        (?P<unit>\s*%|\s+[A-Za-z][A-Za-z]*(?:/[A-Za-z0-9µ%]+)?)?
    """,
    re.VERBOSE | re.IGNORECASE)


def measurement_spans(doc, mtype: str) -> List[Span]:
    """Emit `<name> <value> [unit]` spans for a measurement-bearing section."""
    text = doc.text
    out: List[Span] = []
    pos = 0
    for delim in list(_MEAS_SEGMENT.finditer(text)) + [None]:
        end = delim.start() if delim else len(text)
        seg = text[pos:end]
        m = _MEAS_ITEM.match(seg)
        if m and m.group("name").strip().lower() not in _MEAS_STOPNAMES:
            c0 = pos + m.start("name")
            c1 = pos + (m.end("unit") if m.group("unit") else m.end("val"))
            span = doc.char_span(c0, c1, label=mtype, alignment_mode="contract")
            if span is not None and len(span) and any(t.is_alpha for t in span):
                out.append(span)
        pos = end + 1
    return out


_COMPACT_LAB_ITEM = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?P<full>(?P<name>[A-Za-z][A-Za-z0-9]{0,9}(?:\s[A-Z][a-z]{1,3})?)"
    r"-(?:[<>]=?)?\d[\d.]*)[*#]*",
)
_COMPACT_TAIL = re.compile(r"-(?:[<>]=?)?-?\d[\d.]*[*#+]*\s*$")


def compact_lab_spans(doc, mtype: str) -> List[Span]:
    """Emit a LAB span over each "Analyte-value" token in a lab section (whole token, since "WBC-6.6" is one token and cannot be sub-carved); the value is stripped from the NAME later by strip_measurement(compact=True), so the concept is `WBC` and joins across visits.  Scaffolding ("day-2") is rejected."""
    out: List[Span] = []
    for m in _COMPACT_LAB_ITEM.finditer(doc.text):
        if m.group("name").strip().lower() in _MEAS_STOPNAMES:
            continue
        span = doc.char_span(m.start("full"), m.end("full"),
                             label=mtype, alignment_mode="contract")
        if span is not None and len(span) and any(c.isalpha() for c in span.text):
            out.append(span)
    return out


_FINDING_SECTIONS = frozenset({
    "PHYSICAL EXAMINATION", "IMAGING", "IMAGING STUDIES",
})
_FINDING_STOP = frozenset({
    "patient", "man", "woman", "lady", "gentleman", "today", "day", "year",
    "mr", "mrs", "ms", "dr", "sir",
})


def finding_spans(doc, occupied: set) -> List[Span]:
    """Constructional grammar for telegraphic descriptive findings the NER misses."""
    out: List[Span] = []
    n = len(doc)
    for i in range(n - 1):
        a, b = doc[i], doc[i + 1]
        if a.i in occupied or b.i in occupied:
            continue
        if a.is_punct or b.is_punct or a.like_num or b.like_num:
            continue
        if a.lower_ in _FINDING_STOP or b.lower_ in _FINDING_STOP:
            continue
        adv_state = a.pos_ == "ADV" and b.pos_ in ("ADJ", "VERB")
        pred_exam = a.pos_ == "NOUN" and b.pos_ == "ADJ" and not b.is_stop
        if adv_state or pred_exam:
            out.append(Span(doc, i, i + 2, label="FINDING"))
    return out


_MED_LIST_HEADING = re.compile(r"\b(?:MEDICATIONS?|MEDS)\b")

_RX_ENTRY = re.compile(r"(?m)^\s*\d{1,2}\s*[.)]\s+")
_RX_STRENGTH = re.compile(
    r"\b\d+(?:,\d{3})*(?:\.\d+)?(?:\s*\(\s*\d+(?:\.\d+)?\s*\))?"
    r"(?:\s*-\s*\d+(?:\.\d+)?)?\s*"
    r"(?:%|(?:mg|mcg|µg|ug|g|gm|ml|mL|l|L|unit|units|u|meq|mmol"
    r"|international units)\b)"
    r"(?:\s*/\s*\d*\s*(?:ml|mL|hr|h|day|kg|mcg|mg))?", re.I)
_RX_DOSE_NUMBER = re.compile(r"(?<=[\s(])\d")
_RX_SIG = re.compile(r"\bSig\s*:", re.I)
_RX_TRAILER = re.compile(r"\b(?:Disp\s*:|Refills\s*:)", re.I)
_RX_NEWLINE = re.compile(r"\n")
_RX_INDICATION = re.compile(
    r"\b(?:as needed for|p\.?r\.?n\.?\s*(?:\([^)]*\)\s*)?for)\s+", re.I)
_RX_INDICATION_END = re.compile(r"[:.;\n]")

_HEAD_TRIM_WORDS = frozenset({
    "tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps",
    "caplet", "caplets", "syrup", "solution", "soln", "suspension", "elixir",
    "concentrate", "powder", "granules", "gel", "cream", "ointment", "lotion",
    "paste", "foam", "patch", "patches", "suppository", "suppositories",
    "enema", "aerosol", "spray", "inhaler", "inhalation", "nebulizer", "neb",
    "nebulization", "injection", "syringe", "vial", "ampule", "ampoule",
    "infusion", "gtt", "gtts", "lozenge", "lozenges", "packet", "packets",
    "release", "delayed", "sustained", "extended", "immediate", "enteric",
    "coated", "chewable", "effervescent", "buffered", "controlled",
    "sig", "disp", "refill", "refills",
    "oral", "orally", "po", "iv", "intravenous", "subcutaneous", "subcut",
    "subq", "sq", "sc", "im", "intramuscular", "topical", "topically",
    "transdermal", "rectal", "rectally", "pr", "sublingual", "sl",
    "ophthalmic", "otic", "nasal", "buccal", "vaginal", "inhaled",
})


def _trim_template_tail(head: str) -> str:
    """Drop a trailing run of form/route/schedule words, keeping at least one real word.  "Insulin NPH Human Recomb Subcutaneous" -> "Insulin NPH Human Recomb"; "Multivitamin Capsule" -> "Multivitamin"; "Toprol XL" untouched."""
    words = head.split()
    end = len(words)
    while end > 1:
        w = re.sub(r"[^a-z]", "", words[end - 1].lower())
        if w and (w in _HEAD_TRIM_WORDS or DOSING_NOTATION.match(w)):
            end -= 1
        else:
            break
    return " ".join(words[:end]) if end else head


def _is_list_shaped(pieces: List[str]) -> bool:
    """Is this body actually a LIST?  The comma template, unlike the numbered one, is not self-evidencing: any medication-headed section splits on commas and newlines, so a section whose body is PROSE would be shredded into "entries" and then suppressed."""
    short = [p for p in pieces if len(p.split()) <= 6]
    return len(pieces) >= 2 and len(short) >= (2 * len(pieces) + 2) // 3


def _prescription_entries(body: str) -> List[Tuple[int, int]]:
    """(start, end) of every prescription entry, for whichever template applies; empty when neither template can be recognised, which leaves the section entirely untouched."""
    marks = [m.start() for m in _RX_ENTRY.finditer(body)]
    if len(marks) >= 2:
        ends = marks[1:] + [len(body)]
        return [(_RX_ENTRY.match(body, a).end(), b) for a, b in zip(marks, ends)]
    out, pos = [], 0
    for piece in re.split(r"[,\n]", body):
        a = body.index(piece, pos) if piece.strip() else pos
        pos = a + len(piece)
        if len(piece.strip()) >= 3:
            out.append((a, pos))
    if not _is_list_shaped([body[a:b].strip() for a, b in out]):
        return []
    return out


def prescription_zones(body: str) -> Tuple[List[Tuple[int, int]],
                                           List[Tuple[int, int]],
                                           List[Tuple[int, int]]]:
    """Read a medication-list body as the template it is."""
    heads: List[Tuple[int, int]] = []
    keep: List[Tuple[int, int]] = []
    regions = _prescription_entries(body)
    for a, b in regions:
        entry = body[a:b]
        cut = None
        for rx in (_RX_STRENGTH, _RX_DOSE_NUMBER, _RX_SIG, _RX_TRAILER,
                   _RX_NEWLINE):
            m = rx.search(entry)
            if m:
                cut = m.start() if cut is None else min(cut, m.start())
        raw = (entry[:cut] if cut is not None else entry).rstrip()
        if raw.rstrip().endswith(":"):
            continue
        lead = len(raw) - len(raw.lstrip())
        head = _trim_template_tail(raw.strip().rstrip(",;:."))
        if len(head) < 3:
            continue
        off = a + lead
        for part in re.split(r"\s+(?:and|&)\s+", head):
            i = head.find(part)
            if len(part.strip()) >= 3:
                heads.append((off + i, off + i + len(part)))
        for m in _RX_INDICATION.finditer(entry):
            stop = _RX_INDICATION_END.search(entry, m.end())
            z1 = stop.start() if stop else len(entry)
            if z1 > m.end():
                keep.append((a + m.end(), a + z1))
    return heads, keep, regions


_LOGISTICS_SECTIONS = frozenset({"DISPOSITION"})

_LOGISTICS_LABELS = (
    "provider", "phone", "date/time", "date and time", "where", "when", "with",
    "building", "campus", "best parking", "department", "address", "facility",
    "appointment", "appointments", "follow-up", "followup", "follow up",
)
_RX_LOGISTICS_FIELD = re.compile(
    r"(?<![A-Za-z0-9])(?:%s)\s*:" % "|".join(
        sorted((re.escape(w) for w in _LOGISTICS_LABELS), key=len, reverse=True)),
    re.I)


def followup_logistics_zones(body: str) -> List[Tuple[int, int]]:
    """(start, end) of every appointment/facility FIELD — label plus its value."""
    out: List[Tuple[int, int]] = []
    for m in _RX_LOGISTICS_FIELD.finditer(body):
        eol = body.find("\n", m.end())
        eol = len(body) if eol < 0 else eol
        nxt = _RX_LOGISTICS_FIELD.search(body, m.end())
        end = min(eol, nxt.start()) if nxt else eol
        if not body[m.end():eol].strip():
            nl2 = body.find("\n", eol + 1)
            end = len(body) if nl2 < 0 else nl2
        out.append((m.start(), end))
    merged: List[Tuple[int, int]] = []
    for a, b in sorted(out):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


SPACY_MODEL = "en_core_sci_lg"

_TRIMMABLE_POS = {"VERB", "AUX", "ADP", "DET", "ADV", "CCONJ", "SCONJ",
                  "PART", "PRON", "PUNCT"}

_CURATED_LABELS = frozenset(label for _, label in TARGET_RULE_GROUPS)


def _tighten_span(ent: Span) -> Optional[Tuple[int, int]]:
    """Return the (start, end) doc offsets of `ent`'s nominal core, or None if nothing nominal survives."""
    start, end = 0, len(ent)
    while start < end and ent[start].text.lower() in ORDER_VERBS:
        start += 1
    while start < end and ent[start].pos_ in _TRIMMABLE_POS:
        start += 1
    while end > start and ent[end - 1].pos_ in _TRIMMABLE_POS:
        end -= 1

    doc = ent.doc
    while end > start:
        tok = ent[end - 1]
        if tok.text.lower() in DOSE_UNITS:
            if end - 2 >= start and ent[end - 2].like_num:
                end -= 2
                continue
            break
        if tok.like_num:
            nxt = doc[ent.start + end] if ent.start + end < len(doc) else None
            if nxt is None or nxt.text.lower() not in DOSE_UNITS:
                break
            end -= 1
            continue
        break

    if start >= end:
        return None
    return ent.start + start, ent.start + end


def _medication_context(ent: Span, section: str) -> str:
    """Does the NOTE identify this span as a medication, without us knowing the drug?"""
    root = ent.root
    doc = ent.doc

    for anc in root.ancestors:
        if anc.lemma_.lower() in MEDICATION_CONTEXT_VERBS:
            return "order"
        if anc.pos_ in ("VERB", "AUX"):
            break

    for child in root.children:
        if child.i < root.i and child.lemma_.lower() in MEDICATION_CONTEXT_VERBS:
            return "order"

    prev = doc[ent.start - 1] if ent.start > 0 else None
    if prev is not None and prev.lemma_.lower() in MEDICATION_CONTEXT_VERBS:
        return "order"

    if any(m in section.upper() for m in MEDICATION_SECTION_MARKERS):
        return "section"
    return ""


@Language.component("trim_clinical_spans")
def trim_clinical_spans(doc):
    """Tighten entity spans to their nominal core, in-pipeline."""
    trimmed = []
    for ent in doc.ents:
        core = _tighten_span(ent)
        if core is None:
            if ent.label_ in _CURATED_LABELS:
                trimmed.append(ent)
            continue
        trimmed.append(Span(doc, core[0], core[1], label=ent.label_))
    doc.ents = filter_spans(trimmed)
    return doc

_NON_ASSERTION_TYPES = frozenset({"LOCATION", "ANATOMY"})

_MEASUREMENT_ONLY = re.compile(r"^[\d\s.,/%°\-]*$|^[\d.]+\s*\S{0,10}$")
_UNIT_ONLY = re.compile(
    r"^(?:%|°?[CF]|mg/dL|mmol/L|k/[uµμ]l|pg/mL|mm/hr|mmHg|bpm|L/min|"
    r"mL|mg|g|mEq/L|percent|pack-year)$", re.I)

_MOD_DEPS    = {"amod", "advmod", "nummod", "compound", "poss", "nmod:poss"}
_PHRASE_DEPS = {"prep", "nmod", "obl", "obl:tmod", "obl:npmod", "npadvmod"}
_ARG_DEPS    = {"dobj", "obj", "nsubj", "nsubjpass", "nsubj:pass", "attr",
                "pobj", "nmod", "obl", "conj", "ROOT"}
_CASE_DEPS   = {"case", "prep"}

_SUBJECT_DEPS   = {"nsubj", "nsubjpass", "nsubj:pass"}
_PREDICATE_DEPS = {"acomp", "xcomp", "attr", "oprd"}

_TEST_SUBJECT_RELATIONS = frozenset({"indicates", "confirms", "rules_out"})


class _LazyBc5cdr:
    """Computes the BC5CDR span index on first access, never before."""

    def __init__(self, typer, text: str):
        self._typer, self._text, self._spans = typer, text, None

    def __iter__(self):
        if self._spans is None:
            self._spans = self._typer.bc5cdr_spans(self._text)
        return iter(self._spans)

    def __bool__(self):
        return True


@dataclass
class Assertion:
    """One reified clinical assertion — the unit a clinician accepts or corrects."""
    assertion_id: str
    doc_id:       str
    section:      str

    subject:      str
    subject_type: str
    relation:     str
    object:       str
    object_type:  str
    surface_form: str

    polarity:     str = "affirmed"
    experiencer:  str = "patient"
    temporality:  str = "current"
    course:       str = ""

    qualifiers:   Dict[str, str] = field(default_factory=dict)

    sentence:     str = ""
    char_start:   int = -1
    char_end:     int = -1
    source:       str = "LEXICON"

    match_similarity: float = 0.0
    match_coverage:   float = 0.0
    match_exact:      bool = False
    cui:          str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AssertionLink:
    """An edge between two assertions, e.g. Ceftriaxone --treats--> Pneumonia."""
    doc_id:    str
    section:   str
    subject_id: str
    relation:   str
    object_id:  str
    trigger:    str
    sentence:   str
    subject_label:    str = ""
    object_label:     str = ""
    subject_polarity: str = "affirmed"
    object_polarity:  str = "affirmed"

    certainty:        str = "asserted"

    type_verified:    bool = True

    def to_dict(self) -> dict:
        return asdict(self)


_HEADING_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /&,\-\(\)\.]{1,60}):\s*(.*)$")


def canonical_section(raw: str) -> str:
    key = re.sub(r"\s+", " ", raw).strip().lower().rstrip(":")
    return SECTION_CANONICAL.get(key, raw.strip().upper())


def _looks_like_heading(text: str) -> bool:
    """Distinguish "PAST MEDICAL HISTORY:" from "…, and the INR was 2.4: elevated"."""
    t = text.strip()
    if not t or len(t) > 60 or any(p in t for p in ".!?"):
        return False
    if re.sub(r"\s+", " ", t).lower() in SECTION_CANONICAL:
        return True
    letters = [c for c in t if c.isalpha()]
    return bool(letters) and all(c.isupper() for c in letters)


def parse_sections(text: str) -> List[Tuple[str, str]]:
    """Split a note into (canonical_section, body) pairs, in document order."""
    sections: List[Tuple[str, List[str]]] = []
    current = "GENERAL"
    buffer: List[str] = []

    for line in text.replace("\r\n", "\n").split("\n"):
        m = _HEADING_RE.match(line)
        if m and _looks_like_heading(m.group(1)):
            if buffer:
                sections.append((current, buffer))
            current = canonical_section(m.group(1))
            buffer = [m.group(2)] if m.group(2).strip() else []
        else:
            buffer.append(line)

    if buffer:
        sections.append((current, buffer))

    return [(name, "\n".join(lines).strip())
            for name, lines in sections
            if name not in SKIP_SECTIONS and "\n".join(lines).strip()]


def normalize_duration(match: re.Match) -> str:
    """'three days' -> 'P3D'."""
    groups = [g for g in match.groups() if g]
    if len(groups) < 2:
        return ""
    qty_raw, unit = groups[0].lower(), groups[1].lower()
    if qty_raw in ("several", "few"):
        return ""
    qty = NUMBER_WORDS.get(qty_raw, None)
    if qty is None:
        try:
            qty = int(qty_raw)
        except ValueError:
            return ""
    code = DURATION_UNIT_CODE.get(unit)
    if not code:
        return ""
    if unit in ("second", "minute", "hour"):
        return f"PT{qty}{code}"
    return f"P{qty}{code}"


class ClinicalExtractor:
    """Deterministic assertion extractor.  Load once, reuse across notes."""

    def __init__(self, model: str = SPACY_MODEL, typer: "ConceptTyper" = None,
                 use_gliner: bool = None, gliner_path: str = None):
        self.nlp = self._build_pipeline(model)
        self.typer = typer or ConceptTyper()
        self._site_matcher = re.compile(
            r"\b(" + "|".join(sorted((re.escape(s) for s in SITE_TERMS),
                                     key=len, reverse=True)) + r")\b", re.I)
        self._counter = 0
        self.coverage: Dict[str, int] = {}

        if use_gliner is None:
            val = os.environ.get("KGP_USE_GLINER", "1").strip().lower()
            use_gliner = val in ("1", "true", "yes", "on")
        self._gliner = None
        if use_gliner:
            from gliner_tier import GlinerTier
            tier = GlinerTier(model_path=gliner_path)
            if os.path.exists(os.path.join(tier.model_path, "gliner_config.json")):
                self._gliner = tier
            else:
                warnings.warn(
                    f"GLiNER tier enabled but no model at {tier.model_path}; "
                    "running deterministic-only. Set KGP_GLINER_MODEL or "
                    "KGP_USE_GLINER=0 to silence.")

    @staticmethod
    def _build_pipeline(model: str):
        nlp = spacy.load(model)

        ruler = nlp.add_pipe(
            "entity_ruler", after="ner",
            config={"overwrite_ents": True, "phrase_matcher_attr": "LOWER"},
        )
        patterns = [{"label": label, "pattern": term}
                    for terms, label in TARGET_RULE_GROUPS
                    for term in terms]
        ruler.add_patterns(patterns)

        nlp.add_pipe("trim_clinical_spans", after="entity_ruler")

        context = nlp.add_pipe("medspacy_context")

        for rule in context.rules:
            if rule.category == "POSSIBLE_EXISTENCE" and rule.max_scope is None:
                rule.max_scope = 2

        context.add([ConTextRule(literal=lit, category=cat, direction=direc,
                                 max_scope=scope)
                     for lit, cat, direc, scope in EXTRA_CONTEXT_RULES])
        context.add([ConTextRule(literal=lit, category="TERMINATE",
                                 direction="TERMINATE")
                     for lit in CONTEXT_TERMINATORS])
        return nlp

    _TRIMMABLE_POS = {"VERB", "AUX", "ADP", "DET", "ADV", "CCONJ", "SCONJ",
                      "PART", "PRON", "PUNCT"}

    @staticmethod
    def _trim_span(ent: Span) -> Optional[Span]:
        """Strip leading/trailing non-nominal tokens from a span."""
        core = _tighten_span(ent)
        if core is None:
            return ent if ent.label_ in _CURATED_LABELS else None
        start, end = core[0] - ent.start, core[1] - ent.start
        if start == 0 and end == len(ent):
            return ent
        trimmed = ent.doc[ent.start + start: ent.start + end]
        return Span(ent.doc, trimmed.start, trimmed.end, label=ent.label_)

    @classmethod
    def _is_admissible(cls, ent: Span) -> bool:
        """Keep an entity only if it can anchor a clinical assertion."""
        text = re.sub(r"[\(\)]", "", ent.text).strip().lower()
        typed = ent.label_ in TYPE_RELATION and ent.label_ != "ENTITY"
        if text in GENERIC_BLOCKLIST or (not typed and len(text) < 3):
            return False
        if DOSING_NOTATION.match(text):
            return False
        if is_dispensing_scaffold(text):
            return False
        if ent.label_ in TYPE_RELATION and ent.label_ != "ENTITY":
            return True

        root = ent.root
        if root.pos_ not in {"NOUN", "PROPN", "X"} or root.is_stop:
            return False
        if root.lemma_.lower() in GENERIC_BLOCKLIST:
            return False
        if not any(c.isalpha() for c in text):
            return False
        if (UNIT_PATTERN.fullmatch(text) or _MEASUREMENT_ONLY.fullmatch(text)
                or _UNIT_ONLY.fullmatch(text)):
            return False
        return True

    @classmethod
    def _admissible_spans(cls, sent: Span) -> List[Span]:
        """Trim, then filter.  Trimming happens first so nothing is lost to glue."""
        out: List[Span] = []
        for ent in sent.ents:
            if ent.label_ in _NON_ASSERTION_TYPES:
                continue
            trimmed = cls._trim_span(ent)
            if trimmed is None:
                continue
            if cls._is_admissible(trimmed):
                out.append(trimmed)
        return out

    _RULE_OUT_RESULT_TAGS = frozenset({"VBD", "VBN"})
    _PLAN_AUX = frozenset({"can", "could", "shall", "should", "will", "would",
                           "must", "may", "might", "to"})

    @staticmethod
    def _is_rule_out_verb(tok: Token) -> bool:
        """`exclude`, or `rule … out` (the particle `out` makes the verb)."""
        lemma = tok.lemma_.lower()
        if lemma == "exclude":
            return True
        return lemma == "rule" and any(
            c.lemma_.lower() == "out" or c.text.lower() == "out"
            for c in tok.children)

    @classmethod
    def _is_hedged(cls, ent: Span) -> bool:
        """Is this concept asserted with EPISTEMIC DOUBT?"""
        root = ent.root
        span_idx = set(range(ent.start, ent.end))

        for tok in list(root.children) + [ent.doc[i] for i in span_idx]:
            if tok is root:
                continue
            if (tok.text.lower() in EPISTEMIC_ADJ
                    or tok.lemma_.lower() in EPISTEMIC_ADJ
                    or tok.lemma_.lower() in EVIDENTIAL_VERBS) and (
                    tok.dep_ in ("amod", "compound", "nmod", "advmod")
                    or tok.i in span_idx):
                return True

        head = root.head
        if head is root:
            return False

        for anc in [head] + list(head.ancestors)[:2]:
            for child in anc.children:
                if child.dep_ in ("aux", "aux:pass") and \
                        child.lemma_.lower() in EPISTEMIC_MODALS:
                    return True

        if head.lemma_.lower() in EVIDENTIAL_VERBS or \
                head.lemma_.lower() in EPISTEMIC_ADJ:
            if root.dep_ in ("dobj", "obj", "ccomp", "xcomp", "attr", "oprd"):
                return True
            if root.dep_ == "pobj" and head.dep_ == "prep":
                gov = head.head
                if gov.lemma_.lower() in EVIDENTIAL_VERBS or \
                        gov.lemma_.lower() in EPISTEMIC_ADJ:
                    return True
        if root.dep_ in ("pobj", "nmod"):
            gov = head.head if head.dep_ in ("prep", "case") else head
            if (gov.lemma_.lower() in EVIDENTIAL_VERBS
                    or gov.lemma_.lower() in EPISTEMIC_ADJ
                    or gov.text.lower() in EPISTEMIC_ADJ):
                return True
            for mod in gov.children:
                if mod.dep_ in ("amod", "compound") and (
                        mod.text.lower() in EPISTEMIC_ADJ
                        or mod.lemma_.lower() in EPISTEMIC_ADJ):
                    return True
        return False

    @classmethod
    def _rule_out_polarity(cls, ent: Span) -> Optional[str]:
        """Polarity forced on an entity by a verb of exclusion, or None."""
        root = ent.root
        anchor = root.head if root.dep_ == "conj" else root

        verb = None
        role = None
        head = anchor.head
        if cls._is_rule_out_verb(head):
            verb = head
            if anchor.dep_ in ("dobj", "obj", "dative"):
                role = "patient"
            elif anchor.dep_ in ("nsubj", "nsubjpass", "nsubj:pass"):
                has_obj = any(c.dep_ in ("dobj", "obj", "dative")
                              for c in head.children)
                role = "agent" if has_obj else "patient"
        else:
            for child in anchor.children:
                if (child.dep_ in ("amod", "acl", "acl:relcl", "relcl")
                        and cls._is_rule_out_verb(child)):
                    verb = child
                    child_obj = any(c.dep_ in ("dobj", "obj", "dative")
                                    for c in child.children)
                    role = "agent" if child_obj else "patient"
                    break

        if verb is None or role is None:
            return None
        if role == "agent":
            return "affirmed"

        completed = (verb.tag_ in cls._RULE_OUT_RESULT_TAGS
                     and not any(c.dep_ in ("aux", "aux:pass", "mark")
                                 and c.lemma_.lower() in cls._PLAN_AUX
                                 for c in verb.children))
        return "negated" if completed else "uncertain"

    @classmethod
    def _axes_from_context(cls, ent: Span, section: str) -> Tuple[str, str, str]:
        """Read ConText modifiers off an entity and fold in section priors."""
        polarity    = "affirmed"
        experiencer = "patient"
        temporality = "current"

        for mod in getattr(ent._, "modifiers", ()) or ():
            axis_value = CONTEXT_AXIS_MAP.get(mod.category)
            if not axis_value:
                continue
            axis, value = axis_value
            if axis == "polarity":
                if polarity == "affirmed" or value == "negated":
                    polarity = value
            elif axis == "experiencer":
                experiencer = value
            elif axis == "temporality":
                temporality = value

        ro = cls._rule_out_polarity(ent)
        if ro is not None:
            polarity = ro


        if polarity == "affirmed" and cls._is_hedged(ent):
            polarity = "uncertain"

        if temporality == "current":
            temporality = SECTION_TEMPORALITY.get(section, temporality)
        if experiencer == "patient":
            experiencer = SECTION_EXPERIENCER.get(section, experiencer)

        return polarity, experiencer, temporality

    @staticmethod
    def _modifier_tokens(ent: Span) -> List[Token]:
        """Tokens syntactically bound to the entity."""
        root = ent.root
        toks: List[Token] = []

        for child in root.children:
            if child.dep_ in _MOD_DEPS or child.dep_ in _PHRASE_DEPS:
                toks.extend(child.subtree)

        head = root.head
        if head.dep_ in _CASE_DEPS and head.pos_ == "ADP":
            head = head.head

        if head is not root and head.pos_ in {"VERB", "AUX"} and root.dep_ in _ARG_DEPS:
            for child in head.children:
                if child.dep_ in _PHRASE_DEPS and child.i > ent.end - 1:
                    toks.extend(child.subtree)

        toks.extend(ent)
        return toks

    @staticmethod
    def _list_window(ent: Span) -> str:
        """The dosing window for a drug in a LIST — read positionally, not syntactically."""
        doc = ent.doc
        out = []
        for tok in doc[ent.end:]:
            if tok.text in {";", "\n"} or tok.text.startswith("\n"):
                break
            if tok.text == "." and tok.i + 1 < len(doc) and doc[tok.i + 1].is_title:
                break
            out.append(tok.text)
            if len(out) > 14:
                break

        for i, tok in enumerate(out[:3]):
            if tok.replace(".", "", 1).isdigit():
                nxt = out[i + 1].lower() if i + 1 < len(out) else ""
                if nxt in DOSE_UNITS:
                    return " ".join(out)
            if DOSING_NOTATION.match(tok) or ROUTE_TOKENS.match(tok):
                return " ".join(out)
        return ""

    _VALUE_STOP = re.compile(r"[\n;,]|\.(?=\s|$)")

    _SELF_VALUE = re.compile(
        r"[-\s](?P<value>\d+(?:\.\d+)?)\s*(?P<flag>[*#])?\s*$")

    _SIG_CLAUSE = re.compile(r"\bSig\s*:\s*(?P<body>[^\n]{0,90})", re.I)
    _SIG_QTY = re.compile(r"\((?P<paren>\d+(?:\.\d+)?)\)"
                          r"|^\s*(?P<bare>\d+(?:\.\d+)?)(?!\s*[-–])")
    _SIG_RANGE = re.compile(r"^\s*(?P<range>\d+(?:\.\d+)?\s*[-–]\s*\d+(?:\.\d+)?)")
    _SIG_FORM = re.compile(r"\b(tablets?|capsules?|puffs?|drops?|patch(?:es)?|"
                           r"sprays?|units?|mg|mcg|ml|gm?)\b", re.I)
    _SIG_ROUTE = re.compile(r"\b(PO|IV|IM|SC|SQ|PR|SL|TP|NG|Inhalation|Topical|"
                            r"Intravenous|Subcutaneous|Transdermal|Ophthalmic|"
                            r"Nasal|Rectal)\b", re.I)
    _SIG_FREQ = re.compile(r"\b(QD|BID|TID|QID|QHS|QAM|QPM|PRN|DAILY|"
                           r"Q\d+\s*-?\s*\d*\s*H|Q\s*\d+\s*-?\s*\d*\s*hours?|"
                           r"once a day|twice a day|three times a day|"
                           r"every other day|every \d+\s*-?\s*\d*\s*hours?|"
                           r"weekly|monthly|at bedtime)\b", re.I)
    _SIG_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                  "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                  "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
                  "half": 0.5}

    @classmethod
    def _sig_for(cls, ent: Span) -> Dict[str, str]:
        """Read the Sig clause governing this span, if there is one."""
        tail = ent.doc.text[ent.end_char:ent.end_char + 200]
        nxt = re.search(r"\n\s*\d{1,2}\s*[.)]\s", tail)
        if nxt:
            tail = tail[:nxt.start()]
        m = cls._SIG_CLAUSE.search(tail)
        if not m:
            return {}
        body = m.group("body")
        out: Dict[str, str] = {}

        rng = cls._SIG_RANGE.search(body)
        if rng:
            out["sig_qty_range"] = re.sub(r"\s+", "", rng.group("range"))
        else:
            q = cls._SIG_QTY.search(body)
            if q:
                out["sig_qty"] = q.group("paren") or q.group("bare")
            else:
                w = re.match(r"\s*([A-Za-z]+)(?:\s+([A-Za-z]+))?", body)
                if w:
                    a = cls._SIG_WORDS.get((w.group(1) or "").lower())
                    b = cls._SIG_WORDS.get((w.group(2) or "").lower())
                    if a is not None and b is not None and a >= 20 and b < 10:
                        out["sig_qty"] = str(a + b)
                    elif a is not None:
                        out["sig_qty"] = str(int(a) if a == int(a) else a)

        for key, rx in (("sig_form", cls._SIG_FORM), ("route", cls._SIG_ROUTE),
                        ("frequency", cls._SIG_FREQ)):
            hit = rx.search(body)
            if hit:
                out[key] = hit.group(1).strip().upper() if key != "sig_form" \
                    else hit.group(1).strip().lower()
        return out

    _SELF_CATEGORICAL = re.compile(
        r"[-\s](?P<value>NEG|POS|TR|SM|MOD|LG|FEW|MANY|OCC|RARE|NONE)\s*$", re.I)

    @classmethod
    def _value_window(cls, ent: Span) -> str:
        """The text a MEASURED VALUE actually occupies: immediately AFTER the concept name, bounded by the first clause or row terminator."""
        tail = ent.doc.text[ent.end_char:]
        m = cls._VALUE_STOP.search(tail)
        return tail[:m.start()] if m else tail

    def _qualifiers_for(self, ent: Span) -> Dict[str, str]:
        toks = self._modifier_tokens(ent)
        window = " ".join(t.text for t in sorted(set(toks), key=lambda t: t.i))

        window = f"{window} {self._list_window(ent)}".strip()

        quals: Dict[str, str] = {}

        _self = self._SELF_VALUE.search(ent.text)
        _cat = None if _self else self._SELF_CATEGORICAL.search(ent.text)
        if _cat:
            quals["value"] = _cat.group("value").upper()
            quals["unit"] = None
        if _self:
            quals["value"] = _self.group("value")
            quals["unit"] = None
            flag = _self.group("flag") or ""
            if not flag:
                nxt = ent.doc.text[ent.end_char:ent.end_char + 1]
                flag = nxt if nxt in "*#" else ""
            if flag == "*":
                quals["abnormal"] = "true"

        _window = self._value_window(ent)
        positional = None if (_self or _cat) else UNIT_PATTERN.search(_window)
        if positional:
            quals["value"] = positional.group("value")
            quals["unit"] = positional.group("unit")
            _after_value = _window[positional.end("value"):positional.end("value") + 1]
            _after_match = _window[positional.end():positional.end() + 1]
            if "*" in (_after_value, _after_match):
                quals["abnormal"] = "true"

        sig = self._sig_for(ent)
        if sig:
            quals.update(sig)
            qty, strength, unit = (sig.get("sig_qty"), quals.get("value"),
                                   (quals.get("unit") or "").lower())
            form = (sig.get("sig_form") or "").rstrip("s")
            MASS = {"mg", "mcg", "g", "gm", "ml", "unit", "units"}
            if qty and form in MASS:
                quals["prescribed_dose"] = qty
                quals["prescribed_unit"] = form
            elif qty and strength and unit in MASS and form:
                try:
                    d = float(strength) * float(qty)
                    quals["prescribed_dose"] = f"{d:g}"
                    quals["prescribed_unit"] = unit
                except ValueError:
                    pass

        if not window:
            return quals

        ago = TIME_AGO_PATTERN.search(window)
        if ago:
            quals["time_ago"] = ago.group(0).strip().lower()
            window = window.replace(ago.group(0), " ")

        for name, pattern in QUALIFIER_PATTERNS.items():
            m = pattern.search(window)
            if not m:
                continue
            if name == "duration":
                iso = normalize_duration(m)
                quals["duration"] = iso or m.group(0).strip()
            else:
                quals[name] = m.group(1).strip().lower()

        site = self._site_matcher.search(window)
        if site:
            quals["site"] = site.group(1).lower()
            if quals.get("laterality") and quals["laterality"] in quals["site"]:
                quals.pop("laterality")

        if "value" not in quals:
            unit = UNIT_PATTERN.search(window)
            if unit:
                quals["value"] = unit.group("value")
                quals["unit"] = unit.group("unit")

        return quals

    @staticmethod
    def _course_for(ent: Span) -> str:
        """Course is read from lemmas syntactically local to the entity."""
        root = ent.root
        candidates: List[Token] = list(ent)

        modifiers = [c for c in root.children
                     if c.dep_ in {"amod", "advmod", "acl", "relcl", "acl:relcl",
                                   "appos"}]
        candidates.extend(modifiers)

        def _own_predicate(tok: Token) -> bool:
            return not any(c.pos_ == "SCONJ" or c.dep_ == "mark"
                           for c in tok.children)

        for c in modifiers:
            candidates.extend(gc for gc in c.children
                              if gc.dep_ == "advmod"
                              or (gc.dep_ in _PREDICATE_DEPS and _own_predicate(gc)))

        if root.dep_ in _SUBJECT_DEPS:
            head = root.head
            candidates.append(head)
            candidates.extend(c for c in head.children
                              if c.dep_ in _PREDICATE_DEPS and _own_predicate(c))

        if root.head.pos_ in {"VERB", "AUX"}:
            candidates.extend(c for c in root.head.children if c.dep_ == "advmod")

        for tok in candidates:
            hit = COURSE_TRIGGERS.get(tok.lemma_.lower()) or \
                  COURSE_TRIGGERS.get(tok.text.lower())
            if hit:
                return hit

        for tok in candidates:
            if tok.tag_ in {"JJR", "RBR"}:
                d = COMPARATIVE_DIRECTION.get(tok.text.lower())
                if d:
                    return d
            for child in tok.children:
                if child.dep_ == "advmod" and child.tag_ in {"JJR", "RBR"}:
                    d = COMPARATIVE_DIRECTION.get(child.text.lower())
                    if d:
                        return d
        return ""

    def _links_for_sentence(
        self, sent: Span, ents: Sequence[Span],
        ent_to_id: Dict[int, str], ent_to_meta: Dict[int, dict],
        doc_id: str, section: str,
    ) -> List[AssertionLink]:
        """Connect two assertions when a trigger phrase sits between them."""
        text = sent.doc.text
        ordered = sorted(ents, key=lambda e: e.start_char)
        if len(ordered) < 2:
            return []

        triggers = sorted(LINK_PHRASE_TRIGGERS, key=len, reverse=True)
        entity_spans = [(e.start_char, e.end_char) for e in ordered]

        def inside_entity(a: int, b: int) -> bool:
            return any(not (b <= s or a >= e) for s, e in entity_spans)

        links: List[AssertionLink] = []
        seen: Dict[Tuple[str, str], AssertionLink] = {}
        claimed: List[Tuple[int, int]] = []

        lower = text.lower()
        for phrase in triggers:
            start = sent.start_char
            while True:
                pos = lower.find(phrase, start, sent.end_char)
                if pos < 0:
                    break
                t_start, t_end = pos, pos + len(phrase)
                start = t_end

                if inside_entity(t_start, t_end) or \
                        any(not (t_end <= a or t_start >= b) for a, b in claimed):
                    continue

                left  = [e for e in ordered if e.end_char <= t_start]
                right = [e for e in ordered if e.start_char >= t_end]
                if not left or not right:
                    continue

                obj = right[0]
                if (obj.start_char - t_end) > self.MAX_TRIGGER_GAP:
                    continue

                candidates = [(left[-1], True)]
                if LINK_PHRASE_TRIGGERS[phrase] in _TEST_SUBJECT_RELATIONS:
                    for cand in reversed(left[:-1]):
                        c_type = ent_to_meta.get(id(cand), {}).get("type", "ENTITY")
                        if c_type in ("PROCEDURE", "LAB"):
                            candidates.append((cand, False))

                link = None
                for subj, limited in candidates:
                    if limited and (t_start - subj.end_char) > self.MAX_SUBJECT_GAP:
                        continue
                    link = self._build_link(
                        subj, obj, phrase, text[t_end:obj.start_char],
                        ent_to_id, ent_to_meta, doc_id, section, sent.text.strip(),
                        before_trigger=text[subj.end_char:t_start])
                    if link is not None:
                        break

                claimed.append((t_start, t_end))
                if link is None:
                    continue

                key = (link.subject_id, link.object_id)
                if key not in seen or len(phrase) > len(seen[key].trigger):
                    seen[key] = link

        links.extend(seen.values())
        return links

    MAX_TRIGGER_GAP = 40
    MAX_SUBJECT_GAP = 45

    @staticmethod
    def _enforce_types(relation: str, s_type: str, o_type: str):
        """Returns (relation, swap, verified)."""
        constraint = LINK_TYPE_CONSTRAINTS.get(relation)
        if constraint is None:
            return relation, False, True

        if s_type == "ENTITY" or o_type == "ENTITY":
            return relation, False, False

        subj_ok, obj_ok = constraint
        if s_type in subj_ok and o_type in obj_ok:
            return relation, False, True

        alt = LINK_REVERSIBLE.get(relation)
        if alt:
            a_subj_ok, a_obj_ok = LINK_TYPE_CONSTRAINTS.get(alt, (set(), set()))

            if s_type in a_subj_ok and o_type in a_obj_ok:
                return alt, False, True

            if o_type in a_subj_ok and s_type in a_obj_ok:
                return alt, True, True

        if o_type in subj_ok and s_type in obj_ok:
            return relation, True, True

        return None, False, True

    def _build_link(
        self, subj: Span, obj: Span, phrase: str, gap_after_trigger: str,
        ent_to_id: Dict[int, str], ent_to_meta: Dict[int, dict],
        doc_id: str, section: str, sentence: str, before_trigger: str = "",
    ) -> Optional[AssertionLink]:
        """Apply direction and polarity rules; return None to suppress the edge."""
        relation = LINK_PHRASE_TRIGGERS[phrase]

        if relation == "treated_with":
            subj, obj = obj, subj
            relation = "treats"

        elif phrase in LINK_PASSIVE_TRIGGERS:
            subj, obj = obj, subj
            relation = LINK_PASSIVE_TRIGGERS[phrase]

        if id(subj) not in ent_to_id or id(obj) not in ent_to_id:
            return None

        s_meta = ent_to_meta.get(id(subj), {})
        o_meta = ent_to_meta.get(id(obj), {})
        s_pol  = s_meta.get("polarity", "affirmed")
        o_pol  = o_meta.get("polarity", "affirmed")
        s_type = s_meta.get("type", "ENTITY")
        o_type = o_meta.get("type", "ENTITY")

        relation, sid_swap, type_verified = self._enforce_types(relation, s_type, o_type)
        if relation is None:
            return None
        if sid_swap:
            subj, obj = obj, subj
            s_meta, o_meta = o_meta, s_meta
            s_pol, o_pol = o_pol, s_pol

        if s_pol == "negated":
            return None

        gap = gap_after_trigger.lower()
        surface_negated = any(cue in gap for cue in LINK_NEGATION_CUES)
        object_negated  = (o_pol == "negated") or surface_negated

        if object_negated:
            if relation in EVIDENCE_RELATIONS:
                relation = NEGATED_EVIDENCE_RELATION
            elif relation in SUPPRESS_ON_NEGATED_OBJECT:
                return None

        if "hypothetical" in (s_pol, o_pol):
            return None

        sid, oid = ent_to_id[id(subj)], ent_to_id[id(obj)]
        if sid == oid:
            return None

        tail = before_trigger.lower()[-40:]
        certainty = "uncertain" if any(c in tail for c in LINK_HEDGE_CUES) else "asserted"

        return AssertionLink(
            doc_id=doc_id, section=section,
            subject_id=sid, relation=relation, object_id=oid,
            trigger=phrase, sentence=sentence,
            subject_label=s_meta.get("label", subj.text),
            object_label=o_meta.get("label", obj.text),
            subject_polarity=s_pol,
            object_polarity="negated" if object_negated else o_pol,
            certainty=certainty,
            type_verified=type_verified,
        )

    def extract(self, text: str, doc_id: str = "NOTE") -> Tuple[List[Assertion],
                                                                List[AssertionLink]]:
        assertions: List[Assertion] = []
        links: List[AssertionLink] = []
        self._counter = 0
        self.coverage = {}

        for section, body in parse_sections(text):
            if not body.strip():
                continue
            doc = self.nlp(body)

            gl_ranges: List[Tuple[int, int, str]] = []

            mtype = _MEASUREMENT_SECTIONS.get(section)
            if mtype:
                typed_occ = {i for e in doc.ents
                             if e.label_ in TYPE_RELATION and e.label_ != "ENTITY"
                             for i in range(e.start, e.end)}
                cand = measurement_spans(doc, mtype) + compact_lab_spans(doc, mtype)
                meas = [s for s in cand
                        if not any(i in typed_occ for i in range(s.start, s.end))]
                if meas:
                    meas_occ = {i for s in meas for i in range(s.start, s.end)}
                    survivors = [e for e in doc.ents
                                 if not any(i in meas_occ
                                            for i in range(e.start, e.end))]
                    doc.ents = filter_spans(survivors + meas)

            if section in _FINDING_SECTIONS:
                typed_occ = {i for e in doc.ents
                             if e.label_ in TYPE_RELATION and e.label_ != "ENTITY"
                             for i in range(e.start, e.end)}
                fnd = finding_spans(doc, typed_occ)
                if fnd:
                    fnd_occ = {i for s in fnd for i in range(s.start, s.end)}
                    survivors = [e for e in doc.ents
                                 if not any(i in fnd_occ
                                            for i in range(e.start, e.end))]
                    doc.ents = filter_spans(survivors + fnd)

            if self._gliner is not None:
                typed_occ = {i for e in doc.ents
                             if e.label_ in TYPE_RELATION and e.label_ != "ENTITY"
                             for i in range(e.start, e.end)}
                gl = []
                for c0, c1, otype in self._gliner.spans(body):
                    sp = doc.char_span(c0, c1, label=otype,
                                       alignment_mode="contract")
                    if (sp is not None and len(sp)
                            and not any(i in typed_occ
                                        for i in range(sp.start, sp.end))):
                        gl.append(sp)
                if gl:
                    gl_occ = {i for s in gl for i in range(s.start, s.end)}
                    survivors = [e for e in doc.ents
                                 if not any(i in gl_occ
                                            for i in range(e.start, e.end))]
                    doc.ents = filter_spans(survivors + gl)
                    gl_ranges = [(s.start_char, s.end_char, s.label_) for s in gl]
                    self.nlp.get_pipe("medspacy_context")(doc)

            if _MED_LIST_HEADING.search(section):
                heads, keep, regions = prescription_zones(body)
                if regions:
                    hs = []
                    for c0, c1 in heads:
                        sp = doc.char_span(c0, c1, label="ENTITY",
                                           alignment_mode="contract")
                        if sp is None or not len(sp):
                            sp = doc.char_span(c0, c1, label="ENTITY",
                                               alignment_mode="expand")
                        if sp is not None and len(sp):
                            hs.append(sp)
                    head_occ = {i for s in hs for i in range(s.start, s.end)}

                    def _hits(e, ranges):
                        return any(e.start_char < r1 and r0 < e.end_char
                                   for r0, r1 in ranges)

                    survivors = []
                    for e in doc.ents:
                        if any(i in head_occ for i in range(e.start, e.end)):
                            continue
                        if _hits(e, regions) and not _hits(e, keep):
                            continue
                        survivors.append(e)
                    doc.ents = filter_spans(hs + survivors)

            if section in _LOGISTICS_SECTIONS:
                zones = followup_logistics_zones(body)
                if zones:
                    doc.ents = [e for e in doc.ents
                                if not any(e.start_char < z1 and z0 < e.end_char
                                           for z0, z1 in zones)]

            bc5cdr_index = _LazyBc5cdr(self.typer, body)

            for sent in doc.sents:
                sent_ents = self._admissible_spans(sent)
                if not sent_ents:
                    continue

                ent_to_id: Dict[int, str] = {}
                ent_to_meta: Dict[int, dict] = {}
                seen_in_sent: Dict[Tuple[str, str], str] = {}

                for ent in sent_ents:
                    polarity, experiencer, temporality = \
                        self._axes_from_context(ent, section)

                    course = self._course_for(ent) if polarity == "affirmed" else ""

                    core_text, meas_value, meas_unit = strip_measurement(
                        ent.text, compact=bool(mtype))

                    gl_fallback = next(
                        (t for (s0, s1, t) in gl_ranges
                         if ent.start_char < s1 and s0 < ent.end_char), None)
                    asserted_label = "ENTITY" if gl_fallback else ent.label_
                    typed = self.typer.type_span(
                        core_text, asserted_label, bc5cdr_index,
                        ent.start_char, ent.end_char)
                    ent_type = typed.entity_type
                    if gl_fallback and ent_type in ("ENTITY", ""):
                        ent_type = gl_fallback

                    if ent.root.pos_ in ("NOUN", "PROPN"):
                        route = _medication_context(ent, section)
                        promotable = (MISTYPABLE_BY_ORDER if route == "order"
                                      else MISTYPABLE_BY_SECTION if route == "section"
                                      else frozenset())
                        if ent_type in promotable:
                            ent_type = "MEDICATION"

                    if (any(m in section.upper() for m in ALLERGY_SECTION_MARKERS)
                            and ent_type in ALLERGEN_SOURCE_TYPES):
                        ent_type = "ALLERGY"

                    if ent_type in _NON_ASSERTION_TYPES:
                        continue

                    relation = TYPE_RELATION.get(ent_type, "has_finding")
                    self.coverage[typed.source] = self.coverage.get(typed.source, 0) + 1

                    if experiencer == "family":
                        relation = "family_history_of"
                    elif polarity == "negated":
                        relation = "denies"
                    elif temporality == "historical" and ent_type in {"DISEASE", "PROCEDURE"}:
                        relation = "has_history_of"

                    source = typed.source
                    display = (typed.canonical if typed.canonical
                               else canonicalize(core_text).title())
                    concept = display

                    curated_cui = self.typer.cui_for_concept(
                        canonicalize(core_text), concept)
                    cui = typed.cui if curated_cui is None else curated_cui

                    dedup_key = (concept, relation)
                    meta = {"polarity": polarity, "experiencer": experiencer,
                            "temporality": temporality, "type": ent_type,
                            "known_type": typed.is_known,
                            "label": concept}

                    if dedup_key in seen_in_sent:
                        ent_to_id[id(ent)] = seen_in_sent[dedup_key]
                        ent_to_meta[id(ent)] = meta
                        continue

                    self._counter += 1
                    aid = f"{doc_id}-A{self._counter}"
                    ent_to_id[id(ent)] = aid
                    ent_to_meta[id(ent)] = meta
                    seen_in_sent[dedup_key] = aid

                    quals = self._qualifiers_for(ent)
                    if meas_value and "value" not in quals:
                        quals["value"] = meas_value
                        if meas_unit:
                            quals["unit"] = meas_unit

                    assertions.append(Assertion(
                        assertion_id=aid,
                        doc_id=doc_id,
                        section=section,
                        subject="Patient",
                        subject_type="PATIENT",
                        relation=relation,
                        object=concept,
                        object_type=ent_type,
                        surface_form=ent.text,
                        polarity=polarity,
                        experiencer=experiencer,
                        temporality=temporality,
                        course=course,
                        qualifiers=quals,
                        sentence=sent.text.strip(),
                        char_start=ent.start_char,
                        char_end=ent.end_char,
                        source=source,
                        cui=cui,
                        match_similarity=getattr(typed, "similarity", 0.0),
                        match_coverage=getattr(typed, "coverage", 0.0),
                        match_exact=getattr(typed, "exact", False),
                    ))

                links.extend(self._links_for_sentence(
                    sent, sent_ents, ent_to_id, ent_to_meta, doc_id, section))

        return assertions, links

    @staticmethod
    def format_qualifiers(qualifiers: Dict[str, str]) -> str:
        """'duration=P3D, site=right lower lobe' — the annotator's edit format."""
        return ", ".join(f"{k}={v}" for k, v in sorted(qualifiers.items()))

    @staticmethod
    def parse_qualifiers(text: str) -> Dict[str, str]:
        """Inverse of format_qualifiers.  Unknown keys are discarded."""
        from clinical_lexicon import QUALIFIER_KEYS
        out: Dict[str, str] = {}
        for chunk in text.split(","):
            if "=" not in chunk:
                continue
            k, _, v = chunk.partition("=")
            k, v = k.strip().lower(), v.strip()
            if k in QUALIFIER_KEYS and v:
                out[k] = v
        return out

    @classmethod
    def to_gui_rows(cls, assertions: Iterable[Assertion]) -> List[dict]:
        """One dict per assertion, with the four axes kept SEPARATE."""
        return [{
            "Section":           a.section,
            "Original_Sentence": a.sentence,
            "Subject":           a.subject,
            "Object":            a.object,
            "Relation":          a.relation,
            "Category":          a.object_type,
            "Polarity":          a.polarity,
            "Experiencer":       a.experiencer,
            "Temporality":       a.temporality,
            "Course":            a.course,
            "Qualifiers":        cls.format_qualifiers(a.qualifiers),
            "Source":            a.source,
            "CUI":               a.cui,
            "Assertion_ID":      a.assertion_id,
            "Surface_Form":      a.surface_form,
            "Char_Start":        a.char_start,
            "Char_End":          a.char_end,
            "Doc_ID":            a.doc_id,
            "Subject_Type":      a.subject_type,
        } for a in assertions]
