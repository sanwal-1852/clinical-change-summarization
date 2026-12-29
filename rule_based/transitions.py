"""The comparison of two visits: one of 16 change labels for each concept, with its basis (stated or inferred) and its evidence."""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field, asdict, replace
from datetime import date
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from clinical_extractor import Assertion
from clinical_lexicon import (
    COPY_FORWARD_SECTIONS, MED_START_VERBS, MED_STOP_VERBS, RULE_OUT_LEMMAS,
)
from visit_state import (
    VisitState, build_visit_state,
    INTERVAL, PROSPECTIVE, RECAPITULATION, HYPOTHETICAL,
)

NEW_ONSET = "new_onset"
PERSISTED = "persisted"
WORSENING = "worsening"
IMPROVING = "improving"
STABLE = "stable"
RESOLVED = "resolved"
REFUTED = "refuted"
CONFIRMED = "confirmed"
PROVISIONAL = "provisional"
CONTRADICTION = "contradiction"
CORROBORATED = "corroborated"
NOT_MENTIONED = "not_mentioned"
ASSESSED_ABSENT = "assessed_absent"
STARTED = "started"
STOPPED = "stopped"
DOSE_CHANGED = "dose_changed"

STATED = "stated"
INFERRED = "inferred"

CHANGE_LABELS = frozenset({
    PERSISTED, WORSENING, IMPROVING, STABLE, RESOLVED, REFUTED,
    CONFIRMED, PROVISIONAL, CONTRADICTION, CORROBORATED, STOPPED, DOSE_CHANGED,
})

QUIET_LABELS = frozenset({PERSISTED, CORROBORATED, NOT_MENTIONED})

ALL_LABELS = (
    NEW_ONSET, PERSISTED, NOT_MENTIONED, ASSESSED_ABSENT, CORROBORATED,
    WORSENING, IMPROVING, STABLE, RESOLVED,
    STARTED, STOPPED, DOSE_CHANGED,
    PROVISIONAL, CONFIRMED, REFUTED, CONTRADICTION,
)

_PRESENT = (INTERVAL, PROSPECTIVE)
_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s.strip().lower())


def _tokens(s: str) -> set:
    return set(re.findall(r"[a-z]+", s.lower()))


@dataclass
class VisitSnapshot:
    """Everything the diff needs from one visit."""
    visit_id: str
    visit_date: str
    states: Dict[Tuple[str, str], VisitState]
    sentences_by_section: Dict[str, List[str]]


def snapshot(assertions: Sequence[Assertion], visit_id: str, visit_date: str,
             review_status: Optional[Dict[str, str]] = None) -> VisitSnapshot:
    by_section: Dict[str, List[str]] = collections.defaultdict(list)
    for a in assertions:
        if a.sentence and a.sentence not in by_section[a.section]:
            by_section[a.section].append(a.sentence)
    return VisitSnapshot(visit_id, visit_date,
                         build_visit_state(assertions, review_status),
                         dict(by_section))


@dataclass
class Transition:
    """One concept, between two visits.  Reified, reviewable, provenance-carrying."""
    transition_id: str
    patient_id: str
    from_visit: str
    to_visit: str
    from_date: str
    to_date: str
    interval_days: Optional[int]

    concept: str
    cui: str
    join_basis: str
    experiencer: str
    object_type: str

    label: str
    basis: str
    evidence_span: str = ""

    from_state: Dict[str, str] = field(default_factory=dict)
    to_state: Dict[str, str] = field(default_factory=dict)

    copied_forward: bool = False
    conflicted: bool = False
    not_relevant: bool = False
    review_status: str = "accepted"

    def to_dict(self) -> dict:
        return asdict(self)


def copied_forward_sentences(prev: VisitSnapshot, curr: VisitSnapshot) -> set:
    """Sentences in `curr` that were pasted from `prev`."""
    flagged: set = set()
    for section, curr_sents in curr.sentences_by_section.items():
        if section not in COPY_FORWARD_SECTIONS or not curr_sents:
            continue
        prior = {_norm(s) for s in prev.sentences_by_section.get(section, [])}
        dups = [s for s in curr_sents if _norm(s) in prior]
        if len(dups) >= 2 and len(dups) / len(curr_sents) >= 0.5:
            flagged.update(_norm(s) for s in dups)
    return flagged


def _is_copied(state: VisitState, flagged: set) -> bool:
    """True only when EVERY sentence testifying about this interval was pasted."""
    sents = state.interval_sentences
    return bool(sents) and all(_norm(s) in flagged for s in sents)


