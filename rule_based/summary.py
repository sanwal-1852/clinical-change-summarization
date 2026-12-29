"""A short text of the changes since the last visit, built from the accepted changes."""
from __future__ import annotations

import collections
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from clinical_extractor import Assertion
from transitions import (
    Transition,
    NEW_ONSET, PERSISTED, WORSENING, IMPROVING, STABLE, RESOLVED, REFUTED,
    CONFIRMED, PROVISIONAL, CONTRADICTION, CORROBORATED, NOT_MENTIONED,
    ASSESSED_ABSENT, STARTED, STOPPED, DOSE_CHANGED, STATED,
)

SEC_REVIEW = "Needs review"
SEC_NEW = "New this visit"
SEC_CHANGED = "Changed"
SEC_RESOLVED = "Resolved or ruled out"
SEC_ONGOING = "Ongoing and unchanged"
SEC_ABSENT = "Pertinent negatives"
SEC_NOT_ASSESSED = "Not re-assessed this visit"

SECTION_ORDER = [SEC_REVIEW, SEC_NEW, SEC_CHANGED, SEC_RESOLVED,
                 SEC_ONGOING, SEC_ABSENT, SEC_NOT_ASSESSED]

_LABEL_SECTION = {
    CONTRADICTION: SEC_REVIEW,
    NEW_ONSET: SEC_NEW, CONFIRMED: SEC_NEW, STARTED: SEC_NEW,
    WORSENING: SEC_CHANGED, IMPROVING: SEC_CHANGED,
    DOSE_CHANGED: SEC_CHANGED, PROVISIONAL: SEC_CHANGED,
    RESOLVED: SEC_RESOLVED, REFUTED: SEC_REVIEW, STOPPED: SEC_RESOLVED,
    PERSISTED: SEC_ONGOING, STABLE: SEC_ONGOING, CORROBORATED: SEC_ONGOING,
    ASSESSED_ABSENT: SEC_ABSENT,
    NOT_MENTIONED: SEC_NOT_ASSESSED,
}

_LABEL_CUES: Dict[str, Tuple[str, ...]] = {
    NEW_ONSET:      ("new", "develop", "onset", "began", "started", "now report",
                     "presents with", "presented with", "first"),
    CONFIRMED:      ("confirm", "established", "diagnos"),
    STARTED:        ("start", "begun", "begin", "initiat", "commenc", "prescrib"),
    WORSENING:      ("worse", "worsen", "deteriorat", "progress", "increas"),
    IMPROVING:      ("improv", "better", "decreas", "responded"),
    DOSE_CHANGED:   ("dose", "titrat", "increas", "decreas", "adjust"),
    PROVISIONAL:    ("uncertain", "possible", "query", "?", "provisional", "now unclear"),
    RESOLVED:       ("resolv", "cleared", "settled", "gone", "recovered", "no longer"),
    REFUTED:        ("rule", "ruled out", "excluded", "refut", "not present", "negative"),
    STOPPED:        ("stop", "discontinu", "held", "ceased", "no longer"),
    PERSISTED:      ("ongoing", "continue", "persist", "remains", "still", "unchanged"),
    STABLE:         ("stable", "unchanged", "no change", "remains"),
    CORROBORATED:   ("known", "history of", "documented", "consistent with"),
    CONTRADICTION:  ("contradict", "no known history", "deni", "conflict",
                     "previously", "discrepan"),
    ASSESSED_ABSENT:("deni", "absent", "negative for", "not present",
                     "pertinent negative"),
    NOT_MENTIONED:  ("not re-assessed", "not mentioned", "not addressed",
                     "no update", "not documented", "not reassessed"),
}

_CITE = re.compile(r"\[T:([^\]]+)\]|\bT:([A-Za-z0-9_.:>\-]+)")


def _cited_ids(text: str) -> List[str]:
    return [a or b for a, b in _CITE.findall(text)]
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _flat(s: str) -> str:
    """Collapse whitespace. A note wraps mid-sentence, so an evidence span can contain a NEWLINE — and a claim is one LINE, so a quoted span with a newline in it tore its own bullet in two: the tail arrived uncited and the citation was read against the wrong prose."""
    return re.sub(r"\s+", " ", s).strip()


