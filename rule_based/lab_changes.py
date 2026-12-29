"""Change sentences for laboratory values: a value that became abnormal, got worse or better, or is abnormal at both admissions. Values are read from the lab rows and the narrative lines of the notes, and analytes are matched across the two notes by their concept."""
from __future__ import annotations

import re
from collections import Counter, OrderedDict

import clinical_extractor as CE
from clinical_typing import ConceptTyper

SELF_VALUE = CE.ClinicalExtractor._SELF_VALUE
ENGINE_FILE = CE.__file__

STAMP_RX = re.compile(r"^\s*(\d{1,2}:\d{2}\s*[AaPp][Mm])\s*")
SPECIMEN_RX = re.compile(
    r"^(?P<spec>(?:BLOOD|URINE|ASCITES|PLEURAL|PERITONEAL|CEREBROSPINAL|CSF|SPUTUM|BRONCHOALVEOLAR|"
    r"JOINT|STOOL|OTHER BODY FLUID|BODY FLUID)(?:[ ;]+(?:FLUID|SPINAL|LAVAGE))*)(?=\s|$)\s*")
SPECIMEN_NORM = {"CEREBROSPINAL": "CSF", "OTHER BODY FLUID": "BODY FLUID"}

TOKEN_RX = re.compile(
    r"(?<![A-Za-z0-9\-])(?P<name>[A-Za-z][A-Za-z0-9()/.% ]*?)-(?P<cmp>[<>]=?)?(?P<val>\d+(?:\.\d+)?)"
    r"(?P<flag>[*#]*)(?=\s|$|,)")
CATEG_RX = re.compile(r"(?<![A-Za-z0-9\-])[A-Za-z][A-Za-z0-9()/.% ]*?-[A-Za-z][A-Za-z]*[*#]*(?=\s|$|,)")
TEXT_RX = re.compile(r"(?<![A-Za-z0-9\-])(?P<name>[A-Za-z][A-Za-z0-9]{1,9})[\s\-]\s?(?P<val>\d+(?:\.\d+)?)"
                     r"(?P<flag>[*#]*)(?![0-9A-Za-z/%])")
STOP_NAMES = {"the", "and", "day", "days", "age", "year", "mg", "ml", "po", "iv", "bid", "tid", "qd",
              "to", "of", "at", "in", "on", "for", "mm", "cm", "kg", "bp", "hr"}


def name_key(s: str) -> str:
    """Key of a surface name for the engine-output lookup: lower case, no space, no dot."""
    return re.sub(r"[\s.]", "", (s or "").lower())


def _mk_value(visit, section, li, line_off, m, name, specimen, basis, stamp, kind):
    tok = m.group(0)
    start, end = line_off + m.start(), line_off + m.end()
    nm = name.strip()
    number = m.group("val")
    ent_text = f"{nm}-{m.group('cmp') or ''}{number}" if kind == "row" else m.group(0).rstrip("*#")
    sv = SELF_VALUE.search(ent_text) if kind == "row" else None
    value = sv.group("value") if sv else number
    flag = (m.group("flag") or "")[:1]
    return {"visit": visit, "section": section, "line": li, "start": start, "end": end,
            "token": (nm + "-" + (m.group("cmp") or "") + number + (m.group("flag") or "")) if kind == "row"
            else tok,
            "name": nm, "value": value, "abnormal": flag == "*", "specimen": specimen,
            "basis": basis, "stamp": stamp, "kind": kind}