def _present(state: Optional[VisitState], copied: bool = False) -> bool:
    """Does this state testify about its own visit?"""
    if state is None:
        return False
    if copied:
        return False
    return state.state_basis in _PRESENT


_RULE_OUT_SURFACE = tuple(sorted(
    {l for l in RULE_OUT_LEMMAS} | {"excluded", "ruled out", "ruled-out"}))


def _is_rule_out(sentence: str) -> bool:
    s = (sentence or "").lower()
    return any(w in s for w in _RULE_OUT_SURFACE)


def _order_verb(state: VisitState, verbs: frozenset) -> str:
    """The sentence that carries a start/stop order for this concept, if any."""
    for s in state.interval_sentences or [state.sentence]:
        if _tokens(s) & verbs:
            return s
    return ""


def _classify(prev: Optional[VisitState], curr: Optional[VisitState],
              copied: bool) -> Tuple[str, str, str]:
    """Return (label, basis, evidence_span)."""
    was_present = _present(prev)
    is_present = _present(curr, copied)
    was_known = prev is not None and prev.polarity == "affirmed"

    if not is_present:
        if curr is not None and curr.state_basis == RECAPITULATION:
            if curr.polarity == "negated" and was_present and prev.polarity == "affirmed":
                return CONTRADICTION, STATED, curr.sentence
            if curr.polarity == "affirmed" and was_known:
                return CORROBORATED, INFERRED, ""

        if (curr is None and prev is not None
                and prev.polarity == "affirmed"
                and prev.object_type == "MEDICATION"
                and "DISCHARGE MEDICATIONS" in prev.sections
                and len(prev.sections) >= 2):
            return STOPPED, INFERRED, ""

        return NOT_MENTIONED, INFERRED, ""

    if not was_present:
        if curr.polarity == "negated":
            return ASSESSED_ABSENT, STATED, curr.sentence
        if curr.course == RESOLVED:
            return RESOLVED, STATED, curr.sentence
        if curr.polarity == "uncertain":
            return PROVISIONAL, STATED, curr.sentence
        if curr.object_type == "MEDICATION":
            span = _order_verb(curr, MED_START_VERBS)
            if span:
                return STARTED, STATED, span
            if prev is not None and prev.polarity == "affirmed":
                return PERSISTED, INFERRED, ""
            return STARTED, INFERRED, ""
        return NEW_ONSET, INFERRED, ""

    if curr.course == RESOLVED:
        return RESOLVED, STATED, curr.sentence

    if curr.polarity == "negated":
        if prev.polarity == "uncertain":
            return REFUTED, STATED, curr.sentence
        if prev.polarity == "affirmed":
            if _is_rule_out(curr.sentence):
                return REFUTED, STATED, curr.sentence
            return ASSESSED_ABSENT, STATED, curr.sentence
        return ASSESSED_ABSENT, STATED, curr.sentence

    if curr.polarity == "uncertain":
        return PROVISIONAL, STATED, curr.sentence

    if prev.polarity == "uncertain":
        return CONFIRMED, INFERRED, ""
    if prev.polarity == "negated":
        return NEW_ONSET, INFERRED, ""

    if curr.object_type == "MEDICATION":
        span = _order_verb(curr, MED_STOP_VERBS)
        if span:
            return STOPPED, STATED, span
    if curr.course in (WORSENING, IMPROVING, STABLE):
        return curr.course, STATED, curr.sentence

    if curr.object_type == "MEDICATION":
        prev_dose, curr_dose = prev.qualifiers.get("dose"), curr.qualifiers.get("dose")
        if prev_dose and curr_dose and prev_dose != curr_dose:
            return DOSE_CHANGED, STATED, curr.sentence

    if curr.object_type in ("LAB", "VITAL_SIGN"):
        prev_val, curr_val = prev.qualifiers.get("value"), curr.qualifiers.get("value")
        if prev_val and curr_val:
            prev_abn = prev.qualifiers.get("abnormal") == "true"
            curr_abn = curr.qualifiers.get("abnormal") == "true"
            if prev_abn != curr_abn:
                return (WORSENING if curr_abn else IMPROVING), STATED, curr.sentence

    return PERSISTED, INFERRED, ""


def _interval_days(a: str, b: str) -> Optional[int]:
    try:
        return (date.fromisoformat(b) - date.fromisoformat(a)).days
    except (ValueError, TypeError):
        return None