def _alias_map(transitions: Sequence[Transition]) -> Dict[int, str]:
    """id(transition) -> the SHORT ordinal the summary cites."""
    return {id(t): str(i + 1) for i, t in enumerate(transitions)}


def _phrase(t: Transition, alias: Optional[str] = None) -> str:
    """One clinician-readable clause for a transition, worded to match its label."""
    c = t.concept
    span = f' ("{_flat(t.evidence_span)}")' if t.basis == STATED and t.evidence_span else ""
    templates = {
        NEW_ONSET:     f"New {c}.",
        CONFIRMED:     f"{c} confirmed.",
        STARTED:       f"{c} started.",
        WORSENING:     f"{c} has worsened.",
        IMPROVING:     f"{c} has improved.",
        DOSE_CHANGED:  f"{c} dose changed.",
        PROVISIONAL:   f"{c} now uncertain.",
        RESOLVED:      f"{c} resolved.",
        REFUTED:       f"{c} ruled out.",
        STOPPED:       f"{c} stopped.",
        PERSISTED:     f"{c} ongoing.",
        STABLE:        f"{c} stable.",
        CORROBORATED:  f"{c} remains documented (history of {c}).",
        CONTRADICTION: f"{c}: the current note denies what the record documents — needs review.",
        ASSESSED_ABSENT: f"{c} denied (pertinent negative).",
        NOT_MENTIONED: f"{c} not re-assessed this visit.",
    }
    base = templates.get(t.label, f"{c}: {t.label}.")
    flag = " ⚠ unverified concept identity" if t.join_basis == "string_only" else ""
    conflict = " ⚠ conflicting statements within the visit" if t.conflicted else ""
    cite = alias if alias is not None else t.transition_id
    return f"{base[:-1]}{span}{flag}{conflict}. [T:{cite}]"


def render_summary(transitions: Sequence[Transition],
                   include_quiet: bool = True,
                   short_ids: bool = True) -> str:
    """A deterministic, extractive interval summary.  Every sentence cites its transition.  Sections in fixed order; empty sections omitted except that the 'Not re-assessed' count is always stated (absence must be visible)."""
    if not transitions:
        return "No transitions between these visits."
    alias = _alias_map(transitions) if short_ids else {}

    def cite_of(t: Transition) -> Optional[str]:
        return alias.get(id(t)) if short_ids else None

    t0 = transitions[0]
    header = (f"Interval summary — {t0.from_visit} ({t0.from_date}) to "
              f"{t0.to_visit} ({t0.to_date})"
              + (f", {t0.interval_days} days." if t0.interval_days is not None else "."))

    buckets: Dict[str, List[Transition]] = {s: [] for s in SECTION_ORDER}
    for t in transitions:
        section = SEC_REVIEW if t.conflicted else _LABEL_SECTION.get(t.label, SEC_REVIEW)
        buckets[section].append(t)

    out = [header, ""]
    for section in SECTION_ORDER:
        rows = sorted(buckets[section], key=lambda t: t.concept)
        if not rows:
            continue
        if section == SEC_NOT_ASSESSED:
            out.append(f"{section} ({len(rows)}):")
            if include_quiet:
                for t in rows:
                    out.append(f"  • {_phrase(t, cite_of(t))}")
            else:
                names = ", ".join(sorted(t.concept for t in rows))
                cites = " ".join(f"[T:{cite_of(t) or t.transition_id}]" for t in rows)
                out.append(f"  • The following were not re-assessed this visit: "
                           f"{names}. {cites}")
            out.append("")
            continue
        out.append(f"{section}:")
        for t in rows:
            out.append(f"  • {_phrase(t, cite_of(t))}")
        out.append("")
    return "\n".join(out).rstrip()


