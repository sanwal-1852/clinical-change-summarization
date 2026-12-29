"""Change sentences for imaging and test findings, from the finding and disease transitions that are stated in test sections of the notes."""
from __future__ import annotations

import re
from collections import Counter, OrderedDict

import lab_changes as LC
import procedure_changes as PC

KEPT_LABELS = ("new_onset", "persisted", "worsening", "improving", "resolved", "assessed_absent", "not_mentioned",
               "stable", "provisional", "confirmed", "refuted")
TEST_WORDS = ["CT", "CTA", "MRI", "MRA", "CXR", "X-RAY", "XRAY", "RADIOGRAPH", "VIEW", "ULTRASOUND", "US", "DUPLEX",
              "ECHO", "TTE", "TEE", "EEG", "EMG", "EKG", "ECG", "FINDINGS", "IMPRESSION", "STUDY",
              "U/S", "IMAGING", "IMPRESSIONS", "NCHCT", "MR"]
FIND_TUIS = {"T047", "T191", "T046", "T019", "T020", "T190", "T037", "T184"}
NORMAL_RX = re.compile(r"normal limits|unremarkable|(?:^|\s)normal$", re.I)
AFFIRM_LABELS_V2 = ("new_onset", "persisted", "worsening", "improving", "stable", "provisional", "confirmed")
V1_LABELS = ("not_mentioned", "resolved", "refuted")
TEST_RX = re.compile(r"(?<![A-Z0-9])(?:" + "|".join(re.escape(w) for w in TEST_WORDS) + r")(?![A-Z0-9])")
KIND_PREFIX = {"find_new": "Findings on tests at the second admission and not at the first: ",
               "find_both": "Findings on tests at both admissions: "}
KIND_OF_LABEL = {"new_onset": "find_new", "persisted": "find_both"}


def is_test_heading(h: str) -> bool:
    return bool(TEST_RX.search(PC.heading_norm(h)))


def finding_sentences(note_visits: dict, assertions_by_visit: dict, transitions: list, W, use_t: bool,
                      skip_names: set, skip_clusters: set, max_names: int, sty: dict | None = None):
    nar = PC.NarrativeIndex(note_visits)
    in_test = {"V1": {}, "V2": {}}
    cuis, names = set(), set()
    for vid in ("V1", "V2"):
        for a in sorted(assertions_by_visit[vid], key=lambda x: x.get("char_start") or 0):
            if is_test_heading(a.get("section", "")):
                in_test[vid].setdefault(PC.cluster_of(a), []).append(a)
            elif nar.on_narrative_line(vid, a):
                c = (a.get("cui") or "").strip()
                if c:
                    cuis.add(c)
                o = (a.get("object") or "").strip().lower()
                if o and LC.n_letters(o) >= 4:
                    names.add(o)
    rows, picked, seen = [], OrderedDict(), set()
    for t in transitions:
        if t.get("object_type") not in ("FINDING", "DISEASE"):
            continue
        cl, name, lab = PC.tcluster(t), PC.clean(t.get("concept")), t.get("label")
        cui = (t.get("cui") or "").strip()
        ev_a = {vid: in_test[vid].get(cl, []) for vid in ("V1", "V2")}
        if not (ev_a["V1"] or ev_a["V2"]):
            continue
        row = {"concept": name, "cluster": cl, "label": lab, "object_type": t["object_type"], "kept": False,
               "why": None}
        rows.append(row)
        if lab not in KEPT_LABELS:
            row["why"] = "label_not_kept"
            continue
        if name.lower() in W.GENERIC_NAMES:
            row["why"] = "generic_name"
            continue
        r = W.fragment_reason({"name": name, "sentence": "", "kind": "finding", "clusters": [cl], "cluster": cl})
        if r:
            row["why"] = "fragment:" + r
            continue
        if LC.n_letters(name) <= 3 and not cui:
            row["why"] = "short_no_cui"
            continue
        short = LC.n_letters(name) <= 3
        if sty is not None:
            fails = []
            if lab != "assessed_absent":
                vis = "V1" if lab in V1_LABELS else "V2"
                aff = [a for a in ev_a[vis] if a.get("polarity") == "affirmed"]
                if not aff:
                    fails.append("F41_polarity")
                else:
                    ev_a = dict(ev_a, **{vis: aff})
            types = sty.get(cui) if cui else None
            if not cui:
                fails.append("F41_type_no_cui")
            elif not types:
                fails.append("F41_type_cui_without_semtype")
            elif not (types & FIND_TUIS):
                fails.append("F41_type")
            if NORMAL_RX.search(name.strip()):
                fails.append("F41_name_normal")
            row["f41_fails"] = fails
            if fails:
                row["why"] = fails[0]
                continue
        if use_t:
            named = bool(cui and cui in cuis) or (not short and LC.n_letters(name) >= 4 and name.lower() in names)
            if not named:
                row["why"] = "T_not_named_in_narrative"
                continue
        if PC.norm_name(name) in skip_names or cl in skip_clusters:
            row["why"] = "already_written"
            continue
        if PC.norm_name(name) in seen:
            row["why"] = "duplicate_name"
            continue
        seen.add(PC.norm_name(name))
        row["kept"] = True
        ev = {vid: ({"section": q[0]["section"], "sentence": PC.clean(q[0].get("sentence", ""))} if q else None)
              for vid, q in ev_a.items()}
        picked.setdefault(lab, []).append({"name": name, "cluster": cl, "label": lab, "evidence": ev})
    sentences = []
    order = ["new_onset", "persisted"] + [l for l in KEPT_LABELS if l not in ("new_onset", "persisted")]
    for lab in order:
        items = picked.get(lab, [])
        for i in range(0, len(items), max_names):
            ch = items[i:i + max_names]
            if lab in KIND_OF_LABEL:
                kind, prefix = KIND_OF_LABEL[lab], KIND_PREFIX[KIND_OF_LABEL[lab]]
            else:
                kind, prefix = "find_other", f"Findings on tests ({lab}): "
            sentences.append({"kind": kind, "label": lab, "items": [x["name"] for x in ch],
                              "clusters": [x["cluster"] for x in ch],
                              "text": prefix + "; ".join(x["name"] for x in ch) + ".",
                              "evidence": {"entries": [dict(name=x["name"], **x["evidence"]) for x in ch]}})
    return sentences, {"rows": rows}