def read_values(visit: str, sections: dict, analyte_keys=None) -> list:
    """Every lab value of one visit (a) with its specimen (b).  `analyte_keys` = name keys known as analytes from lab rows (to read narrative values such as "Hct 28")."""
    out = []
    for section, text in sections.items():
        prev = None
        off = 0
        for li, line in enumerate(text.split("\n")):
            line_off = off
            off += len(line) + 1
            body, stamp, shift = line, None, 0
            ms = STAMP_RX.match(line)
            if ms:
                stamp, shift = ms.group(1), ms.end()
                body = line[shift:]
            spec_word = None
            mp = SPECIMEN_RX.match(body.lstrip())
            if mp:
                lead = len(body) - len(body.lstrip())
                spec_word = mp.group("spec").split()[0].split(";")[0]
                spec_word = SPECIMEN_NORM.get(spec_word, spec_word)
                shift += lead + mp.end()
                body = line[shift:]
            toks = list(TOKEN_RX.finditer(body))
            rest = CATEG_RX.sub(" ", TOKEN_RX.sub(" ", body))
            pure = not re.search(r"[A-Za-z0-9]{2,}", rest)
            has_cat = bool(CATEG_RX.search(body))
            is_row = (bool(toks) and (bool(stamp) or pure)) or \
                     (not toks and has_cat and pure and (bool(stamp) or bool(spec_word) or prev is not None))
            if is_row:
                if spec_word:
                    spec, basis = spec_word, "word"
                elif stamp:
                    spec, basis = "BLOOD", "implied_stamp"
                elif prev is not None:
                    spec, basis = prev
                    basis = "inherited"
                else:
                    spec, basis = "BLOOD", "implied_none"
                prev = (spec, basis)
                for m in toks:
                    v = _mk_value(visit, section, li, line_off + shift, m, m.group("name"), spec, basis,
                                  stamp, "row")
                    out.append(v)
                continue
            prev = None
            if analyte_keys:
                for m in TEXT_RX.finditer(line):
                    nm = m.group("name")
                    if name_key(nm) in analyte_keys and nm.lower() not in STOP_NAMES:
                        out.append(_mk_value(visit, section, li, line_off, m, nm, "text", "text", None, "text"))
    return out


def build_concept_map(assertions) -> dict:
    """name key -> (concept name, cui) from the engine's LAB assertions (a flat list of assertion dicts; one entry per surface form: the object the extractor gave, the most frequent; with a CUI preferred).  Objects that still hold the glued value ("Hct-41.5") are not used."""
    votes = {}
    for a in assertions:
        if a.get("object_type") != "LAB":
            continue
        core, _v, _u = CE.strip_measurement(a.get("surface_form") or "", compact=True)
        obj = (a.get("object") or "").strip()
        if not core or not obj or re.search(r"-\s*[<>]?\d", obj):
            continue
        votes.setdefault(name_key(core), Counter())[(obj, (a.get("cui") or "").strip())] += 1
    cmap = {}
    for k, c in votes.items():
        with_cui = [(n, x) for x, n in c.items() if x[1]]
        pool = with_cui or [(n, x) for x, n in c.items()]
        pool.sort(key=lambda t: (-t[0], t[1][0]))
        cmap[k] = pool[0][1]
    return cmap


def concept_of(name: str, cmap: dict) -> tuple:
    """(concept name, cui, tier): A = engine output for the surface, B = engine canonicalize() map, C = upper-cased surface name (no concept from the engine)."""
    k = name_key(name)
    if k in cmap:
        return cmap[k][0], cmap[k][1], "A"
    low = re.sub(r"[()]", "", name.strip().lower())
    low = re.sub(r"\s+", " ", low)
    canon = CE.canonicalize(name)
    if canon != low:
        return canon.title(), "", "B"
    return name.strip().upper(), "", "C"


def concept_status(values: list, cmap: dict) -> "OrderedDict":
    """{concept: {name, cui, tier, blood: [values]}} for BLOOD values of one visit, in order of appearance."""
    st = OrderedDict()
    for v in values:
        if v["specimen"] != "BLOOD" or v["kind"] != "row":
            continue
        cname, cui, tier = concept_of(v["name"], cmap)
        e = st.setdefault(cname, {"name": cname, "cui": cui, "tier": tier, "blood": []})
        e["blood"].append(v)
        if cui and not e["cui"]:
            e["cui"] = cui
    for e in st.values():
        e["present"] = True
        e["abnormal_any"] = any(v["abnormal"] for v in e["blood"])
    return st