@dataclass
class FaithReport:
    n_sentences: int = 0
    n_cited: int = 0
    uncited: List[str] = field(default_factory=list)
    dangling: List[str] = field(default_factory=list)
    label_mismatch: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)

    @property
    def cited_rate(self) -> float:
        return self.n_cited / self.n_sentences if self.n_sentences else 1.0

    @property
    def faithful(self) -> bool:
        return not (self.uncited or self.dangling or self.label_mismatch)

    def format(self) -> str:
        L = [f"sentences {self.n_sentences}, cited {self.n_cited} "
             f"({100*self.cited_rate:.0f}%)",
             f"faithful: {self.faithful}"]
        for name, items in (("UNCITED", self.uncited), ("DANGLING", self.dangling),
                            ("LABEL MISMATCH", self.label_mismatch),
                            ("MISSING (uncited transitions)", self.missing)):
            if items:
                L.append(f"  {name} ({len(items)}):")
                L += [f"    - {x}" for x in items[:8]]
        return "\n".join(L)


def _sentence_has_cue(sentence: str, label: str) -> bool:
    cues = _LABEL_CUES.get(label, ())
    s = sentence.lower()
    return any(cue in s for cue in cues) if cues else True


def check_faithfulness(summary_text: str,
                       transitions: Sequence[Transition]) -> FaithReport:
    """Verify a summary (from any source — template or LLM) against the transition table.  The table is the reference, so no gold summary is required."""
    by_id: Dict[str, Transition] = {}
    for i, t in enumerate(transitions):
        by_id[t.transition_id] = t
        by_id[str(i + 1)] = t
    rep = FaithReport()
    cited_ids: set = set()

    for claim in _claim_lines(summary_text):
        ids = _cited_ids(claim)
        prose = _CITE.sub("", claim).strip()
        if not ids:
            if _looks_like_claim(prose):
                rep.n_sentences += 1
                rep.uncited.append(prose[:80])
            continue
        rep.n_sentences += 1
        rep.n_cited += 1
        ok_label = False
        for cid in ids:
            t = by_id.get(cid)
            if t is None:
                rep.dangling.append(f"{cid} — {prose[:60]}")
                continue
            cited_ids.add(t.transition_id)
            if _sentence_has_cue(prose, t.label):
                ok_label = True
        if all(cid in by_id for cid in ids) and not ok_label:
            lbls = ", ".join(sorted({by_id[c].label for c in ids if c in by_id}))
            rep.label_mismatch.append(f"[{lbls}] not reflected in: {prose[:70]}")

    for t in transitions:
        if t.transition_id not in cited_ids:
            rep.missing.append(f"{t.concept} ({t.label})")
    return rep


def _claim_lines(summary_text: str) -> List[str]:
    """Yield one claim per bullet, and per cited sentence in a prose paragraph."""
    out: List[str] = []
    for raw in summary_text.splitlines():
        line = raw.strip()
        if not line or line.endswith(":") or _is_header(line):
            continue
        if line.startswith("•"):
            out.append(line.lstrip("•").strip())
            continue
        pos = 0
        for m in _CITE.finditer(line):
            out.append(line[pos:m.end()].strip())
            pos = m.end()
        tail = line[pos:].strip()
        if tail:
            out.append(tail)
    return out


VISIT_SECTIONS = ["Suspected, not confirmed", "Findings", "Medications",
                  "Pertinent negatives", "Presenting problems"]


def _is_header(line: str) -> bool:
    core = line.split("(")[0].strip().rstrip(":")
    return (core in SECTION_ORDER
            or core in VISIT_SECTIONS
            or line.startswith("Interval summary")
            or line.startswith("Visit summary"))


def _looks_like_claim(s: str) -> bool:
    """A claim asserts something; a bare fragment or count line does not."""
    if len(s.split()) < 2:
        return False
    return not s.lower().startswith(("not re-assessed", "sections", "n/a"))


