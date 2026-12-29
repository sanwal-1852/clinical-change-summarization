"""Change sentences for procedures, from the procedure transitions of the rule-based system: procedures at the second admission only, at both admissions, or at the first only."""
from __future__ import annotations

import re
from collections import Counter, OrderedDict

import lab_changes as LC

KEPT_LABELS = ("new_onset", "persisted", "not_mentioned", "corroborated", "assessed_absent", "resolved",
               "stopped", "started")

EXAM_WORDS = {"HEENT", "GENERAL", "GEN", "CV", "CVS", "COR", "HEART", "LUNGS", "LUNG", "NECK", "ABD", "ABDOMEN",
              "EXTREMITIES", "EXT", "SKIN", "NEURO", "NEUROLOGIC", "NEUROLOGICAL", "MS", "MENTAL STATUS",
              "DTR", "GAIT", "REFLEXES", "COORDINATION", "MOTOR SYSTEM", "SENSORY SYSTEM", "GU", "ROS", "CN",
              "PULM", "RESP", "GI", "MSK", "PSYCH"}
VITAL_RX = re.compile(r"\bVITAL(S)?\b|^VS$|^BP$")
FAMILY_RX = re.compile(r"\bFAMILY HISTORY\b")
MEDLIST_RX = re.compile(r"\bMEDICATIONS?\b|^MEDS$")
CRANIAL_RX = re.compile(r"^(?:CN\b.*|[IVX]+(?:\s*[,\-]\s*[IVX]+)*)$")


def heading_norm(h: str) -> str:
    return re.sub(r"\s+", " ", (h or "").upper()).strip().rstrip(":")


def excluded_heading(h: str, W) -> str | None:
    """None when the heading is a narrative heading, else the rule that excludes it."""
    u = heading_norm(h)
    if "EXAM" in u:
        return "exam"
    if u in EXAM_WORDS or CRANIAL_RX.match(u):
        return "exam_system"
    if VITAL_RX.search(u):
        return "vitals"
    if FAMILY_RX.search(u):
        return "family_history"
    if W.is_med_list_heading(h) or MEDLIST_RX.search(u):
        return "medication_list"
    return None


def s_heading(h: str, W) -> bool:
    """Variant S: HOSPITAL COURSE-type (contains COURSE), PROCEDURES-type (heading_kind == procedure), ASSESSMENT/PLAN-type (contains ASSESSMENT or PLAN as a word, or A/P)."""
    u = heading_norm(h)
    return ("COURSE" in u or W.heading_kind(h) == "procedure"
            or bool(re.search(r"\bASSESSMENT\b|\bPLAN\b|^A/P$|^A&P$", u)))


class NarrativeIndex:
    """Per visit: is the span of an assertion on a narrative line of its section text?"""

    def __init__(self, note_visits: dict):
        self.nv = note_visits
        self.lab_lines = {}

    def on_narrative_line(self, vid: str, a: dict) -> bool:
        sec = a.get("section")
        text = self.nv[vid].get(sec)
        if text is None:
            return False
        key = (vid, sec)
        if key not in self.lab_lines:
            self.lab_lines[key] = LC.lab_line_set(text)
        labl = self.lab_lines[key]
        sf = a.get("surface_form") or ""
        cs, ce = a.get("char_start"), a.get("char_end")
        if isinstance(cs, int) and isinstance(ce, int) and text[cs:ce] == sf:
            poss = [cs]
        else:
            poss, p = [], text.find(sf) if sf else -1
            while p >= 0 and len(poss) < 20:
                poss.append(p)
                p = text.find(sf, p + 1)
        if not poss:
            return False
        return any(text.count("\n", 0, p) not in labl for p in poss)


def cluster_of(a: dict) -> str:
    return (a.get("cui") or "").strip() or "name:" + (a.get("object") or "").strip().lower()


def tcluster(t: dict) -> str:
    return (t.get("cui") or "").strip() or "name:" + re.sub(r"\s+", " ", t.get("concept") or "").strip().lower()


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def written_names(sentences: list, kind_prefixes: tuple) -> tuple:
    """Normalised names and cluster ids of the items of the sentences whose kind starts with a prefix."""
    names, clusters = set(), set()
    for s in sentences:
        if s["kind"].startswith(kind_prefixes):
            names.update(norm_name(x) for x in s["items"])
            clusters.update(s.get("clusters") or [])
    return names, clusters