def label_of(s1, s2):
    """s1, s2: status entries or None."""
    p1, p2 = s1 is not None, s2 is not None
    a1 = bool(s1 and s1["abnormal_any"])
    a2 = bool(s2 and s2["abnormal_any"])
    if p1 and p2 and not a1 and a2:
        return "worsening"
    if p1 and a1 and p2 and not a2:
        return "improving"
    if not p1 and p2 and a2:
        return "new_onset"
    if a1 and a2:
        return "persisted"
    return None


KIND_OF = {"worsening": "lab_worse", "improving": "lab_better", "new_onset": "lab_new", "persisted": "lab_both"}
PREFIX = {"lab_worse": "Results abnormal at the second admission and normal at the first: ",
          "lab_better": "Results abnormal at the first admission and normal at the second: ",
          "lab_new": "Results abnormal at the second admission and not measured at the first: ",
          "lab_both": "Results abnormal at both admissions: "}
KIND_ORDER = ("lab_worse", "lab_better", "lab_new", "lab_both")


def lab_sections(values_by_visit: dict) -> dict:
    """{visit: set of section names that hold at least one lab row}."""
    return {vid: {v["section"] for v in vs if v["kind"] == "row"} for vid, vs in values_by_visit.items()}


def relevant_concepts(assertions_by_visit: dict, lab_secs: dict) -> tuple:
    """Names (lower case) and CUIs of the engine assertions in NON-lab sections of either visit."""
    names, cuis = set(), set()
    for vid, assertions in assertions_by_visit.items():
        for a in assertions:
            if a.get("section") in lab_secs.get(vid, set()):
                continue
            o = (a.get("object") or "").strip().lower()
            if o:
                names.add(o)
            c = (a.get("cui") or "").strip()
            if c:
                cuis.add(c)
    return names, cuis


def lab_change_sentences(note_visits: dict, assertions_by_visit: dict, cmap: dict, analyte_keys: set,
                         use_r: bool, use_p: bool, max_names: int = 6):
    """note_visits = {"V1": sections, "V2": sections}; assertions_by_visit = {"V1": [...], "V2": [...]}. Returns (sentences, diag)."""
    vals = {vid: read_values(vid, note_visits[vid], analyte_keys) for vid in ("V1", "V2")}
    st = {vid: concept_status(vals[vid], cmap) for vid in ("V1", "V2")}
    secs = lab_sections(vals)
    names, cuis = relevant_concepts(assertions_by_visit, secs)
    table, picked = [], {k: [] for k in KIND_ORDER}
    for c in list(OrderedDict.fromkeys(list(st["V1"]) + list(st["V2"]))):
        s1, s2 = st["V1"].get(c), st["V2"].get(c)
        lab = label_of(s1, s2)
        cui = (s2 or s1)["cui"]
        rel = (c.lower() in names) or bool(cui and cui in cuis)
        keep = lab is not None and (use_p or lab != "persisted") and (rel or not use_r)
        table.append({"concept": c, "tier": (s2 or s1)["tier"], "cui": cui,
                      "v1_present": s1 is not None, "v1_abnormal": bool(s1 and s1["abnormal_any"]),
                      "v2_present": s2 is not None, "v2_abnormal": bool(s2 and s2["abnormal_any"]),
                      "label": lab, "relevant": rel, "kept": keep})
        if keep:
            kind = KIND_OF[lab]

            def ev(s):
                if not s:
                    return {"flagged": [], "sections": []}
                fl = [v for v in s["blood"] if v["abnormal"]]
                shown = fl or s["blood"][:1]
                return {"flagged": [v["token"] for v in fl],
                        "tokens": [v["token"] for v in shown],
                        "sections": sorted({v["section"] for v in shown})}
            picked[kind].append({"name": c, "cui": cui, "order": (s2 or s1)["blood"][0]["start"],
                                 "evidence": {"v1": ev(s1), "v2": ev(s2), "label": lab}})
    sentences = []
    for kind in KIND_ORDER:
        items = picked[kind]
        for i in range(0, len(items), max_names):
            ch = items[i:i + max_names]
            sentences.append({"kind": kind, "label": next(l for l, k in KIND_OF.items() if k == kind),
                              "items": [x["name"] for x in ch],
                              "text": PREFIX[kind] + "; ".join(x["name"] for x in ch) + ".",
                              "evidence": {"entries": [dict(name=x["name"], **x["evidence"]) for x in ch]}})
    spec_counts = {vid: Counter((v["specimen"], v["basis"]) for v in vals[vid]) for vid in vals}
    diag = {"specimen": {vid: {f"{s}|{b}": n for (s, b), n in c.items()} for vid, c in spec_counts.items()},
            "lab_sections": {vid: sorted(s) for vid, s in secs.items()},
            "status": table,
            "values": {vid: [{k: v[k] for k in ("section", "line", "start", "end", "token", "name", "value",
                                                "abnormal", "specimen", "basis", "kind")} for v in vs]
                       for vid, vs in vals.items()}}
    return sentences, diag