def serialise_table(transitions: Sequence[Transition]) -> str:
    """The transition table an LLM renders.  One line per transition, cited."""
    alias = {id(t): str(i + 1) for i, t in enumerate(transitions)}
    rows = []
    for t in sorted(transitions, key=lambda t: (SECTION_ORDER.index(
            SEC_REVIEW if t.conflicted else _LABEL_SECTION.get(t.label, SEC_REVIEW)),
            t.concept)):
        span = f' | said: "{_flat(t.evidence_span)}"' if t.basis == STATED and t.evidence_span else ""
        flags = []
        if t.join_basis == "string_only":
            flags.append("UNVERIFIED_IDENTITY")
        if t.conflicted:
            flags.append("WITHIN_VISIT_CONFLICT")
        fl = f" | flags: {','.join(flags)}" if flags else ""
        rows.append(f"[T:{alias[id(t)]}] {t.concept} — {t.label} "
                    f"({t.basis}){span}{fl}")
    return "\n".join(rows)


_POLARITY_CUES: Dict[str, Tuple[str, ...]] = {
    "affirmed":     (),
    "negated":      ("no ", "not ", "deni", "denie", "absent", "negative",
                     "without", "ruled out", "excluded", "free of"),
    "uncertain":    ("possible", "probable", "suspect", "presum", "query",
                     "uncertain", "concerning for", "may ", "might ", "likely",
                     "cannot exclude", "?"),
    "hypothetical": ("if ", "should ", "would ", "in the event", "consider"),
}


def serialise_assertions(assertions: Sequence[Assertion]) -> str:
    """One line per assertion, cited by assertion_id."""
    rows = []
    for a in sorted(assertions, key=lambda x: (x.section, x.object)):
        bits = [a.polarity]
        if a.course:
            bits.append(a.course)
        if a.temporality != "current":
            bits.append(a.temporality)
        if a.experiencer != "patient":
            bits.append(f"experiencer={a.experiencer}")
        quals = ", ".join(f"{k}={v}" for k, v in sorted(a.qualifiers.items()))
        rows.append(f"[A:{a.assertion_id}] {a.object} — {' · '.join(bits)}"
                    + (f" | {quals}" if quals else "")
                    + f' | said: "{_flat(a.sentence)}"')
    return "\n".join(rows)


SYSTEM_VISIT = (
    "You are writing the clinical summary for a patient's visit. Summarise ONLY "
    "the findings listed below — do not add, infer, or omit facts.\n"
    "Write at most 200 words, grouped as: Presenting problems; Findings; "
    "Medications; Pertinent negatives.\n"
    "End EVERY sentence with the [A:id] of the finding it states.\n"
    "A finding marked `negated` MUST be reported as ABSENT, and one marked "
    "`uncertain` as SUSPECTED — never as confirmed."
)


def build_visit_prompt(assertions: Sequence[Assertion]) -> str:
    """The FIRST-VISIT user prompt: no prior visit exists, so there is no interval."""
    if not assertions:
        return ""
    return "Findings:\n" + serialise_assertions(assertions)


def render_visit_summary(assertions: Sequence[Assertion]) -> str:
    """Deterministic first-visit summary — the no-GPU fallback, fully cited."""
    if not assertions:
        return "No findings extracted from this note."
    groups: Dict[str, List[Assertion]] = collections.OrderedDict()
    for a in sorted(assertions, key=lambda x: x.object):
        if a.polarity == "negated":
            g = "Pertinent negatives"
        elif a.polarity == "uncertain":
            g = "Suspected, not confirmed"
        elif a.object_type == "MEDICATION":
            g = "Medications"
        else:
            g = "Findings"
        groups.setdefault(g, []).append(a)

    out = ["Visit summary."]
    for g in ("Suspected, not confirmed", "Findings", "Medications",
              "Pertinent negatives"):
        rows = groups.get(g)
        if not rows:
            continue
        out.append("")
        out.append(f"{g}:")
        for a in rows:
            if a.polarity == "negated":
                claim = f"{a.object} denied"
            elif a.polarity == "uncertain":
                claim = f"{a.object} suspected"
            elif a.course:
                claim = f"{a.object} — {a.course}"
            else:
                claim = f"{a.object} present"
            out.append(f"  • {claim}. [A:{a.assertion_id}]")
    return "\n".join(out)