def _is_specialisation(general: str, specific: str) -> bool:
    """Is `specific` the same concept as `general`, with a modifier bolted on?"""
    g, s = general.strip().lower(), specific.strip().lower()
    if len(g) < 4 or g == s:
        return False
    return s.endswith(" " + g)


def _reconcile_specialisations(prev: Dict, curr: Dict) -> Tuple[Dict, Dict]:
    """Join a concept seen at ONE visit to its specialisation seen at the OTHER."""
    prev, curr = dict(prev), dict(curr)
    only_prev = set(prev) - set(curr)
    only_curr = set(curr) - set(prev)

    for pk in sorted(only_prev):
        p = prev[pk]
        cands = [ck for ck in sorted(only_curr)
                 if ck[0] == pk[0]
                 and curr[ck].object_type == p.object_type
                 and (_is_specialisation(p.concept, curr[ck].concept)
                      or _is_specialisation(curr[ck].concept, p.concept))]
        if len(cands) != 1:
            continue
        ck = cands[0]
        c = curr[ck]
        specific = (c if len(c.concept) >= len(p.concept) else p)

        merged_prev = replace(p, concept=specific.concept, cui=specific.cui,
                              join_basis="string_only")
        merged_curr = replace(c, concept=specific.concept, cui=specific.cui,
                              join_basis="string_only")
        del prev[pk]
        prev[ck] = merged_prev
        curr[ck] = merged_curr
        only_curr.discard(ck)

    return prev, curr


def _is_record_only(*states: Optional[VisitState]) -> bool:
    """RECORD METADATA, not an interval event — emits NO transition."""
    live = [s for s in states if s is not None]
    if not live:
        return False
    if any(s.object_type == "ALLERGY" for s in live):
        return True
    if all(s.experiencer == "family" for s in live):
        return True
    secs = {sec for s in live for sec in (s.sections or [])}
    return bool(secs) and all("PAST SURGICAL" in sec.upper() for sec in secs)


def diff_visits(prev: VisitSnapshot, curr: VisitSnapshot,
                patient_id: str = "") -> List[Transition]:
    """Every concept seen at either visit produces exactly one Transition."""
    days = _interval_days(prev.visit_date, curr.visit_date)
    if days is not None and days <= 0:
        raise ValueError(
            f"visit dates are not increasing: {prev.visit_id}={prev.visit_date} "
            f"-> {curr.visit_id}={curr.visit_date}.  A backwards interval inverts "
            f"every transition — `worsening` would be reported as `improving` — "
            f"and nothing would crash.")

    flagged = copied_forward_sentences(prev, curr)
    prev_states, curr_states = _reconcile_specialisations(prev.states, curr.states)
    out: List[Transition] = []

    for key in sorted(set(prev_states) | set(curr_states)):
        p, c = prev_states.get(key), curr_states.get(key)
        if _is_record_only(p, c):
            continue
        copied = bool(c) and _is_copied(c, flagged)
        label, basis, span = _classify(p, c, copied)
        ref = c or p

        out.append(Transition(
            transition_id=f"{patient_id}:{prev.visit_id}->{curr.visit_id}:{key[0]}:{key[1]}",
            patient_id=patient_id,
            from_visit=prev.visit_id, to_visit=curr.visit_id,
            from_date=prev.visit_date, to_date=curr.visit_date,
            interval_days=days,
            concept=ref.concept, cui=ref.cui, join_basis=ref.join_basis,
            experiencer=ref.experiencer, object_type=ref.object_type,
            label=label, basis=basis, evidence_span=span if basis == STATED else "",
            from_state=_compact(p), to_state=_compact(c),
            copied_forward=copied,
            conflicted=bool(c and c.conflicted),
            not_relevant=bool((c or p).not_relevant),
        ))
    return out


def _compact(s: Optional[VisitState]) -> Dict[str, str]:
    if s is None:
        return {}
    return {"polarity": s.polarity, "course": s.course,
            "state_basis": s.state_basis, "temporality": s.temporality}


def summarise(transitions: Sequence[Transition]) -> dict:
    """Counts a caller can print.  Degradation must be visible."""
    return {
        "transitions": len(transitions),
        "by_label": dict(collections.Counter(t.label for t in transitions)),
        "by_basis": dict(collections.Counter(t.basis for t in transitions)),
        "copied_forward": sum(t.copied_forward for t in transitions),
        "string_only": sum(t.join_basis == "string_only" for t in transitions),
        "conflicted": sum(t.conflicted for t in transitions),
    }