KIND_PREFIX = {"proc_new": "Procedures at the second admission and not at the first: ",
               "proc_both": "Procedures at both admissions: ",
               "proc_gone": "Procedures at the first admission, not mentioned at the second: "}
KIND_OF_LABEL = {"new_onset": "proc_new", "persisted": "proc_both", "not_mentioned": "proc_gone"}


PROC_TUIS = {"T060", "T061"}


def procedure_sentences(note_visits: dict, assertions_by_visit: dict, transitions: list, W, use_s: bool,
                        skip_names: set, skip_clusters: set, max_names: int, sty: dict | None = None):
    """Returns (sentences, diag)."""
    nar = NarrativeIndex(note_visits)
    by_cluster = {"V1": {}, "V2": {}}
    for vid in ("V1", "V2"):
        for a in assertions_by_visit[vid]:
            by_cluster[vid].setdefault(cluster_of(a), []).append(a)
    rows, picked, seen = [], OrderedDict(), set()
    for t in transitions:
        if t.get("object_type") != "PROCEDURE":
            continue
        cl, name, lab = tcluster(t), clean(t.get("concept")), t.get("label")
        row = {"concept": name, "cluster": cl, "label": lab, "kept": False, "why": None}
        rows.append(row)
        if lab not in KEPT_LABELS:
            row["why"] = "label_not_kept"
            continue
        if name.lower() in W.GENERIC_NAMES:
            row["why"] = "generic_name"
            continue
        qual = {"V1": [], "V2": []}
        for vid in ("V1", "V2"):
            for a in sorted(by_cluster[vid].get(cl, []), key=lambda x: x.get("char_start") or 0):
                if (a.get("object_type") or "").upper() != "PROCEDURE":
                    continue
                if not (a.get("polarity") == "affirmed"
                        and (a.get("experiencer") or "patient").lower() == "patient"):
                    continue
                if (a.get("temporality") or "") == "historical":
                    continue
                if excluded_heading(a.get("section", ""), W):
                    continue
                if use_s and not s_heading(a.get("section", ""), W):
                    continue
                if not nar.on_narrative_line(vid, a):
                    continue
                if W.GENERIC_NAMES and clean(a.get("object", "")).lower() in W.GENERIC_NAMES:
                    continue
                if W._procedure_ok(a):
                    continue
                qual[vid].append(a)
        if not (qual["V1"] or qual["V2"]):
            row["why"] = "no_qualifying_assertion"
            continue
        cui = (t.get("cui") or "").strip()
        row["cui"] = cui
        if sty is not None:
            if not cui:
                row["why"] = "F31_no_cui"
                continue
            types = sty.get(cui)
            if not types:
                row["why"] = "F31_cui_without_semtype"
                continue
            if not (types & PROC_TUIS):
                row["why"] = "F31_semtype"
                continue
        if norm_name(name) in skip_names or cl in skip_clusters:
            row["why"] = "already_written"
            continue
        if norm_name(name) in seen:
            row["why"] = "duplicate_name"
            continue
        seen.add(norm_name(name))
        row["kept"] = True
        ev = {vid: ({"section": q[0]["section"], "sentence": clean(q[0].get("sentence", ""))} if q else None)
              for vid, q in qual.items()}
        picked.setdefault(lab, []).append({"name": name, "cluster": cl, "label": lab, "evidence": ev})
    sentences = []
    order = ["new_onset", "persisted", "not_mentioned"] + [l for l in KEPT_LABELS
                                                           if l not in ("new_onset", "persisted", "not_mentioned")]
    for lab in order:
        items = picked.get(lab, [])
        for i in range(0, len(items), max_names):
            ch = items[i:i + max_names]
            if lab in KIND_OF_LABEL:
                kind, prefix = KIND_OF_LABEL[lab], KIND_PREFIX[KIND_OF_LABEL[lab]]
            else:
                kind, prefix = "proc_other", f"Procedures ({lab}): "
            sentences.append({"kind": kind, "label": lab, "items": [x["name"] for x in ch],
                              "clusters": [x["cluster"] for x in ch],
                              "text": prefix + "; ".join(x["name"] for x in ch) + ".",
                              "evidence": {"entries": [dict(name=x["name"], **x["evidence"]) for x in ch]}})
    return sentences, {"rows": rows, "labels": dict(Counter(r["label"] for r in rows))}