BRACKET_RX = re.compile(r"^(?P<out>.*?)\s*\((?P<inn>[^()]*)\)\s*$")


def n_letters(s: str) -> int:
    return len(re.findall(r"[A-Za-z]", s or ""))


class Resolver:
    """Surface name -> identity.  For each candidate string (a name with a bracket: the part outside, then the part inside; else the whole name) the first source that gives a CUI wins: 1. "E": the engine output of this run for the same surface (object name, CUI); 2. "L": the extractor's own call for a lab span: ConceptTyper.type_span(name, "LAB") and cui_for_concept(canonicalize(name), display)  (curated lexicon CUI, abbreviation expansion); 3. "U": the engine's UMLS lookup, ConceptTyper.type_span(name, "ENTITY") (QuickUMLS, then cache). No CUI: the identity is the engine concept name (tiers A/B/C as in F2). Identity key: ("cui", CUI) when there is a CUI; else ("name", lower canonical name); a name of at most 3 letters with no CUI has the key ("short", its own surface key): it compares only with itself."""

    def __init__(self, cmap: dict, typer=None):
        self.cmap = cmap
        self.typer = typer or ConceptTyper()
        self.cache = {}
        self.display_of_cui = {}
        self.log = []

    def _lookup(self, s: str):
        k = name_key(s)
        if k in self.cmap and self.cmap[k][1]:
            return self.cmap[k][0], self.cmap[k][1], "E"
        core = s.strip()
        canon = CE.canonicalize(core)
        r = self.typer.type_span(core, "LAB")
        display = r.canonical or canon.title()
        cur = self.typer.cui_for_concept(canon, display)
        cui = r.cui if cur is None else cur
        if cui:
            return display, cui, "L"
        r = self.typer.type_span(core, "ENTITY")
        if r.cui:
            return (r.canonical or canon.title()), r.cui, "U"
        return None

    def resolve(self, surface: str) -> dict:
        k = name_key(surface)
        if k in self.cache:
            return self.cache[k]
        m = BRACKET_RX.match(surface.strip())
        cands = [m.group("out"), m.group("inn")] if (m and m.group("out") and m.group("inn")) else [surface]
        out = None
        for cand in cands:
            hit = self._lookup(cand)
            if hit:
                disp, cui, src = hit
                disp = self.display_of_cui.setdefault(cui, disp)
                out = {"name": disp, "cui": cui, "key": ("cui", cui), "tier": src, "cand": cand}
                break
        if out is None:
            name, cui0, tier = concept_of(surface, self.cmap)
            if n_letters(surface) <= 3:
                key = ("short", k)
            else:
                key = ("name", name.lower())
            out = {"name": name, "cui": "", "key": key, "tier": "N" + tier, "cand": surface}
        out["short"] = n_letters(surface) <= 3
        self.cache[k] = out
        self.log.append((surface, out["key"], out["name"], out["tier"], out["cand"]))
        return out


