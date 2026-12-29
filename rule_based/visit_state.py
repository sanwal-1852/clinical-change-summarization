"""The state of every concept at one visit, built from the assertions of the visit's note."""
from __future__ import annotations

import collections
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from clinical_extractor import Assertion, canonicalize
from clinical_lexicon import SECTION_PRIORITY

STATUS_ACCEPTED = "accepted"
STATUS_WRONG = "wrong"
STATUS_NOT_RELEVANT = "not_relevant"

INTERVAL = "interval"
PROSPECTIVE = "prospective"
RECAPITULATION = "recapitulation"
HYPOTHETICAL = "hypothetical"

_BASIS_PRIORITY = (INTERVAL, PROSPECTIVE, RECAPITULATION, HYPOTHETICAL)

_SECTION_RANK = {s: i for i, s in enumerate(SECTION_PRIORITY)}
_UNRANKED = len(SECTION_PRIORITY)

CUI_CONFIRMED = "cui_confirmed"
STRING_ONLY = "string_only"


def evidence_class(a: Assertion) -> str:
    """What this assertion can testify about.  Polarity outranks temporality: a hypothetical is conditional whenever it was written."""
    if a.polarity == "hypothetical":
        return HYPOTHETICAL
    if a.temporality == "planned":
        return PROSPECTIVE
    if a.temporality == "historical":
        return RECAPITULATION
    return INTERVAL


def concept_key(a: Assertion) -> Tuple[str, str]:
    """The identity a concept joins on across visits: (experiencer, cui-or-string)."""
    ident = a.cui if a.cui else canonicalize(a.object)
    return (a.experiencer, ident)


def _section_rank(a: Assertion) -> int:
    return _SECTION_RANK.get(a.section, _UNRANKED)


@dataclass
class VisitState:
    """One concept's state at one visit, and the evidence for it."""
    key: Tuple[str, str]
    concept: str
    cui: str
    join_basis: str
    experiencer: str
    object_type: str

    polarity: str
    temporality: str
    course: str
    state_basis: str

    conflicted: bool = False
    polarities_seen: List[str] = field(default_factory=list)
    courses_seen: List[str] = field(default_factory=list)

    qualifiers: Dict[str, str] = field(default_factory=dict)
    sections: List[str] = field(default_factory=list)
    surface_forms: List[str] = field(default_factory=list)

    assertion_ids: List[str] = field(default_factory=list)
    evidence: Dict[str, List[str]] = field(default_factory=dict)
    sentence: str = ""
    interval_sentences: List[str] = field(default_factory=list)
    not_relevant: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = list(self.key)
        return d


def _resolve(group: Sequence[Assertion]) -> Assertion:
    """The assertion that DISPLAYS this concept."""
    return min(group, key=lambda a: (_section_rank(a), a.char_start, a.assertion_id))


def _merge_qualifiers(group: Sequence[Assertion]) -> Dict[str, str]:
    """Union of qualifiers; the highest-priority section wins a contested slot."""
    merged: Dict[str, str] = {}
    for a in sorted(group, key=lambda a: (_section_rank(a), a.char_start)):
        for k, v in a.qualifiers.items():
            merged.setdefault(k, v)
    return merged


def build_visit_state(
    assertions: Iterable[Assertion],
    review_status: Optional[Dict[str, str]] = None,
) -> Dict[Tuple[str, str], VisitState]:
    """Collapse a visit's assertions into one `VisitState` per concept identity."""
    review_status = review_status or {}

    groups: Dict[Tuple[str, str], List[Assertion]] = collections.defaultdict(list)
    for a in assertions:
        if review_status.get(a.assertion_id) == STATUS_WRONG:
            continue
        groups[concept_key(a)].append(a)

    states: Dict[Tuple[str, str], VisitState] = {}
    for key, group in groups.items():
        by_class: Dict[str, List[Assertion]] = collections.defaultdict(list)
        for a in group:
            by_class[evidence_class(a)].append(a)

        basis = next(c for c in _BASIS_PRIORITY if by_class.get(c))
        deciding_group = by_class[basis]
        decided = _resolve(deciding_group)

        polarities = sorted({a.polarity for a in deciding_group})
        conflicted = len({p for p in polarities if p in ("affirmed", "negated")}) > 1

        courses = sorted({a.course for a in deciding_group if a.course})
        course = ""
        for a in sorted(deciding_group, key=lambda a: (_section_rank(a), a.char_start)):
            if a.course and a.polarity == "affirmed":
                course = a.course
                break

        concept = decided.object

        states[key] = VisitState(
            key=key,
            concept=concept,
            cui=decided.cui,
            join_basis=CUI_CONFIRMED if decided.cui else STRING_ONLY,
            experiencer=key[0],
            object_type=decided.object_type,
            polarity=decided.polarity,
            temporality=decided.temporality,
            course=course,
            state_basis=basis,
            conflicted=conflicted,
            polarities_seen=polarities,
            courses_seen=courses,
            qualifiers=_merge_qualifiers(group),
            sections=sorted({a.section for a in group}),
            surface_forms=sorted({a.object for a in group}),
            assertion_ids=sorted(a.assertion_id for a in group),
            evidence={c: sorted(a.assertion_id for a in v) for c, v in by_class.items()},
            sentence=decided.sentence,
            interval_sentences=sorted({a.sentence for a in by_class.get(INTERVAL, [])}),
            not_relevant=bool(group) and all(
                review_status.get(a.assertion_id) == STATUS_NOT_RELEVANT for a in group),
        )
    return states


def summarise(states: Dict[Tuple[str, str], VisitState]) -> dict:
    """Counts a caller can print.  Degradation must be visible."""
    return {
        "concepts": len(states),
        "by_state_basis": dict(collections.Counter(s.state_basis for s in states.values())),
        "by_join_basis": dict(collections.Counter(s.join_basis for s in states.values())),
        "conflicted": sum(s.conflicted for s in states.values()),
        "non_patient": sum(s.experiencer != "patient" for s in states.values()),
    }