def check_visit_faithfulness(summary_text: str,
                             assertions: Sequence[Assertion]) -> FaithReport:
    """The first-visit twin of `check_faithfulness`."""
    by_id = {a.assertion_id: a for a in assertions}
    rep = FaithReport()
    cited: set = set()

    for claim in _claim_lines(summary_text):
        ids = re.findall(r"\[A:([^\]]+)\]", claim)
        prose = re.sub(r"\[A:[^\]]+\]", "", claim).strip()
        if not ids:
            if _looks_like_claim(prose):
                rep.n_sentences += 1
                rep.uncited.append(prose[:80])
            continue
        rep.n_sentences += 1
        rep.n_cited += 1
        ok = False
        for cid in ids:
            cited.add(cid)
            a = by_id.get(cid)
            if a is None:
                rep.dangling.append(f"{cid} — {prose[:60]}")
            elif _polarity_consistent(prose, a.polarity):
                ok = True
        if all(c in by_id for c in ids) and not ok:
            pols = ", ".join(sorted({by_id[c].polarity for c in ids if c in by_id}))
            rep.label_mismatch.append(f"[{pols}] not reflected in: {prose[:70]}")

    for a in assertions:
        if a.assertion_id not in cited:
            rep.missing.append(f"{a.object} ({a.polarity})")
    return rep


def _polarity_consistent(sentence: str, polarity: str) -> bool:
    cues = _POLARITY_CUES.get(polarity, ())
    if not cues:
        s = sentence.lower()
        return not any(c in s for c in _POLARITY_CUES["negated"])
    return any(c in sentence.lower() for c in cues)


SMOOTH_SYSTEM = (
    "You are re-wording a clinical interval summary so it reads naturally.\n"
    "Each input line is ONE verified clinical fact, already ending in its "
    "citation in [T:n] form.\n\n"
    "RULES (all mandatory):\n"
    "1. Output EXACTLY one line per input line, in the SAME order.\n"
    "2. Keep each line's [T:n] citation EXACTLY as given, at the end of the line.\n"
    "3. Do NOT merge lines, drop lines, add lines, or add any clinical fact.\n"
    "4. Preserve the meaning exactly. A resolved problem must not read as "
    "ongoing; a worsening one must not read as improving.\n"
    "5. Re-word only: make each line fluent clinical prose. Do not editorialise."
)


@dataclass
class SmoothReport:
    """What the model was allowed to change, and what was reverted."""
    n_units: int = 0
    n_smoothed: int = 0
    reverted: List[str] = field(default_factory=list)

    @property
    def smoothed_rate(self) -> float:
        return self.n_smoothed / self.n_units if self.n_units else 1.0

    def format(self) -> str:
        L = [f"re-worded {self.n_smoothed}/{self.n_units} lines "
             f"({100*self.smoothed_rate:.0f}%); "
             f"{len(self.reverted)} reverted to the deterministic wording"]
        L += [f"    - {r}" for r in self.reverted[:6]]
        return "\n".join(L)


def _smooth_units(transitions: Sequence[Transition]
                  ) -> List[Tuple[str, Transition]]:
    """(alias, transition) for the rows worth re-wording, in display order."""
    alias = _alias_map(transitions)
    rows = [t for t in transitions if t.label != NOT_MENTIONED]
    rows.sort(key=lambda t: (SECTION_ORDER.index(
        SEC_REVIEW if t.conflicted else _LABEL_SECTION.get(t.label, SEC_REVIEW)),
        t.concept))
    return [(alias[id(t)], t) for t in rows]


def build_smooth_prompt(transitions: Sequence[Transition]) -> Tuple[str, str]:
    """(system, user) — the already-cited deterministic lines, for re-wording."""
    units = _smooth_units(transitions)
    if not units:
        return SMOOTH_SYSTEM, ""
    return SMOOTH_SYSTEM, "\n".join(_phrase(t, a) for a, t in units)