def concept_status_v21(values: list, rs: "Resolver") -> "OrderedDict":
    """{identity key: {name, cui, tier, short, surfaces, blood: [values]}}, BLOOD row values, order of appearance."""
    st = OrderedDict()
    for v in values:
        if v["specimen"] != "BLOOD" or v["kind"] != "row":
            continue
        idn = rs.resolve(v["name"])
        e = st.setdefault(idn["key"], {"name": idn["name"], "cui": idn["cui"], "tier": idn["tier"],
                                       "short": idn["short"], "surfaces": [], "blood": []})
        e["blood"].append(v)
        if v["name"] not in e["surfaces"]:
            e["surfaces"].append(v["name"])
    for e in st.values():
        e["present"] = True
        e["abnormal_any"] = any(v["abnormal"] for v in e["blood"])
    return st


def lab_line_set(text: str) -> set:
    """Indices of the lab lines of one section text: a time stamp at the start, or >= 2 compact tokens."""
    out = set()
    for li, line in enumerate(text.split("\n")):
        if STAMP_RX.match(line) or len(TOKEN_RX.findall(line)) >= 2:
            out.add(li)
    return out


def narrative_identities(note_visits: dict, assertions_by_visit: dict) -> tuple:
    """CUIs and canonical names (lower case, >= 4 letters) of the engine assertions whose character span lies on a narrative line (any line that is not a lab line) in either visit.  Returns (cuis, names, stats)."""
    cuis, names = set(), set()
    stats = Counter()
    for vid, assertions in assertions_by_visit.items():
        cache = {}
        for a in assertions:
            sec = a.get("section")
            text = note_visits[vid].get(sec)
            if text is None:
                stats["no_section_text"] += 1
                continue
            if sec not in cache:
                cache[sec] = lab_line_set(text)
            labl = cache[sec]
            sf = a.get("surface_form") or ""
            cs, ce = a.get("char_start"), a.get("char_end")
            if isinstance(cs, int) and isinstance(ce, int) and text[cs:ce] == sf:
                poss = [cs]
                stats["span_ok"] += 1
            else:
                poss, p = [], text.find(sf) if sf else -1
                while p >= 0 and len(poss) < 20:
                    poss.append(p)
                    p = text.find(sf, p + 1)
                stats["span_searched" if poss else "span_not_found"] += 1
            if not poss:
                continue
            if not any(text.count("\n", 0, p) not in labl for p in poss):
                stats["on_lab_line"] += 1
                continue
            stats["on_narrative_line"] += 1
            c = (a.get("cui") or "").strip()
            if c:
                cuis.add(c)
            o = (a.get("object") or "").strip().lower()
            if o and n_letters(o) >= 4:
                names.add(o)
    return cuis, names, stats


def v1_identities(assertions_v1: list, vals_v1: list, rs: "Resolver") -> tuple:
    """F2.2.  Identities named at visit 1 in ANY way: the CUIs and canonical names (lower case, >= 4 letters) of every engine assertion of visit 1 (any section, any line, any polarity), and the identity keys of every narrative value ("WBC 5.1", kind "text") of visit 1."""
    cuis, names = set(), set()
    for a in assertions_v1:
        c = (a.get("cui") or "").strip()
        if c:
            cuis.add(c)
        o = (a.get("object") or "").strip().lower()
        if o and n_letters(o) >= 4:
            names.add(o)
    text_keys = {rs.resolve(v["name"])["key"] for v in vals_v1 if v["kind"] == "text"}
    return cuis, names, text_keys


