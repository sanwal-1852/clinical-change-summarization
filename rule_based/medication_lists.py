"""Medication changes from the two discharge medication lists.

A drug on the first list and not on the second is stopped, a drug on the second list only is started, and a drug on
both lists with another dose of the same unit has its dose changed. A drug whose dose appears among the drugs of the
other list is left alone, because it is probably the same drug under another name.
"""
from __future__ import annotations

import re

STOP_REPLACES = {"not_mentioned", "assessed_absent"}
START_REPLACES = {"persisted", "new_onset"}
DOSE_REPLACES = {"persisted", "stable", "not_mentioned"}
LIST_SECTIONS = ("DISCHARGE MEDICATIONS", "MEDICATIONS")


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())).strip()


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _dose(a: dict):
    q = a.get("qualifiers") or {}
    val = _num(q.get("dose"))
    if val is None:
        return None
    unit = q.get("unit")
    return (val, (str(unit).lower() if unit not in (None, "None", "") else ""))


def med_list(assertions: list, canon) -> list | None:
    """The entries of the visit's medication list, or None when the visit has no medication-list section.  An entry is {"ids": set, "dose": (value, unit) or None, "name": str}."""
    by_sec: dict[str, list] = {}
    for a in assertions:
        sec = canon(a.get("section", ""))
        if sec in LIST_SECTIONS:
            by_sec.setdefault(sec, []).append(a)
    if not by_sec:
        return None
    rows = by_sec[next(s for s in LIST_SECTIONS if s in by_sec)]
    meds = [a for a in rows if (a.get("object_type") or "").upper() == "MEDICATION"
            and (a.get("polarity") or "affirmed") == "affirmed"]
    first = {}
    for a in meds:
        k = a.get("sentence", "")
        if k not in first or a.get("char_start", 0) < first[k].get("char_start", 0):
            first[k] = a
    entries = []
    for a in meds:
        dose = _dose(a)
        if first.get(a.get("sentence", "")) is not a and dose is None:
            continue
        ids = {("name", norm(a.get("object", "")))}
        cui = (a.get("cui") or "").strip()
        if cui:
            ids.add(("cui", cui))
        entries.append({"ids": ids, "dose": dose, "name": a.get("object", "")})
    return entries


def _find(entries: list, ids: set):
    return next((e for e in entries if e["ids"] & ids), None)


def apply(transitions: list, per_visit: dict, canon, enabled: bool = False) -> tuple[list, dict]:
    """per_visit: {"V1": [assertions], "V2": [assertions]}.  OFF = strict no-op."""
    if not enabled:
        return transitions, {"enabled": False, "relabelled": 0}
    l1, l2 = med_list(per_visit.get("V1", []), canon), med_list(per_visit.get("V2", []), canon)
    stats = {"enabled": True, "relabelled": 0, "changes": [], "rename_guard": [],
             "has_list_v1": l1 is not None, "has_list_v2": l2 is not None}
    if l1 is None or l2 is None:
        return transitions, stats
    dropped = [e for e in l1 if _find(l2, e["ids"]) is None]
    new = [e for e in l2 if _find(l1, e["ids"]) is None]
    dropped_doses = {e["dose"] for e in dropped}
    new_doses = {e["dose"] for e in new}
    out = []
    for t in transitions:
        t = dict(t)
        if (t.get("object_type") or "").upper() != "MEDICATION":
            out.append(t)
            continue
        ids = {("name", norm(t.get("concept", "")))}
        if (t.get("cui") or "").strip():
            ids.add(("cui", t["cui"].strip()))
        e1, e2 = _find(l1, ids), _find(l2, ids)
        label, new_label, extra = t.get("label"), None, ""
        if e1 and not e2 and label in STOP_REPLACES:
            if e1["dose"] in new_doses:
                stats["rename_guard"].append(f"{t.get('concept')} (dropped)")
            else:
                new_label = "stopped"
        elif e2 and not e1 and label in START_REPLACES:
            if e2["dose"] in dropped_doses:
                stats["rename_guard"].append(f"{t.get('concept')} (new)")
            else:
                new_label = "started"
        elif e1 and e2 and label in DOSE_REPLACES:
            d1, d2 = e1["dose"], e2["dose"]
            if d1 and d2 and d1[1] == d2[1] and d1[0] != d2[0]:
                new_label = "dose_changed"
                extra = f"  [{d1[0]:g} -> {d2[0]:g} {d1[1]}]"
                t["dose_from"], t["dose_to"] = f"{d1[0]:g} {d1[1]}", f"{d2[0]:g} {d2[1]}"
        if new_label:
            stats["changes"].append(f"{t.get('concept')}: {label} -> {new_label}{extra}")
            t["label_before_a5"] = label
            t["label"] = new_label
            t["basis"] = "inferred"
            t["lifecycle_source"] = "A5_medication_list"
            stats["relabelled"] += 1
        out.append(t)
    return out, stats
