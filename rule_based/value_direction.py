"""The direction of a laboratory value or vital sign between two visits.

The flag that the note prints after a value (low, high or normal) decides: a value that leaves the normal range is
worsening, a value that returns to it is improving, and a value that stays on one side moves by at least 5% to count.
Only labels without a stated direction are replaced; when no reading fits, the label stays.
"""
from __future__ import annotations

import re

MIN_REL_CHANGE = 0.05
ABNORMAL = {"low", "high"}
OVERRULABLE = {"persisted", "stable", "not_mentioned", "improving", "worsening"}
TYPES = {"LAB", "VITAL_SIGN"}

READING_RE = re.compile(
    r"([A-Za-z][A-Za-z \-'/]{2,60}?)\s+"
    r"([<>]?\d[\d.,/]*)\s*"
    r"[^().;\n]{0,40}?"
    r"\(\s*(low|high|normal)\b",
    re.IGNORECASE)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())).strip()


def numbers(value: str) -> list[float]:
    """'164/96' -> [164.0, 96.0];  '<0.5' -> [0.5];  '1,200' -> [1200.0]."""
    out = []
    for part in value.strip("<>.,").split("/"):
        part = part.replace(",", "").strip(".")
        try:
            out.append(float(part))
        except ValueError:
            return []
    return out


def readings_for_visit(sections: dict) -> dict:
    """{normalised result name: {"flag", "values", "raw"}} for one visit, read from the laboratory and vital-sign sections only."""
    out: dict = {}
    for head, body in sections.items():
        if not any(k in head.upper() for k in ("LABORATOR", "VITAL")):
            continue
        for m in READING_RE.finditer(body):
            name = " ".join(norm(m.group(1)).split()[-6:])
            if not name or name in out:
                continue
            out[name] = {"flag": m.group(3).lower(), "values": numbers(m.group(2)),
                         "raw": m.group(2)}
    return out


def lookup(readings: dict, concept: str):
    """The reading this concept names, or None when no result or more than one fits."""
    key = norm(concept)
    if not key:
        return None
    if key in readings:
        return readings[key]
    hits = [n for n in readings
            if n.endswith(" " + key) or key.endswith(" " + n)]
    return readings[hits[0]] if len(hits) == 1 else None


def direction(before: dict | None, after: dict | None) -> tuple[str | None, str]:
    """(label or None, reason).  None = abstain."""
    if before is None or after is None:
        return None, "no_reading"
    fb, fa = before["flag"], after["flag"]
    b_ab, a_ab = fb in ABNORMAL, fa in ABNORMAL
    if not b_ab and a_ab:
        return "worsening", "crossed_out_of_range"
    if b_ab and not a_ab:
        return "improving", "crossed_into_range"
    if not b_ab and not a_ab:
        return None, "normal_at_both"
    if fb != fa:
        return None, "opposite_sides"
    vb, va = before["values"], after["values"]
    if not vb or len(vb) != len(va):
        return None, "no_comparable_numbers"
    moves = set()
    for x, y in zip(vb, va):
        if x == 0:
            return None, "zero_baseline"
        rel = (y - x) / abs(x)
        if abs(rel) >= MIN_REL_CHANGE:
            moves.add(1 if rel > 0 else -1)
    if len(moves) != 1:
        return None, "below_threshold" if not moves else "numbers_disagree"
    rose = moves == {1}
    if fb == "high":
        return ("worsening" if rose else "improving"), "moved_within_band"
    return ("improving" if rose else "worsening"), "moved_within_band"


def lookup_any(readings: dict, names: list):
    """The reading under the first of several names of ONE concept that resolves."""
    for n in names:
        r = lookup(readings, n)
        if r is not None:
            return r
    return None


def apply(transitions: list, sections_v1: dict, sections_v2: dict,
          enabled: bool = False, names_of=None) -> tuple[list, dict]:
    """Return (transitions, stats).  enabled=False is a strict no-op."""
    if not enabled:
        return transitions, {"enabled": False, "relabelled": 0}
    r1, r2 = readings_for_visit(sections_v1), readings_for_visit(sections_v2)
    stats = {"enabled": True, "relabelled": 0, "confirmed": 0, "changes": []}
    out = []
    for t in transitions:
        t = dict(t)
        if (t.get("object_type") or "").upper() not in TYPES:
            out.append(t)
            continue
        names = [t.get("concept", "")] + sorted(names_of(t) if names_of else [])
        rb, ra = lookup_any(r1, names), lookup_any(r2, names)
        label, why = direction(rb, ra)
        stats[why] = stats.get(why, 0) + 1
        if label is None or t.get("label") not in OVERRULABLE:
            out.append(t)
            continue
        if t.get("label") == label:
            stats["confirmed"] += 1
        else:
            b, a = rb, ra
            stats["changes"].append(
                f"{t.get('concept')}: {t.get('label')} -> {label}  "
                f"[{b['raw']} {b['flag']} -> {a['raw']} {a['flag']}; {why}]")
            t["label_before_a4"] = t.get("label")
            t["label"] = label
            t["basis"] = "inferred"
            t["direction_source"] = f"A4_{why}"
            stats["relabelled"] += 1
        out.append(t)
    return out, stats