def lab_change_sentences_v21(note_visits: dict, assertions_by_visit: dict, rs: "Resolver", analyte_keys: set,
                             use_r: bool, use_p: bool, max_names: int = 6, f22: bool = False):
    """f22=True: a lab_new item (label new_onset) is dropped when visit 1 names the analyte identity in any way (an engine assertion of the same CUI or canonical name in any section, or a narrative value of it).  f22=False is the F2.1 behaviour, unchanged."""
    vals = {vid: read_values(vid, note_visits[vid], analyte_keys) for vid in ("V1", "V2")}
    st = {vid: concept_status_v21(vals[vid], rs) for vid in ("V1", "V2")}
    secs = lab_sections(vals)
    cuis, names, nstats = narrative_identities(note_visits, assertions_by_visit)
    if f22:
        v1c, v1n, v1t = v1_identities(assertions_by_visit["V1"], vals["V1"], rs)
    table, picked = [], {k: [] for k in KIND_ORDER}
    for key in list(OrderedDict.fromkeys(list(st["V1"]) + list(st["V2"]))):
        s1, s2 = st["V1"].get(key), st["V2"].get(key)
        lab = label_of(s1, s2)
        e = s2 or s1
        c, cui = e["name"], e["cui"]
        rel = bool(cui and cui in cuis) or (not e["short"] and n_letters(c) >= 4 and c.lower() in names)
        keep = lab is not None and (use_p or lab != "persisted") and (rel or not use_r)
        f22_drop = False
        if f22 and keep and lab == "new_onset":
            f22_drop = bool((cui and cui in v1c) or (not e["short"] and n_letters(c) >= 4 and c.lower() in v1n)
                            or key in v1t)
            if f22_drop:
                keep = False
        table.append({"concept": c, "key": list(key), "tier": e["tier"], "cui": cui, "f22_dropped": f22_drop,
                      "surfaces": sorted(set((s1["surfaces"] if s1 else []) + (s2["surfaces"] if s2 else []))),
                      "v1_present": s1 is not None, "v1_abnormal": bool(s1 and s1["abnormal_any"]),
                      "v2_present": s2 is not None, "v2_abnormal": bool(s2 and s2["abnormal_any"]),
                      "label": lab, "relevant": rel, "kept": keep})
        if keep:
            kind = KIND_OF[lab]

            def ev(s):
                if not s:
                    return {"flagged": [], "sections": []}
                fl = [v for v in s["blood"] if v["abnormal"]]
                shown = fl or s["blood"][:1]
                return {"flagged": [v["token"] for v in fl], "tokens": [v["token"] for v in shown],
                        "sections": sorted({v["section"] for v in shown})}
            picked[kind].append({"name": c, "cui": cui, "evidence": {"v1": ev(s1), "v2": ev(s2), "label": lab}})
    sentences = []
    for kind in KIND_ORDER:
        items = picked[kind]
        for i in range(0, len(items), max_names):
            ch = items[i:i + max_names]
            sentences.append({"kind": kind, "label": next(l for l, k in KIND_OF.items() if k == kind),
                              "items": [x["name"] for x in ch],
                              "text": PREFIX[kind] + "; ".join(x["name"] for x in ch) + ".",
                              "evidence": {"entries": [dict(name=x["name"], **x["evidence"]) for x in ch]}})
    spec_counts = {vid: Counter((v["specimen"], v["basis"]) for v in vals[vid]) for vid in vals}
    diag = {"specimen": {vid: {f"{s}|{b}": n for (s, b), n in c.items()} for vid, c in spec_counts.items()},
            "lab_sections": {vid: sorted(s) for vid, s in secs.items()},
            "narrative_stats": dict(nstats), "status": table,
            "values": {vid: [{k: v[k] for k in ("section", "line", "start", "end", "token", "name", "value",
                                                "abnormal", "specimen", "basis", "kind")} for v in vs]
                       for vid, vs in vals.items()}}
    return sentences, diag
