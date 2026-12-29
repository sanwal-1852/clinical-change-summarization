"""Answers to template questions from the patient knowledge graph; the answer is 'not stated' when the graph has no evidence."""
from __future__ import annotations

import collections
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Sequence

from kg_builder import (PatientGraph, CONCEPT, VALUE, VISIT, SAME_AS,
                        ASSERTED_IN, CO_SENTENCE, OF_PATIENT)
from transitions import ALL_LABELS, CHANGE_LABELS, QUIET_LABELS

ANSWERED = "answered"
NOT_STATED = "not_stated"
UNCERTAIN = "uncertain"

_CHANGE = tuple(l for l in ALL_LABELS if l in CHANGE_LABELS
                or l in ("new_onset", "started", "assessed_absent"))


@dataclass
class Evidence:
    text: str
    section: str = ""
    visit_id: str = ""
    char_start: int = -1
    char_end: int = -1
    basis: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Answer:
    question: str
    status: str
    claim: str = ""
    items: List[dict] = field(default_factory=list)
    evidence: List[Evidence] = field(default_factory=list)
    caveats: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["evidence"] = [e.to_dict() for e in self.evidence]
        return d


def _concepts(g: PatientGraph) -> Dict[str, dict]:
    return {n.id: n.attrs | {"label": n.label}
            for n in g.nodes.values() if n.kind == CONCEPT}


def _visits(g: PatientGraph) -> List[str]:
    vs = [(n.attrs.get("visit_date", ""), n.attrs.get("visit_id", ""))
          for n in g.nodes.values() if n.kind == VISIT]
    return [v for _, v in sorted(vs)]


def _assertion_evidence(g: PatientGraph, cid: str) -> List[Evidence]:
    """The note text behind a concept, from its assertion edges."""
    out, seen = [], set()
    for e in g.edges:
        if e.dst != cid or "assertion_id" not in e.attrs:
            continue
        s = e.attrs.get("sentence") or e.attrs.get("surface_form") or ""
        if not s or s in seen:
            continue
        seen.add(s)
        out.append(Evidence(text=s, section=e.attrs.get("section", ""),
                            visit_id=e.attrs.get("visit_id", ""),
                            char_start=e.attrs.get("char_start", -1),
                            char_end=e.attrs.get("char_end", -1),
                            basis="stated"))
    return out


def _find(g: PatientGraph, term: str) -> List[str]:
    """Concepts whose display name or a recorded surface form matches `term`."""
    t = term.strip().lower()
    hits = []
    for n in g.nodes.values():
        if n.kind != CONCEPT:
            continue
        names = [n.label.lower()] + [s.lower() for s in
                                     (n.attrs.get("surface_forms") or [])]
        if any(t == nm or f" {t} " in f" {nm} " for nm in names):
            hits.append(n.id)
    return hits


def what_changed(g: PatientGraph, include_quiet: bool = False) -> Answer:
    """ "What changed between the visits?" """
    vs = _visits(g)
    q = f"What changed between {vs[0]} and {vs[-1]}?" if len(vs) > 1 \
        else "What changed between the visits?"
    if len(vs) < 2:
        return Answer(q, NOT_STATED,
                      caveats=["only one visit is on record — nothing to diff"])

    concepts = _concepts(g)
    wanted = set(ALL_LABELS) if include_quiet else set(_CHANGE)
    items, ev, weak = [], [], 0
    for e in g.edges:
        if e.kind not in wanted or "transition_id" not in e.attrs:
            continue
        c = concepts.get(e.dst) or concepts.get(e.src) or {}
        inferred = (e.basis != "stated")
        one_sided = bool(e.attrs.get("one_sided"))
        string_only = e.attrs.get("join_basis") == "string_only"
        items.append({
            "concept": c.get("label", ""), "change": e.kind,
            "object_type": c.get("object_type", ""),
            "basis": e.basis, "confident": not (inferred or string_only),
            "copied_forward": bool(e.attrs.get("copied_forward")),
        })
        weak += int(inferred or string_only or one_sided)
        span = e.attrs.get("evidence_span")
        if span:
            ev.append(Evidence(text=span, visit_id=e.attrs.get("to_visit", ""),
                               basis=e.basis))
    if not items:
        return Answer(q, NOT_STATED,
                      caveats=["no change was recorded between these visits"])

    items.sort(key=lambda d: (not d["confident"], d["change"], d["concept"]))
    caveats = []
    if weak:
        caveats.append(f"{weak} of {len(items)} rest on inferred or "
                       f"string-only evidence and are marked not confident")
    caveats.append("changes are limited to concepts the engine detected at "
                   "both visits; anything it missed is absent, not absent-in-fact")
    return Answer(q, ANSWERED,
                  claim=f"{len(items)} changes recorded between {vs[0]} and {vs[-1]}",
                  items=items, evidence=ev[:20], caveats=caveats)


