"""Stated stability: a persisted concept becomes stable when a clause of the second note names it and says that it is
unchanged or well controlled, and does not speak about its treatment.
"""
from __future__ import annotations

import re

CUE = re.compile(
    r"\b(unchanged|stable|steady|well[- ]controlled|not changed|no change|no different|"
    r"as before|the same as|to the same degree)\b", re.I)
NEGATED = re.compile(
    r"\b(not|never|no longer|less|poorly|un|in)[- ]?(?:been |yet |very |so |as )?"
    r"(stable|steady|well[- ]controlled)\b|\bunstable\b", re.I)
ABOUT_TREATMENT = re.compile(
    r"\b(dose|doses|dosing|regimen|treatment|medication|medications|therapy|tablets?|"
    r"prescription|plan|management)\b[^.;:]{0,30}\b(unchanged|not changed|no change|the same)\b|"
    r"\b(unchanged|same|stable)\s+(dose|doses|regimen|treatment|medication|therapy)\b", re.I)
BOUNDARY = re.compile(r";|:|,\s+(?:and|but|with|while|whereas|although|though)\s+|"
                      r"\s+(?:but|while|whereas|although|though)\s+", re.I)
SKIP_TYPES = {"MEDICATION"}


def clauses(sentence: str) -> list[str]:
    return [c for c in BOUNDARY.split(sentence or "") if c and c.strip()]


def stated_stable(sentence: str, names: list[str]) -> bool:
    """True when a clause of the sentence names the concept and says it is unchanged."""
    for c in clauses(sentence):
        low = c.lower()
        hit = [n for n in names if n and n.lower() in low]
        if not hit:
            continue
        rest = low
        for n in sorted(hit, key=len, reverse=True):
            rest = rest.replace(n.lower(), " ")
        if NEGATED.search(rest) or ABOUT_TREATMENT.search(rest):
            continue
        if CUE.search(rest):
            return True
    return False


def apply(transitions: list, per_visit: dict, enabled: bool = True) -> tuple[list, dict]:
    stats = {"candidates": 0, "changed": 0, "rows": []}
    if not enabled:
        return transitions, stats
    by_cui: dict = {}
    for a in per_visit.get("V2", []):
        if (a.get("polarity") or "") != "affirmed":
            continue
        if (a.get("experiencer") or "patient") != "patient":
            continue
        by_cui.setdefault(a.get("cui") or "", []).append(a)
    out = []
    for t in transitions:
        t = dict(t)
        if ((t.get("label") or "").lower() == "persisted"
                and (t.get("object_type") or "").upper() not in SKIP_TYPES
                and (t.get("experiencer") or "patient") == "patient" and t.get("cui")):
            stats["candidates"] += 1
            for a in by_cui.get(t["cui"], []):
                names = [x for x in (a.get("surface_form"), a.get("object")) if x]
                if stated_stable(a.get("sentence") or "", names):
                    t["label"] = "STABLE" if (t.get("label") or "").isupper() else "stable"
                    t["basis"] = "stated"
                    t["evidence_span"] = a.get("sentence") or ""
                    stats["changed"] += 1
                    stats["rows"].append((t.get("concept"), a.get("sentence")))
                    break
        out.append(t)
    return out, stats
