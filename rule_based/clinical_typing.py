"""Semantic types of concept names: the hand-written lexicon first, then a QuickUMLS index over the UMLS, then a stored UMLS type cache."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = _PROJECT_ROOT / "data"
UMLS_CACHE_PATH = DATA_DIR / "umls_type_cache.json"
LEXICON_CUI_PATH = DATA_DIR / "lexicon_cui.json"

QUICKUMLS_PATH = _PROJECT_ROOT / "QuickUMLS" / "quickumls_index_new"
QUICKUMLS_ENV = "QUICKUMLS_PATH"

LIVE_UMLS_ENV = "CLINICAL_UMLS_LIVE"

MIN_HEAD_CHARS = 4

LAB_ROW_TOKEN = re.compile(
    r"^[A-Za-z][A-Za-z0-9()/'. -]{0,30}?[-\s]"
    r"(?:NEG|POS|TR|SM|MOD|LG|FEW|MANY|OCC|RARE|NONE|\d+(?:\.\d+)?)"
    r"\s*[*#]?$", re.I)
QUICKUMLS_THRESHOLD = 0.85


TUI_TO_TYPE: Dict[str, str] = {
    "T047": "DISEASE",
    "T191": "DISEASE",
    "T046": "DISEASE",
    "T019": "DISEASE",
    "T020": "DISEASE",
    "T190": "DISEASE",
    "T037": "DISEASE",
    "T048": "DISEASE",
    "T049": "DISEASE",
    "T050": "DISEASE",

    "T184": "SYMPTOM",
    "T033": "FINDING",

    "T121": "MEDICATION",
    "T200": "MEDICATION",
    "T195": "MEDICATION",

    "T060": "PROCEDURE",
    "T061": "PROCEDURE",
    "T058": "PROCEDURE",
    "T059": "LAB",
    "T034": "LAB",

    "T201": "FINDING",
    "T031": "FINDING",

    "T007": "ORGANISM",
    "T004": "ORGANISM",
    "T005": "ORGANISM",
    "T204": "ORGANISM",
    "T194": "ORGANISM",

    "T023": "ANATOMY",
    "T029": "ANATOMY",
    "T030": "ANATOMY",
    "T017": "ANATOMY",
    "T024": "ANATOMY",
    "T025": "ANATOMY",
    "T022": "ANATOMY",
    "T018": "ANATOMY",

    "T055": "SOCIAL",
    "T056": "SOCIAL",
}

TYPE_PRIORITY: List[str] = [
    "DISEASE", "SYMPTOM", "FINDING", "ORGANISM",
    "MEDICATION", "LAB", "PROCEDURE", "ANATOMY", "SOCIAL",
]


def best_type(tuis) -> Optional[str]:
    """Pick the most clinically salient type among a concept's semantic types."""
    mapped = {TUI_TO_TYPE[t] for t in tuis if t in TUI_TO_TYPE}
    for candidate in TYPE_PRIORITY:
        if candidate in mapped:
            return candidate
    return None


BC5CDR_TO_TYPE: Dict[str, str] = {
    "DISEASE":  "DISEASE",
    "CHEMICAL": "MEDICATION",
}

_MOSTLY_DIGITS = re.compile(r"^[\W\d]*$|^\d+[\-\s]?year[\-\s]?old$", re.I)

try:
    from shared_types import ABBREVIATION_MAP as _ABBREV
except Exception:
    _ABBREV = {}

ABBREVIATIONS: Dict[str, str] = {k.strip().lower(): v.strip().lower()
                                 for k, v in _ABBREV.items()
                                 if isinstance(v, str) and v.strip()}


@dataclass
class TypeResult:
    """What we decided a span is, and on whose authority."""
    entity_type: str
    source:      str
    cui:         str = ""
    canonical:   str = ""

    similarity:  float = 0.0
    coverage:    float = 0.0
    exact:       bool = False

    @property
    def is_known(self) -> bool:
        """False means 'we do not know', not 'this is not a concept'."""
        return self.entity_type != "ENTITY"