def _smoothed_by_alias(text: str) -> Dict[str, str]:
    """alias -> the model's prose for it, keyed by the citation it kept."""
    out: Dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip().lstrip("•-* ").strip()
        if not line:
            continue
        ids = _cited_ids(line)
        if len(ids) != 1:
            continue
        prose = _CITE.sub("", line).strip()
        if prose:
            out[ids[0]] = prose
    return out


def assemble_smoothed(transitions: Sequence[Transition],
                      llm_text: str) -> Tuple[str, SmoothReport]:
    """Assemble the final summary from the model's re-wording — verifying each line."""
    rep = SmoothReport()
    if not transitions:
        return render_summary(transitions), rep

    got = _smoothed_by_alias(llm_text or "")
    alias = _alias_map(transitions)
    buckets: Dict[str, List[str]] = {s: [] for s in SECTION_ORDER}

    for a, t in _smooth_units(transitions):
        rep.n_units += 1
        section = SEC_REVIEW if t.conflicted else _LABEL_SECTION.get(t.label, SEC_REVIEW)
        prose = got.get(a)
        if prose is None:
            rep.reverted.append(f"[T:{a}] {t.concept}: model returned no line")
        elif not _sentence_has_cue(prose, t.label):
            rep.reverted.append(
                f"[T:{a}] {t.concept}: re-wording lost the `{t.label}` meaning "
                f"— {prose[:44]!r}")
        else:
            rep.n_smoothed += 1
            buckets[section].append(f"  • {prose.rstrip('.')}. [T:{a}]")
            continue
        buckets[section].append(f"  • {_phrase(t, a)}")

    t0 = transitions[0]
    out = [f"Interval summary — {t0.from_visit} ({t0.from_date}) to "
           f"{t0.to_visit} ({t0.to_date})"
           + (f", {t0.interval_days} days." if t0.interval_days is not None else "."),
           ""]
    for section in SECTION_ORDER:
        if not buckets[section]:
            continue
        out.append(f"{section}:")
        out.extend(buckets[section])
        out.append("")

    quiet = [t for t in transitions if t.label == NOT_MENTIONED]
    if quiet:
        names = ", ".join(sorted(t.concept for t in quiet))
        cites = " ".join(f"[T:{alias[id(t)]}]" for t in quiet)
        out.append(f"{SEC_NOT_ASSESSED} ({len(quiet)}):")
        out.append(f"  • The following were not re-assessed this visit: "
                   f"{names}. {cites}")
    return "\n".join(out).rstrip(), rep


def smooth_summary(transitions: Sequence[Transition],
                   generate) -> Tuple[str, SmoothReport]:
    """The deterministic summary, re-worded by `generate` wherever that is SAFE."""
    if not transitions:
        return render_summary(transitions), SmoothReport()
    system, user = build_smooth_prompt(transitions)
    text = ""
    err = ""
    if user:
        try:
            text = generate(system, user) or ""
        except Exception as e:
            err = f"generator failed: {e}"
    out, rep = assemble_smoothed(transitions, text)
    if err:
        rep.reverted.insert(0, err)
    return out, rep


def build_prompt(transitions: Sequence[Transition], max_words: int = 200) -> str:
    """The instruction and serialised table for an abstractive summariser.  Raw note text is deliberately absent: the model may use ONLY the transitions, and MUST cite each with its [T:id], so `check_faithfulness` can verify the output."""
    if not transitions:
        return ""
    t0 = transitions[0]
    return (
        "You are writing the interval note for a follow-up visit. Summarise ONLY "
        "the clinical transitions listed below — do not add, infer, or omit facts. "
        "Write at most "
        f"{max_words} words, grouped as: New this visit; Changed; Resolved or "
        "ruled out; Ongoing; Needs review. End EVERY sentence with the [T:id] of "
        "the transition it states. Do not merge transitions with different ids "
        "into one citation.\n\n"
        f"Interval: {t0.from_date} to {t0.to_date}"
        + (f" ({t0.interval_days} days)." if t0.interval_days is not None else ".")
        + "\n\nTransitions:\n"
        + serialise_table(transitions)
    )