def still_on(g: PatientGraph, drug: str) -> Answer:
    """ "Is the patient still on X?" — answered from the transition on that drug."""
    q = f"Is the patient still on {drug}?"
    hits = [cid for cid in _find(g, drug)
            if (_concepts(g).get(cid, {}).get("object_type") == "MEDICATION")]
    if not hits:
        return Answer(q, NOT_STATED,
                      caveats=[f"{drug!r} is not recorded as a medication in "
                               f"either visit"])

    vs = _visits(g)
    by_label = collections.defaultdict(list)
    for e in g.edges:
        if "transition_id" in e.attrs and (e.src in hits or e.dst in hits):
            by_label[e.kind].append(e)

    for lbl, status, claim in (
            ("stopped", ANSWERED, f"No — {drug} was stopped."),
            ("started", ANSWERED, f"Yes — {drug} was started."),
            ("dose_changed", ANSWERED, f"Yes — {drug} continues, dose changed."),
            ("persisted", ANSWERED, f"Yes — {drug} continues."),
            ("corroborated", UNCERTAIN, f"{drug} is restated, not re-observed."),
            ("not_mentioned", UNCERTAIN,
             f"{drug} is not mentioned at the later visit — that is silence, "
             f"not a stop.")):
        if lbl in by_label:
            e = by_label[lbl][0]
            ev = ([Evidence(text=e.attrs["evidence_span"], basis=e.basis)]
                  if e.attrs.get("evidence_span") else
                  [x for cid in hits for x in _assertion_evidence(g, cid)][:4])
            cav = [] if e.basis == "stated" else [
                "inferred from the visit states, not stated in words"]
            return Answer(q, status, claim=claim,
                          items=[{"concept": drug, "change": lbl,
                                  "basis": e.basis}],
                          evidence=ev, caveats=cav)

    ev = [x for cid in hits for x in _assertion_evidence(g, cid)][:4]
    return Answer(q, UNCERTAIN,
                  claim=f"{drug} appears in the record but no change was computed.",
                  evidence=ev,
                  caveats=["the concept was not linked across visits, so no "
                           "conclusion about continuation is available"])


def direction(g: PatientGraph, concept: str) -> Answer:
    """ "Did X improve or worsen?" — only from the direction labels, never from comparing two numbers.  `transitions.py` reverted magnitude comparison as a negative result; the only licensed direction is the one the note itself states or the reference-range crossing the lab system flagged."""
    q = f"Did {concept} improve or worsen?"
    hits = _find(g, concept)
    if not hits:
        return Answer(q, NOT_STATED, caveats=[f"{concept!r} is not in the record"])
    for e in g.edges:
        if e.kind in ("improving", "worsening", "stable") and \
                (e.src in hits or e.dst in hits):
            ev = ([Evidence(text=e.attrs["evidence_span"], basis=e.basis)]
                  if e.attrs.get("evidence_span") else [])
            return Answer(q, ANSWERED, claim=f"{concept}: {e.kind}.",
                          items=[{"concept": concept, "change": e.kind,
                                  "basis": e.basis}], evidence=ev)
    return Answer(q, NOT_STATED,
                  claim=f"No direction is stated for {concept}.",
                  caveats=["a value may have moved, but a bare number change is "
                           "not a stated direction and this layer will not infer "
                           "one"],
                  evidence=[x for cid in hits
                            for x in _assertion_evidence(g, cid)][:4])


def ever_had(g: PatientGraph, concept: str) -> Answer:
    """ "Has the patient ever had X?" — including negations, which is the whole point: ~30% of a note's assertions are about what the patient does NOT have, and an LLM reading prose routinely answers "yes" because the words are there. Polarity is measured at .963 against human annotators."""
    q = f"Has the patient ever had {concept}?"
    hits = _find(g, concept)
    if not hits:
        return Answer(q, NOT_STATED, caveats=[f"{concept!r} is not in the record"])
    cs = _concepts(g)
    aff = [c for c in hits if cs[c].get("polarity") == "affirmed"]
    neg = [c for c in hits if cs[c].get("polarity") == "negated"]
    fam = [c for c in hits if cs[c].get("experiencer") != "patient"]
    ev = [x for c in hits for x in _assertion_evidence(g, c)][:6]
    if aff:
        cav = []
        if fam:
            cav.append(f"{len(fam)} mention(s) are about a relative, not the "
                       f"patient")
        if neg:
            cav.append("the record both affirms and denies this — conflict "
                       "surfaced, not resolved")
        return Answer(q, ANSWERED, claim=f"Yes — {concept} is recorded.",
                      items=[{"concept": cs[c]["label"],
                              "polarity": cs[c].get("polarity"),
                              "experiencer": cs[c].get("experiencer"),
                              "temporality": cs[c].get("temporality")}
                             for c in hits],
                      evidence=ev, caveats=cav)
    if neg:
        return Answer(q, ANSWERED,
                      claim=f"No — {concept} is explicitly DENIED in the record.",
                      items=[{"concept": cs[c]["label"], "polarity": "negated"}
                             for c in neg],
                      evidence=ev,
                      caveats=["an explicit denial is a positive finding of "
                               "absence, not missing data"])
    return Answer(q, UNCERTAIN, claim=f"{concept} is mentioned without a clear "
                                      f"assertion.", evidence=ev)


TEMPLATES = {
    "what_changed": what_changed,
    "still_on": still_on,
    "direction": direction,
    "ever_had": ever_had,
}