class ConceptTyper:
    """Types a concept span using the four tiers above."""

    def __init__(self, use_bc5cdr: bool = True,
                 umls_cache_path: Optional[Path] = None,
                 live_umls: Optional[bool] = None,
                 quickumls_path: Optional[Path] = None,
                 use_quickumls: bool = True):
        self._use_bc5cdr = use_bc5cdr
        self._bc5cdr = None
        self._bc5cdr_failed = False

        self._use_quickumls = use_quickumls
        self._quickumls_path = Path(
            quickumls_path or os.environ.get(QUICKUMLS_ENV) or QUICKUMLS_PATH)
        self._quickumls = None
        self._quickumls_failed = False
        self._qu_memo: Dict[str, Optional[TypeResult]] = {}

        self._cache_path = Path(umls_cache_path or UMLS_CACHE_PATH)
        self._umls_cache: Dict[str, dict] = self._load_cache(self._cache_path)

        self._lexicon_cui: Dict[str, str] = self._load_lexicon_cui()
        self._concept_cui: Dict[str, str] = self._load_concept_cui()

        self._live = (os.environ.get(LIVE_UMLS_ENV, "") == "1"
                      if live_umls is None else live_umls)
        self._generator = None

        self.unresolved: set = set()

    @staticmethod
    def _load_lexicon_cui() -> Dict[str, str]:
        try:
            with open(LEXICON_CUI_PATH, encoding="utf-8") as f:
                blob = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return {term: rec["cui"] for term, rec in blob.get("terms", {}).items()}

    @staticmethod
    def _load_concept_cui() -> Dict[str, str]:
        try:
            with open(LEXICON_CUI_PATH, encoding="utf-8") as f:
                blob = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return {c: rec["cui"] for c, rec in blob.get("concepts", {}).items()}

    def cui_for_concept(self, *names: str) -> Optional[str]:
        """The authoritative CUI for a CONCEPT, independent of the span that wrote it."""
        for n in names:
            if not n:
                continue
            key = n.strip().lower()
            if key in self._concept_cui:
                return self._concept_cui[key]
        return None

    @staticmethod
    def _load_cache(path: Path) -> Dict[str, dict]:
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    @property
    def cache_size(self) -> int:
        return len(self._umls_cache)

    def _load_quickumls(self):
        if (self._quickumls is not None or self._quickumls_failed
                or not self._use_quickumls):
            return self._quickumls
        if not self._quickumls_path.is_dir():
            self._quickumls_failed = True
            return None
        try:
            from quickumls import QuickUMLS
            self._quickumls = QuickUMLS(
                str(self._quickumls_path),
                threshold=QUICKUMLS_THRESHOLD,
                similarity_name="jaccard",
                overlapping_criteria="score",
                window=5,
            )
        except Exception as e:
            print(f"[typing] QuickUMLS unavailable ({e})")
            self._quickumls_failed = True
        return self._quickumls

    def quickumls_type(self, text: str) -> Optional[TypeResult]:
        """Type a span against the local UMLS index."""
        key = text.strip().lower()
        if key in self._qu_memo:
            return self._qu_memo[key]

        matcher = self._load_quickumls()
        if matcher is None or not key:
            return None

        best = None
        try:
            groups = matcher.match(text, best_match=True, ignore_syntax=True)
        except Exception:
            return None

        for group in groups:
            for cand in group:
                ngram = cand["ngram"].strip().lower()
                if not any(c.isalpha() for c in ngram):
                    continue

                is_exact = ngram == key
                if not is_exact and len(ngram) < MIN_HEAD_CHARS:
                    continue
                is_head = key.endswith(ngram)
                if not (is_exact or is_head):
                    continue

                coverage = len(ngram) / max(len(key), 1)
                score = (2.0 if is_exact else 0.0) + cand["similarity"] * coverage
                if best is None or score > best[0]:
                    best = (score, cand, is_exact, coverage)

        result = None
        if best:
            _, cand, is_exact, coverage = best
            mapped = best_type(cand["semtypes"])
            if mapped:
                if is_exact:
                    term = cand["term"]
                    display = term.title() if term == term.lower() else term
                else:
                    display = text.strip().title()
                result = TypeResult(mapped, "QUICKUMLS", cand["cui"], display,
                                    similarity=float(cand["similarity"]),
                                    coverage=float(coverage),
                                    exact=bool(is_exact))

        self._qu_memo[key] = result
        return result

    def _load_bc5cdr(self):
        if self._bc5cdr is not None or self._bc5cdr_failed or not self._use_bc5cdr:
            return self._bc5cdr
        try:
            import spacy
            self._bc5cdr = spacy.load(
                "en_ner_bc5cdr_md",
                exclude=["parser", "lemmatizer", "attribute_ruler", "tagger"])
        except Exception as e:
            print(f"[typing] BC5CDR unavailable ({e}); falling back to lexicon + UMLS cache")
            self._bc5cdr_failed = True
        return self._bc5cdr

    def bc5cdr_spans(self, text: str) -> List[Tuple[int, int, str]]:
        """(start_char, end_char, type) for every DISEASE/CHEMICAL span."""
        nlp = self._load_bc5cdr()
        if nlp is None:
            return []
        out = []
        for ent in nlp(text).ents:
            if _MOSTLY_DIGITS.match(ent.text.strip()):
                continue
            mapped = BC5CDR_TO_TYPE.get(ent.label_)
            if mapped:
                out.append((ent.start_char, ent.end_char, mapped))
        return out

    def _load_generator(self):
        if self._generator is not None or not self._live:
            return self._generator
        try:
            from scispacy.candidate_generation import CandidateGenerator
            print("[typing] loading UMLS candidate generator (slow, ~2 min)…")
            self._generator = CandidateGenerator(name="umls")
        except Exception as e:
            print(f"[typing] live UMLS unavailable ({e})")
            self._live = False
        return self._generator

    def umls_lookup(self, mentions: List[str], k: int = 1,
                    threshold: float = 0.85) -> Dict[str, dict]:
        """Resolve surface forms to UMLS concepts.  Used to *build* the cache."""
        gen = self._load_generator()
        if gen is None or not mentions:
            return {}

        resolved: Dict[str, dict] = {}
        batches = gen(mentions, k)
        for mention, candidates in zip(mentions, batches):
            best = None
            for cand in candidates:
                score = max(cand.similarities) if cand.similarities else 0.0
                if score >= threshold and (best is None or score > best[1]):
                    best = (cand.concept_id, score)
            if not best:
                continue
            cui = best[0]
            entity = gen.kb.cui_to_entity[cui]
            mapped = best_type(entity.types) or ""
            if not mapped:
                continue
            resolved[mention.lower()] = {
                "cui": cui,
                "canonical": entity.canonical_name,
                "tui": list(entity.types),
                "type": mapped,
                "score": round(float(best[1]), 3),
            }
        return resolved

    def type_span(self, text: str, lexicon_label: str,
                  bc5cdr_index: Optional[List[Tuple[int, int, str]]] = None,
                  start: int = -1, end: int = -1) -> TypeResult:
        """Decide a span's type.  `lexicon_label` is what the EntityRuler said ("ENTITY" when it said nothing)."""
        if lexicon_label in ("", "ENTITY", None) and LAB_ROW_TOKEN.match(text.strip()):
            return TypeResult("LAB", "LEXICON")

        if lexicon_label and lexicon_label != "ENTITY":
            key = text.strip().lower()
            cui = self._lexicon_cui.get(key, "")
            canonical = ""
            if not cui:
                expansion = ABBREVIATIONS.get(key)
                if expansion:
                    canonical = expansion.title()
                    qu = self.quickumls_type(expansion)
                    if qu and qu.cui:
                        canonical, cui = qu.canonical, qu.cui
                    else:
                        hit = self._umls_cache.get(expansion)
                        if hit and hit.get("cui"):
                            canonical = hit.get("canonical") or canonical
                            cui = hit["cui"]
            return TypeResult(lexicon_label, "LEXICON", cui, canonical)

        key = text.strip().lower()

        qu = self.quickumls_type(text)
        if qu:
            return qu

        expansion = ABBREVIATIONS.get(key)
        if expansion:
            qu = self.quickumls_type(expansion)
            if qu:
                return qu
            hit = self._umls_cache.get(expansion)
            if hit:
                return TypeResult(hit["type"], "UMLS", hit.get("cui", ""),
                                  hit.get("canonical", ""))

        hit = self._umls_cache.get(key)
        if hit:
            return TypeResult(hit["type"], "UMLS", hit.get("cui", ""),
                              hit.get("canonical", ""))

        if bc5cdr_index and start >= 0:
            for s, e, mapped in bc5cdr_index:
                if not (end <= s or start >= e):
                    return TypeResult(mapped, "BC5CDR")

        self.unresolved.add(key)
        return TypeResult("ENTITY", "UNKNOWN")
