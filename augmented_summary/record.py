"""The record of one patient for the augmented summary: the major items of each visit and the change sentences.

The major items of a visit are its discharge diagnoses, its chief complaint and its procedures. The change sentences
come from the two discharge lists: diagnoses on the second list and not on the first, diagnoses on both lists,
medications on one list only, and doses that changed. A name that could be a fragment of a list (a heading, a single
generic word, a cut name) is not written. Every patient is registered first with add_patient.
"""
from __future__ import annotations

import json
import re
from collections import Counter

from settings import config

VISITS = ("V1", "V2")
MAX_ITEMS = 12
MAX_NAMES = 6
MAX_NAME_CHARS = 80
MAJOR_TYPES = {"DISEASE", "SYMPTOM", "FINDING", "PROCEDURE", "LAB"}
KIND_ORDER = ("diagnosis", "complaint", "procedure")
DX_QUALIFIERS = ("DISCHARGE", "FINAL", "PRIMARY", "PRINCIPAL", "SECONDARY", "MAJOR")
PROCEDURE_HEADINGS = {"PROCEDURE", "PROCEDURES", "MAJOR SURGICAL OR INVASIVE PROCEDURE",
                      "MAJOR SURGICAL OR INVASIVE PROCEDURES", "OPERATION", "OPERATIONS",
                      "PROCEDURES PERFORMED"}
GENERIC_NAMES = {"disease", "history", "remote history", "multifactorial", "status",
                 "problem", "condition", "primary", "secondary", "other"}
MED_LIST_RX = re.compile(r"^(DISCHARGE MEDICATIONS?|MEDICATIONS ON DISCHARGE)$")
NO_LIST_RX = re.compile(r"\b(expired|died|deceased)\b|^\s*(none|n/?a|no (discharge )?medications?)"
                        r"\s*[.!]?\s*$", re.I)

MARKER_RX = re.compile(r"^[ \t]*(?:\d{1,2}[.)]|[-*•·]|\(?[a-z]\))[ \t]+", re.I)
SUBHEAD_RX = re.compile(
    r"^(?:(?:primary|secondary|principal|final|discharge|major|other|active|chronic|"
    r"resolved|additional|underlying)\s*)*(?:diagnos[ie]s|diagnosis|dx|problems?|issues?)?\s*:?\s*$",
    re.I)
SUBHEAD_PREFIX_RX = re.compile(
    r"^(?:(?:primary|secondary|principal|final|discharge|major|other)\s*)+"
    r"(?:diagnos[ie]s|diagnosis|dx)?\s*:\s*", re.I)
RULE_RX = re.compile(r"^[\s\-=_*.]*$")
WRAP_END_RX = re.compile(r"(?:,|\band|\bwith|\bof|\bto)\s*$", re.I)
ONE_LETTER_END_RX = re.compile(r"(?:^|(?<=\s))[A-Z]\.\s*$")
NEGATED_ENTRY_RX =re.compile(r"^(?:no|not|without|negative for|ruled out|no evidence of)\b", re.I)

STOP = {"a", "an", "the", "and", "or", "of", "with", "without", "to", "in", "on", "at", "for",
        "by", "from", "due", "as", "is", "was", "w", "s", "p", "h", "o", "hx", "status", "post",
        "acute", "chronic", "recurrent", "history", "type",
        "disease", "disorder", "syndrome", "condition", "problem", "failure", "infection",
        "insufficiency", "abnormality", "secondary", "primary"}

_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)"
STRENGTH_RX = re.compile(
    rf"({_NUMBER}(?:\s*[-/]\s*{_NUMBER})?(?:\s*\({_NUMBER}\))?\s*"
    r"(?:mcg|mg|grams?|g|units?|meq|ml|%)"
    rf"(?:\s*/\s*(?:{_NUMBER}\s*)?(?:ml|hr|h|actuation|dose))?)(?![a-z])", re.I)
SIG_QTY_RX = re.compile(r"\bSig:\s*(?:[A-Za-z-]+\s*)?\(?\s*(\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?)\s*\)?",
                        re.I)
QTY_RX = re.compile(r"(\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?)\s*(?:tablets?|tabs?|capsules?|caps?|"
                    r"puffs?|drops?|sprays?|patch(?:es)?)\b", re.I)
FREQ_PATTERNS = [
    ("qid", r"\bq\.?\s?i\.?\s?d\b\.?|\bfour times (?:a|per) day|\b4 times (?:a|per) day"),
    ("tid", r"\bt\.?\s?i\.?\s?d\b\.?|\bthree times (?:a|per) day|\b3 times (?:a|per) day"),
    ("bid", r"\bb\.?\s?i\.?\s?d\b\.?|\btwice (?:a|per) day|\btwice daily|\b(?:two|2) times "
            r"(?:a |per )?day|\b(?:two|2) times daily"),
    ("qhs", r"\bq\.?\s?h\.?\s?s\b\.?|\bat bedtime\b|\bhs\b"),
    ("qod", r"\bq\.?\s?o\.?\s?d\b\.?|\bevery other day\b"),
    ("weekly", r"\bweekly\b|\bonce a week\b|\bq\s?(?:1\s?)?(?:wk|week)\b|\bevery week\b"),
    ("qNh", r"\bq\.?\s?(\d+(?:\s*-\s*\d+)?)\s?h(?:rs?|ours?)?\b|\bevery (\d+(?:\s*-\s*\d+)?) hours?\b"),
    ("daily", r"\bdaily\b|\bq\.?\s?d\b\.?|\bonce (?:a|per) day\b|\bevery day\b|\bqam\b|\bqday\b|"
              r"\bq\s?am\b|\bq\s?day\b|\bq\s?24\s?h"),
    ("prn", r"\bprn\b|\bas needed\b"),
]
FREQ_RX = [(k, re.compile(p, re.I)) for k, p in FREQ_PATTERNS]


def med_switch(name: str) -> bool:
    return bool((config().get("med_identity") or {}).get(name))


def fragment_filter_on() -> bool:
    return bool(config().get("fragment_filter"))


def dx_rule() -> str:
    return config().get("diagnosis_changes") or "v1"


def heading_kind(h: str) -> str | None:
    """'diagnosis', 'complaint', 'procedure' or None, by the fixed rule."""
    u = re.sub(r"\s+", " ", (h or "").upper()).strip()
    if "DIAGNOS" in u and any(w in u for w in DX_QUALIFIERS):
        return "diagnosis"
    if "CHIEF COMPLAINT" in u or "REASON FOR ADMISSION" in u:
        return "complaint"
    if u.rstrip(":") in PROCEDURE_HEADINGS:
        return "procedure"
    return None


def is_med_list_heading(h: str) -> bool:
    return bool(MED_LIST_RX.match(re.sub(r"\s+", " ", (h or "").upper()).strip().rstrip(":")))


PATIENTS: dict = {}
RESOURCES: dict = {"index": {"str2cui": {}, "bridge": {}}, "related": {}}


def set_resources(index: dict, related: dict) -> None:
    """The UMLS index (str2cui, bridge) and the related concepts (related) that the identity tests read."""
    RESOURCES["index"] = index
    RESOURCES["related"] = related


def add_patient(pid: str, notes: dict, raw_assertions: dict, transitions: list, per_visit: dict) -> None:
    """notes: {visit: {"visit_date", "sections"}}; raw_assertions: the stored assertions of the rule-based system;
    transitions and per_visit: the changes and the grouped assertions of the extended comparison."""
    PATIENTS[pid] = {"pid": pid, "transitions": transitions, "per_visit": per_visit, "notes": notes,
                     "raw_assertions": raw_assertions, "stats": {}}


def patient(pid: str) -> dict:
    return PATIENTS[pid]


def _cluster(a: dict) -> str:
    return (a.get("cui") or "").strip() or "name:" + (a.get("object") or "").strip().lower()


def names_of(rec: dict, cluster_id: str) -> set[str]:
    out = set()
    for vid in VISITS:
        for a in rec["per_visit"].get(vid, []):
            if _cluster(a) == cluster_id:
                out.update(x for x in (a.get("object"), a.get("surface_form")) if x)
    return out


def _affirmed_patient(a: dict) -> bool:
    return (a.get("polarity") == "affirmed"
            and (a.get("experiencer") or "patient").lower() == "patient")


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _cap(s: str, n: int = MAX_NAME_CHARS) -> str:
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;:-")


def list_entries(body: str, wrap: bool = False) -> list[dict]:
    """Entries of a list section: {"start", "end", "text"} with offsets in `body`. With markers (1. / - / *), an entry runs from its marker to the next marker, sub-heading or blank line; otherwise each line is one entry.  Sub-heading lines ("Primary:", "Secondary Diagnoses:") and rule lines are never entries; an inline prefix "Primary Diagnosis: X" is removed from the entry."""
    lines, pos = [], 0
    for ln in (body or "").split("\n"):
        lines.append((pos, ln))
        pos += len(ln) + 1
    marked = any(MARKER_RX.match(ln) for _, ln in lines)
    entries, cur, prev = [], None, ""

    def close():
        if cur is not None:
            entries.append(cur)

    for start, ln in lines:
        txt = ln.strip()
        if not txt or RULE_RX.match(txt) or SUBHEAD_RX.match(txt):
            close()
            cur = None
            continue
        m = MARKER_RX.match(ln)
        off = start + (m.end() if m else len(ln) - len(ln.lstrip()))
        rest = body[off:start + len(ln)]
        p = SUBHEAD_PREFIX_RX.match(rest)
        if p:
            off += p.end()
            rest = rest[p.end():]
        cont = marked and not m
        if wrap and not marked and cur is not None:
            cont = bool(WRAP_END_RX.search(prev) or ONE_LETTER_END_RX.search(prev))
        if cont and cur is not None:
            cur["end"] = start + len(ln)
            cur["text"] += " " + rest.strip()
            prev = txt
            continue
        close()
        cur = {"start": off, "end": start + len(ln), "text": rest.strip()}
        prev = txt
    close()
    if wrap and not marked:
        parts = []
        for e in entries:
            pos = e["start"]
            for piece in body[e["start"]:e["end"]].split(";"):
                lead = len(piece) - len(piece.lstrip())
                parts.append({"start": pos + lead, "end": pos + len(piece), "text": piece})
                pos += len(piece) + 1
        entries = parts
    for e in entries:
        e["text"] = _clean(e["text"])
    entries = [e for e in entries if e["text"]]
    if wrap:
        joined = []
        for e in entries:
            if joined and ONE_LETTER_END_RX.search(joined[-1]["text"]):
                joined[-1]["end"] = e["end"]
                joined[-1]["text"] = _clean(body[joined[-1]["start"]:e["end"]])
            else:
                joined.append(e)
        if joined and ONE_LETTER_END_RX.search(joined[-1]["text"]):
            joined[-1]["text"] = ONE_LETTER_END_RX.sub("", joined[-1]["text"]).rstrip(" ,;")
        entries = [e for e in joined if e["text"]]
    return entries


def _entry_name(text: str) -> str:
    return _cap(_clean(text).rstrip(" .,;:"), DX_NAME_CHARS)


DX_NAME_CHARS = 60
DX_TYPES = {"DISEASE", "SYMPTOM", "FINDING"}
SP_RX = re.compile(r"^\s*(?:s/p|s\\p|status\s+post)\b\.?\s*", re.I)
LAB_RX = re.compile(r":\s*[<>]?\s*\d|[<>]\s*\d{1,3}(?:,\d{3})+|\(\s*final\s*\)|"
                    r"\d\s*(?:mg/dl|mmol/l|meq/l|g/dl|cfu|k/ul|iu/l|u/l|ng/ml|pg/ml|mcg/dl|"
                    r"x\s?10)", re.I)
PROC_HYPHEN_RX = re.compile(r"\b[A-Z][A-Za-z]{1,4}-[A-Z][A-Za-z]{1,4}\b")


def _bump(debug, key: str) -> None:
    if debug is not None:
        debug[key] += 1


def _dx_entries(rec: dict, vid: str, debug: Counter | None = None) -> list[dict]:
    """All diagnosis-list entries of a visit, with their clusters, in note order. Fragments are dropped: an entry with no DISEASE / SYMPTOM / FINDING assertion inside (a PROCEDURE counts after "s/p X"), fewer than 4 letters once "s/p" is removed, a laboratory or culture line, or a name cut inside a parenthesis."""
    sections = rec["notes"][vid]["sections"]
    ass = rec["per_visit"][vid]
    out = []
    for h, body in sections.items():
        if heading_kind(h) != "diagnosis":
            continue
        rows = sorted((a for a in ass if a.get("section") == h),
                      key=lambda a: a.get("char_start", 0))
        for e in list_entries(body, wrap=True):
            inside = [a for a in rows if isinstance(a.get("char_start"), int)
                      and e["start"] <= a["char_start"] and a.get("char_end", 0) <= e["end"]]
            if NEGATED_ENTRY_RX.match(e["text"]):
                _bump(debug, "dx_drop_negated")
                continue
            if inside and all(a.get("polarity") == "negated" for a in inside):
                _bump(debug, "dx_drop_negated")
                continue
            overlap = [a for a in rows if isinstance(a.get("char_start"), int)
                       and a["char_start"] < e["end"] and a.get("char_end", 0) > e["start"]]
            types = {(a.get("object_type") or "").upper() for a in overlap}
            sp = SP_RX.match(e["text"])
            core = e["text"][sp.end():] if sp else e["text"]
            if not (types & DX_TYPES or ("PROCEDURE" in types and sp and core.strip())):
                _bump(debug, "dx_drop_no_assertion")
                continue
            if len(re.findall(r"[A-Za-z]", core)) < 4:
                _bump(debug, "dx_drop_short")
                continue
            if LAB_RX.search(e["text"]):
                _bump(debug, "dx_drop_lab")
                continue
            clusters = []
            for a in inside:
                if (_affirmed_patient(a) and (a.get("object_type") or "").upper() in MAJOR_TYPES
                        and _cluster(a) not in clusters):
                    clusters.append(_cluster(a))
            name = _entry_name(e["text"])
            if name != _clean(e["text"]).rstrip(" .,;:") and name.count("(") > name.count(")"):
                _bump(debug, "dx_drop_cut_paren")
                continue
            if not name or name.lower() in GENERIC_NAMES:
                _bump(debug, "dx_drop_generic")
                continue
            out.append({"name": name, "kind": "diagnosis", "section": h, "sentence": e["text"],
                        "cluster": clusters[0] if clusters else None, "clusters": clusters,
                        "names": sorted({n for c in clusters for n in names_of(rec, c)}),
                        "mentions": sorted({x for a in inside if _affirmed_patient(a)
                                            for x in (a.get("object"), a.get("surface_form"))
                                            if x})})
    return out


def _procedure_ok(a: dict) -> str | None:
    """None when the procedure item is kept, else the reason it is dropped."""
    if (a.get("object_type") or "").upper() != "PROCEDURE":
        return "proc_drop_type"
    name = _clean(a.get("object", ""))
    if len(name.split()) < 2 and len(re.findall(r"[A-Za-z]", name)) < 8:
        return "proc_drop_short"
    if PROC_HYPHEN_RX.search(name):
        return "proc_drop_abbrev_hyphen"
    return None


def major_items(pid: str, vid: str, debug: Counter | None = None) -> list[dict]:
    rec = patient(pid)
    items, seen_names, seen_cl = [], set(), set()
    for it in _dx_entries(rec, vid, debug):
        k = it["name"].lower()
        if k in seen_names:
            continue
        seen_names.add(k)
        seen_cl.update(it["clusters"])
        items.append(it)
    order = {h: i for i, h in enumerate(rec["notes"][vid]["sections"])}
    cand = []
    for a in rec["per_visit"][vid]:
        kind = heading_kind(a.get("section", ""))
        if (kind not in ("complaint", "procedure") or not _affirmed_patient(a)
                or (a.get("object_type") or "").upper() not in MAJOR_TYPES):
            continue
        cand.append((KIND_ORDER.index(kind), order.get(a["section"], 10**6),
                     a.get("char_start", 0), kind, a))
    cand.sort(key=lambda x: x[:3])
    for _k, _o, _c, kind, a in cand:
        cl = _cluster(a)
        name = a.get("object", "")
        if cl in seen_cl:
            continue
        if _clean(name).lower() in GENERIC_NAMES:
            _bump(debug, f"{kind[:4]}_drop_generic")
            continue
        if kind == "procedure":
            why = _procedure_ok(a)
            if why:
                _bump(debug, why)
                continue
        seen_cl.add(cl)
        items.append({"name": name, "kind": kind, "section": a["section"],
                      "sentence": a.get("sentence", ""), "cluster": cl, "clusters": [cl],
                      "names": sorted(names_of(rec, cl))})
    return items[:MAX_ITEMS]


GENERIC_HEADS = {"disease", "disorder", "syndrome", "condition", "problem", "failure",
                 "infection", "insufficiency", "abnormality"}


def content_words(s: str, keep_generic: bool = False) -> list[str]:
    stop = STOP - GENERIC_HEADS if keep_generic else STOP
    toks = re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).split()
    return [t for t in toks if t not in stop and not t.isdigit() and len(t) > 1
            and not re.fullmatch(r"[ivx]+", t)]


def _head(s: str) -> str | None:
    """The head noun: the last content word, generic nouns included, so that "Chronic obstructive pulmonary disease" has the head "disease", not "pulmonary"."""
    w = content_words(s, keep_generic=True)
    return w[-1] if w else None


def lexical_match(a: str, b: str) -> bool:
    wa, wb = content_words(a), content_words(b)
    if not wa or not wb:
        return False
    sa, sb = f" {' '.join(wa)} ", f" {' '.join(wb)} "
    if sa in sb or sb in sa:
        return True
    shared = set(wa) & set(wb)
    heads = {_head(a), _head(b)}
    return len(shared) >= 2 or any(len(w) >= 6 and w in heads for w in shared)


def _v1_names(rec: dict) -> list[str]:
    names = {x for a in rec["per_visit"]["V1"] if _affirmed_patient(a)
             for x in (a.get("object"), a.get("surface_form")) if x}
    names.update(e["name"] for e in _dx_entries(rec, "V1"))
    return sorted(names)


PMH_HEADS = ("PAST MEDICAL HISTORY", "PMH")
HISTORY_HEADS = PMH_HEADS + ("HISTORY OF PRESENT ILLNESS", "HOSPITAL COURSE")
ACRO_SKIP = {"of", "and", "the", "with", "in", "on", "to", "a", "an", "s", "p", "status", "post",
             "for", "due", "at", "by"}


def _lexical_v1(rec: dict, name: str) -> dict:
    """The lexical signal, and whether its V1 match is a diagnosis of the patient: an entry of the V1 diagnosis list; an affirmed patient mention in a past medical history section; or one in the history of present illness / hospital course when the concept has at least two affirmed patient mentions in V1."""
    entry = next((e["name"] for e in _dx_entries(rec, "V1") if lexical_match(name, e["name"])), None)
    hits = [a for a in rec["per_visit"]["V1"] if _affirmed_patient(a)
            and any(lexical_match(name, x) for x in (a.get("object"), a.get("surface_form")) if x)]
    sec = lambda a: (a.get("section") or "").upper()
    pmh = next((a for a in hits if any(k in sec(a) for k in PMH_HEADS)), None)
    hist = next((a for a in hits if any(k in sec(a) for k in HISTORY_HEADS)), None)
    qualified = entry or (pmh and pmh.get("object")) or \
        (hist.get("object") if hist is not None and len(hits) >= 2 else None)
    anyname = entry or (hits[0].get("object") if hits else None)
    return {"qualified": qualified, "any": anyname}


def _v1_text(rec: dict) -> str:
    return "\n\n".join(f"{h}:\n{b}" for h, b in rec["notes"]["V1"]["sections"].items())


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?;])\s+|\n\s*\n", text) if s.strip()]


def _acronym(name: str) -> str:
    toks = [t for t in re.findall(r"[A-Za-z]+", name) if t.lower() not in ACRO_SKIP]
    return "".join(t[0] for t in toks).upper()


def raw_text_v1(rec: dict, item: dict) -> str | None:
    """The third test, on the raw text of the whole V1 note.  Returns the rule that found the item ("a" name / words in sequence, "b" head noun with another word in one sentence, "c" acronym either way, "d" a name of its clusters) or None."""
    text = _v1_text(rec)
    low = " " + _norm(text) + " "
    name = item["name"]
    cw = content_words(name)
    nn = _norm(name)
    if nn and f" {nn} " in low:
        return "a"
    v1_cw = content_words(text)
    if cw and any(v1_cw[i:i + len(cw)] == cw for i in range(len(v1_cw) - len(cw) + 1)):
        return "a"
    if len(cw) >= 2:
        head, others = cw[-1], set(cw[:-1])
        for s in _sentences(text):
            ws = set(content_words(s))
            if head in ws and ws & others:
                return "b"
    acro = _acronym(name)
    if 2 <= len(acro) <= 6 and len(re.findall(r"[A-Za-z]+", name)) >= 2 \
            and re.search(rf"(?<![A-Za-z0-9]){acro}(?![A-Za-z0-9])", text):
        return "c"
    if re.fullmatch(r"[A-Z]{2,6}", name.strip()):
        letters = name.strip().lower()
        words = [w.lower() for w in re.findall(r"[A-Za-z]+", text) if w.lower() not in ACRO_SKIP]
        n = len(letters)
        if any("".join(w[0] for w in words[i:i + n]) == letters for i in range(len(words) - n + 1)):
            return "c"
    for c in item.get("clusters") or []:
        for x in names_of(rec, c):
            xn = _norm(x)
            if len(xn) >= 3 and f" {xn} " in low:
                return "d"
    return None


HUB_DEGREE = 20


def _related_of() -> dict:
    return RESOURCES["related"]


def _concepts(names) -> set:
    rel = _related_of()
    out = set()
    for n in names:
        if n and len(_norm(n)) >= 3:
            out |= {c for c in _cuis(n) if len(rel.get(c, ())) < HUB_DEGREE}
    return out


def related_v1(rec: dict, item: dict) -> str | None:
    """A V1 concept (affirmed patient assertion or diagnosis entry) that UMLS links to the item by SY / PAR / CHD / RB / RN, one hop; or None.  The item's concepts come from its name and the engine mentions inside its entry."""
    rel = _related_of()
    mine = _concepts([item["name"]] + list(item.get("mentions") or []))
    if not mine:
        return None
    v1_names = {x for a in rec["per_visit"]["V1"] if _affirmed_patient(a)
                for x in (a.get("object"), a.get("surface_form")) if x}
    for e in _dx_entries(rec, "V1"):
        v1_names.add(e["name"])
        v1_names.update(e.get("mentions") or [])
    theirs = _concepts(v1_names)
    hit = mine & theirs or {c for c in mine if set(rel.get(c, ())) & theirs}
    return sorted(hit)[0] if hit else None


def in_v1(rec: dict, item: dict) -> dict:
    """{"lexical": qualified V1 diagnosis match or None, "lexical_any": any lexical V1 match or None, "cluster": matching cluster or None, "raw": raw-text rule or None, "related": a UMLS-related V1 concept or None}."""
    lex = _lexical_v1(rec, item["name"])
    v1_cl = {_cluster(a) for a in rec["per_visit"]["V1"] if _affirmed_patient(a)}
    cl = next((c for c in item.get("clusters") or [] if c in v1_cl), None)
    raw = None if (lex["any"] or cl) else raw_text_v1(rec, item)
    related = None if (lex["any"] or cl or raw) else related_v1(rec, item)
    return {"lexical": lex["qualified"], "lexical_any": lex["any"], "cluster": cl, "raw": raw,
            "related": related}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", (s or "").lower())).strip()


def _cmp(s: str) -> str:
    return re.sub(r"[\s,]+", "", (s or "").lower())


def parse_med_text(rest: str) -> dict:
    """strength, quantity per dose and frequency from the text after a drug name."""
    rest = re.split(r"\bDisp\b|\bRefills?\b", rest, maxsplit=1, flags=re.I)[0]
    rest = _clean(rest)
    m = STRENGTH_RX.search(rest)
    strength = _clean(m.group(1)) if m else ""
    q = SIG_QTY_RX.search(rest) or QTY_RX.search(rest)
    quantity = re.sub(r"\s+", "", q.group(1)) if q else None
    freq, best = None, None
    for k, rx in FREQ_RX:
        f = rx.search(rest)
        if not f:
            continue
        if k == "prn":
            continue
        if best is None or f.start() < best:
            best = f.start()
            if k == "qNh":
                n = re.sub(r"\s+", "", next(g for g in f.groups() if g))
                freq = "daily" if n == "24" else f"q{n}h"
            else:
                freq = k
    if freq is None and FREQ_RX[-1][1].search(rest):
        freq = "prn"
    return {"strength": strength, "quantity": quantity, "frequency": freq}


def discharge_meds(pid: str, vid: str) -> list[dict] | None:
    rec = patient(pid)
    sections = rec["notes"][vid]["sections"]
    heads = [h for h in sections if is_med_list_heading(h)]
    if not heads:
        return None
    if all(NO_LIST_RX.search(sections[h] or "") or not (sections[h] or "").strip() for h in heads):
        return None
    order = {h: i for i, h in enumerate(sections)}
    rows = [a for a in rec["per_visit"][vid]
            if a.get("section") in heads and (a.get("object_type") or "").upper() == "MEDICATION"]
    rows.sort(key=lambda a: (order[a["section"]], a.get("char_start", 0)))
    entries = {h: list_entries(sections[h]) for h in heads}
    out, seen = [], set()
    for a in rows:
        cl = _cluster(a)
        if cl in seen:
            continue
        seen.add(cl)
        body = sections[a["section"]]
        s, e = a.get("char_start", 0), a.get("char_end", 0)
        ent = next((x for x in entries[a["section"]] if x["start"] <= s < x["end"] + 1), None)
        end = ent["end"] if ent else (body.find("\n", e) if body.find("\n", e) >= 0 else len(body))
        parsed = parse_med_text(body[e:end])
        route = bool(ROUTE_RX.search(re.split(r"\bDisp\b", body[e:end], 1, flags=re.I)[0]))
        name = a.get("object", "")
        if not (parsed["strength"] or parsed["quantity"] or parsed["frequency"] or route
                or _is_drug(name)):
            continue
        seen.add(cl)
        out.append({"name": name, "cluster": cl,
                    "names": sorted(names_of(rec, cl)),
                    "dose": parsed["strength"], **parsed, "route": route,
                    "ingredients": sorted(ingredients(name)),
                    "entry": _clean(ent["text"]) if ent else _clean(body[s:end]),
                    "sentence": a.get("sentence", ""),
                    "_pos": (order[a["section"]], s)})
    if med_switch("entry_fallback"):
        out = _entry_fallback(rec, vid, sections, heads, order, entries, out)
    for x in out:
        x.pop("_pos", None)
    return out


FALLBACK_NAME_RX = re.compile(r"^([A-Za-z][A-Za-z0-9 ,/'+\-]*?(?:\([^()]*\)[A-Za-z0-9 ,/'+\-]*?)*)\s*"
                              rf"(?={_NUMBER}\s*(?:[-/]\s*{_NUMBER}\s*)?(?:mcg|mg|grams?|g|units?|meq|ml|%)(?![a-z]))",
                              re.I)
FALLBACK_LOG: list = []


def _entry_fallback(rec, vid, sections, heads, order, entries, out):
    have = list(out)
    for h in heads:
        meds_in = [a for a in rec["per_visit"][vid] if a.get("section") == h
                   and (a.get("object_type") or "").upper() == "MEDICATION" and isinstance(a.get("char_start"), int)]
        for ent in entries[h]:
            txt = ent["text"]
            if NO_LIST_RX.search(txt):
                continue
            if any(ent["start"] <= a["char_start"] < ent["end"] + 1 for a in meds_in):
                continue
            m = FALLBACK_NAME_RX.match(txt)
            if not m:
                continue
            name = _clean(re.sub(r"\([^()]*\)", " ", m.group(1))).strip(" ,.;:-")
            if len(re.findall(r"[A-Za-z]", name)) < 3 or len(name.split()) > 6:
                continue
            if not (_is_drug(name) or _is_drug(name.split()[0])):
                continue
            parsed = parse_med_text(txt[m.end():])
            ing = ingredients(name)
            if any(ingredients(x["name"]) == ing for x in have):
                continue
            have.append({"name": name, "cluster": "name:" + name.lower(), "names": [name],
                         "dose": parsed["strength"], **parsed,
                         "route": bool(ROUTE_RX.search(re.split(r"\bDisp\b", txt, 1, flags=re.I)[0])),
                         "ingredients": sorted(ing), "entry": _clean(txt), "sentence": "",
                         "_pos": (order[h], ent["start"]), "fallback": True})
            FALLBACK_LOG.append({"pid": rec["pid"], "visit": vid, "name": name,
                                 "entry": _clean(txt)[:120]})
    have.sort(key=lambda x: x["_pos"])
    return have


ROUTE_RX = re.compile(r"\b(?:p\.?o\.?|i\.?v\.?|s\.?c\.?|subq|sq|i\.?m\.?|s\.?l\.?|p\.?r\.?|"
                      r"by mouth|oral(?:ly)?|inh(?:al(?:ed|ation)?)?|nebs?|nebuli[sz]ed|topical(?:ly)?|"
                      r"nasal|intranasal|ophth(?:almic)?|transdermal|sublingual|subcutaneous(?:ly)?|"
                      r"intravenous(?:ly)?|rectal(?:ly)?|vaginal(?:ly)?)\b", re.I)
SALT_FORM = {
    "sodium", "potassium", "calcium", "magnesium", "hydrochloride", "hcl", "dihydrochloride",
    "sulfate", "sulphate", "succinate", "tartrate", "bitartrate", "mofetil", "acetate",
    "phosphate", "citrate", "maleate", "besylate", "mesylate", "fumarate", "hyclate",
    "bromide", "hydrobromide", "hbr", "chloride", "gluconate", "lactate", "carbonate",
    "bicarbonate", "oxide", "nitrate", "propionate", "dipropionate", "furoate", "valerate",
    "monohydrate", "dihydrate", "trihydrate", "anhydrous", "disodium", "estolate",
    "stearate", "pamoate", "tosylate", "xinafoate", "aspartate", "medoxomil", "axetil",
    "pivoxil", "ethylsuccinate", "decanoate", "enanthate", "cypionate", "hemifumarate",
    "er", "xr", "sr", "cr", "ec", "la", "xl", "dr", "ir", "cd", "odt", "hfa", "extended",
    "delayed", "sustained", "controlled", "immediate", "release", "released", "modified",
    "oral", "tablet", "tablets", "tab", "tabs", "capsule", "capsules", "cap", "caps",
    "liquid", "suspension", "solution", "syrup", "elixir", "chewable", "inhaler", "nebulizer",
    "neb", "cream", "ointment", "gel", "patch", "drops", "spray", "injection", "powder",
    "concentrate", "topical", "ophthalmic", "nasal", "aerosol", "disintegrating", "film",
    "coated", "enteric", "micronized", "miscellaneous", "misc"}
_COMBO_SPLIT = re.compile(r"\s*(?:-|/|\+|&|,)\s*|\s+(?:and|with)\s+", re.I)


def _strip_salt(part: str) -> str:
    w = _norm(part).split()
    core = list(w)
    while core and core[-1] in SALT_FORM:
        core.pop()
    while core and core[0] in SALT_FORM:
        core.pop(0)
    return " ".join(core) if core else " ".join(w)


def ingredients(name: str) -> frozenset:
    """The ingredient set of a drug name: parts of a combination, each without its salt and form words."""
    parts = [p for p in _COMBO_SPLIT.split(name or "") if p and _norm(p)]
    whole = _strip_salt(name or "")
    if not parts:
        return frozenset({whole} if whole else ())
    if all(_norm(p) in SALT_FORM for p in parts[1:]):
        return frozenset({whole})
    return frozenset(s for s in (_strip_salt(p) for p in parts) if s)


def _index_of() -> dict:
    return RESOURCES["index"]


def _cuis(s: str) -> set:
    ix = _index_of()
    return set(ix["str2cui"].get(_norm(s), [])) | set(ix["str2cui"].get(_strip_salt(s), []))


def _is_drug(name: str) -> bool:
    """The index resolves the name to a concept that has a trade-name edge: only drugs have trade names."""
    ix = _index_of()
    return any(c in ix["bridge"] for c in _cuis(name))


def same_ingredients(n1: str, n2: str) -> bool:
    """Equal ingredient sets, or a brand and the name it is the trade name of (Norvasc and Amlodipine; Percocet and Oxycodone-Acetaminophen): a direct name-to-name trade-name edge.  A name-to-ingredient edge is not enough."""
    if ingredients(n1) == ingredients(n2):
        return True
    br = _index_of()["bridge"]
    c1, c2 = _cuis(n1), _cuis(n2)
    return bool({x for c in c1 for x in br.get(c, [])} & c2)


def tradename_link(n1: str, n2: str) -> bool:
    """A UMLS trade-name edge between the two names, or between one name and an ingredient of the other."""
    ix = _index_of()
    br = ix["bridge"]
    c1, c2 = _cuis(n1), _cuis(n2)
    i1 = set().union(*[_cuis(i) for i in ingredients(n1)]) if ingredients(n1) else set()
    i2 = set().union(*[_cuis(i) for i in ingredients(n2)]) if ingredients(n2) else set()
    b1 = {x for c in c1 for x in br.get(c, [])}
    b2 = {x for c in c2 for x in br.get(c, [])}
    return bool(b1 & (c2 | i2) or b2 & (c1 | i1))


def same_drug(e1: dict, e2: dict) -> bool:
    """One drug when the ingredient sets are equal; never when one set is a proper part of the other ("Acetaminophen" against "Acetaminophen-Codeine"); otherwise by a trade-name link, a whole-word containment of two single names, or the identity cluster of two single-ingredient names."""
    a, b = ingredients(e1["name"]), ingredients(e2["name"])
    if not a or not b:
        return False
    if a == b:
        return True
    if a < b or b < a:
        return False
    single = len(a) == 1 and len(b) == 1
    if single:
        x, y = next(iter(a)), next(iter(b))
        if f" {x} " in f" {y} " or f" {y} " in f" {x} ":
            return True
        if e1["cluster"] == e2["cluster"]:
            return True
    return tradename_link(e1["name"], e2["name"])


def _dose_desc(e: dict) -> str:
    parts = [e["strength"]] if e["strength"] else []
    if e["quantity"]:
        parts.append(f"{e['quantity']} per dose")
    if e["frequency"]:
        parts.append(e["frequency"])
    return ", ".join(parts) or "dose not stated"


CHANGE_KINDS = ("new_diagnosis", "both_diagnosis", "dx_second_not_first", "dx_both_lists",
                "med_added", "med_removed", "med_dose")


def _chunks(xs: list, n: int = MAX_NAMES):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def _joined(kind: str, prefix: str, entries: list, evidence_of) -> list[dict]:
    out = []
    for ch in _chunks(entries):
        out.append({"kind": kind, "text": f"{prefix}{', '.join(e['name'] for e in ch)}.",
                    "items": [e["name"] for e in ch],
                    "clusters": [e["cluster"] for e in ch],
                    "evidence": {"entries": [evidence_of(e) for e in ch]}})
    return out


def diagnosis_decisions(pid: str) -> list[dict]:
    """Each V2 diagnosis item with its two signals and the decision new_diagnosis / both_diagnosis / abstained."""
    rec = patient(pid)
    out = []
    for it in major_items(pid, "V2"):
        if it["kind"] != "diagnosis":
            continue
        sig = in_v1(rec, it)
        if sig["lexical"]:
            dec, why = "both_diagnosis", None
        elif sig["lexical_any"]:
            dec, why = "abstained", "abst_v1_match_not_a_diagnosis"
        elif sig["cluster"]:
            dec, why = "abstained", "abst_cluster_only"
        elif sig["raw"]:
            dec, why = "abstained", f"abst_raw_text_{sig['raw']}"
        elif sig["related"]:
            dec, why = "abstained", "abst_related"
        else:
            dec, why = "new_diagnosis", None
        out.append({**it, "signals": sig, "decision": dec, "abstain_reason": why})
    return out


def change_sentences(pid: str, debug: Counter | None = None) -> list[dict]:
    out = []
    if dx_rule() == "v2_lists":
        out += dx_list_sentences(pid, debug)
    else:
        dec = diagnosis_decisions(pid)
        for d in dec:
            if d["abstain_reason"]:
                _bump(debug, d["abstain_reason"])

        def ev_item(i):
            return {"name": i["name"], "clusters": i["clusters"], "section": i["section"],
                    "entry": i["sentence"], "v1_lexical": i["signals"]["lexical"],
                    "v1_cluster": i["signals"]["cluster"]}

        out += _joined("new_diagnosis", "New at the second admission: ",
                       [i for i in dec if i["decision"] == "new_diagnosis"], ev_item)
        out += _joined("both_diagnosis", "Present at both admissions: ",
                       [i for i in dec if i["decision"] == "both_diagnosis"], ev_item)

    m1, m2 = discharge_meds(pid, "V1"), discharge_meds(pid, "V2")
    if m1 is not None and m2 is not None:
        def ev_med(e):
            return {k: e[k] for k in ("name", "cluster", "strength", "quantity", "frequency",
                                      "entry")}
        overlap_on = med_switch("ingredient_overlap_abstain")

        def absent(e, others, key):
            """True: write e as absent from the other list; False: present or abstain."""
            if any(same_drug(e, x) for x in others):
                return False
            if overlap_on and any(med_overlap(e, x) for x in others):
                MED_ABSTAIN.append({"pid": pid, "kind": key, "name": e["name"]})
                _bump(debug, "med_abstain_overlap")
                return False
            return True
        out += _joined("med_added",
                       "On the discharge medication list of the second admission and not of the first: ",
                       [e for e in m2 if absent(e, m1, "med_added")], ev_med)
        out += _joined("med_removed",
                       "On the discharge medication list of the first admission and not of the second: ",
                       [e for e in m1 if absent(e, m2, "med_removed")], ev_med)
        for e2 in m2:
            same = [x for x in m1 if same_drug(x, e2)]
            e1 = next((x for x in same if same_ingredients(x["name"], e2["name"])), None)
            if e1 is None:
                if same:
                    _bump(debug, "med_same_drug_no_dose_compare")
                continue
            diff = [k for k in ("strength", "quantity", "frequency")
                    if e1[k] and e2[k] and _cmp(e1[k]) != _cmp(e2[k])]
            if diff:
                label = e1["name"] if _norm(e1["name"]) == _norm(e2["name"]) else \
                    f"{e1['name']} ({e2['name']} at the second discharge)"
                out.append({"kind": "med_dose",
                            "text": f"{label}: {_dose_desc(e1)} at the first discharge; "
                                    f"{_dose_desc(e2)} at the second.",
                            "items": [e1["name"]], "clusters": [e2["cluster"]],
                            "evidence": {"differs": diff, "v1": ev_med(e1), "v2": ev_med(e2)}})
    rank = {k: i for i, k in enumerate(CHANGE_KINDS)}
    return sorted(out, key=lambda s: rank[s["kind"]])


MED_ABSTAIN: list = []


def _ingredient_words(name: str) -> set:
    """Content words of the ingredients: words of 5+ letters that are not salt or form words; an ingredient of salt words only ("Calcium Carbonate", "Potassium Chloride") gives its first word (the cation)."""
    out = set()
    for i in ingredients(name):
        w = [x for x in _norm(i).split() if len(x) >= 5 and x not in SALT_FORM]
        if not w:
            first = (_norm(i).split() or [""])[0]
            w = [first] if len(first) >= 5 else []
        out |= set(w)
    return out


def med_overlap(e1: dict, e2: dict) -> bool:
    """The two entries share an ingredient (a single drug inside a combination, a combination split into its parts, the same vitamin or mineral) or a trade-name link, but same_drug does not join them: the comparison of the lists is not certain."""
    return bool(_ingredient_words(e1["name"]) & _ingredient_words(e2["name"])) or \
        tradename_link(e1["name"], e2["name"])


GENERIC_ACTION = {"placement", "insertion", "removal", "replacement", "repair", "revision", "exchange",
                  "guidance", "drainage", "evaluation", "assessment", "intervention", "operation",
                  "surgery", "procedure", "imaging", "scan", "study", "injection", "monitoring",
                  "management", "workup", "consultation", "consult", "placement"}
SECTION_WORDS = {"history", "hospital course", "discharge", "diagnosis", "diagnoses", "medications",
                 "allergies", "plan", "assessment", "impression", "procedures", "procedure", "findings",
                 "other", "active", "resolved", "problems", "problem list", "issues", "past medical history",
                 "pmh", "hpi", "a/p", "disposition", "condition", "followup", "follow up", "instructions"}
SERVICE_WORDS = {"service", "team", "clinic", "department", "consult", "consultation", "interventional", "general"}
SPECIALTY_RX = re.compile(r"(?:ology|iatry)$")
TRAIL_FUNC_RX = re.compile(r"(?:\b(?:of|to|with|and|or|for|at|in|on|by|from|the|secondary|due|"
                           r"related|including|s/p|vs|versus|without|w/|after|into|as)|[-,/&+:])\s*$", re.I)
LEAD_CONT_RX = re.compile(r"^(?:(?:of|and|or|with|to|for|in|on|at|by|from)\s|"
                          r"(?:disease|disorder|syndrome|failure|infection|insufficiency)\s*,)", re.I)
SENT_BREAK_RX = re.compile(r"[A-Za-z]{2,}\.\s+\S")
INNER_DASH_RX = re.compile(r"(?:^|\s)-\s*[A-Za-z].*\s-\s*[A-Za-z]|^\s*-")
FRAGMENT_LOG: list = []


def _has_cui(item: dict) -> bool:
    return any(str(c or "").startswith("C") and not str(c).startswith("name:")
               for c in (item.get("clusters") or [item.get("cluster")]))


def fragment_reason(item: dict) -> str | None:
    """None when the name may enter a fixed sentence, else the rule that drops it. (a) a single generic word without a UMLS concept in the engine's record; (b) a heading or section word, a name made only of generic head nouns, a name cut short (by the character cap, or ending on a function word, or with an open bracket), a wrapped continuation, several entries joined, or a service."""
    import check as _C
    name = _clean(item.get("name") or "")
    low = name.lower().strip(" .;:")
    toks = re.findall(r"[a-z]+", low)
    if not toks:
        return "b_empty"
    if len(toks) == 1 and not _has_cui(item) and (toks[0] in _C.GENERAL or toks[0] in GENERIC_HEADS
                                                   or toks[0] in GENERIC_NAMES or toks[0] in GENERIC_ACTION):
        return "a_single_generic_no_cui"
    if low in SECTION_WORDS or SUBHEAD_RX.match(name) or name.endswith(":"):
        return "b_heading"
    if all(t in GENERIC_HEADS or t in GENERIC_NAMES or t in SECTION_WORDS for t in toks):
        return "b_generic_only"
    full = _clean(item.get("sentence") or "").rstrip(" .,;:") if item.get("kind") == "diagnosis" else name
    if item.get("kind") == "diagnosis" and full and name != full:
        return "b_cut_by_cap"
    if name.count("(") > name.count(")"):
        return "b_open_bracket"
    if TRAIL_FUNC_RX.search(name):
        return "b_ends_on_function_word"
    if LEAD_CONT_RX.match(name):
        return "b_wrapped_continuation"
    if SENT_BREAK_RX.search(name) or INNER_DASH_RX.search(name):
        return "b_joined_entries"
    if any(SPECIALTY_RX.search(t) for t in toks) and all(t in SERVICE_WORDS or SPECIALTY_RX.search(t)
                                                         for t in toks):
        return "b_service"
    return None


def fragment_ok(item: dict, where: str, pid: str = "") -> bool:
    if not fragment_filter_on():
        return True
    r = fragment_reason(item)
    if r:
        FRAGMENT_LOG.append({"pid": pid, "where": where, "name": item.get("name"),
                             "kind": item.get("kind"), "rule": r})
    return r is None


LINKER_RX = re.compile(r"\s*(?:\b(?:s/p|status post|secondary to|due to|from|with|w/|without|after|of|in|on|at|"
                       r"for|related to|associated with|complicated by|c/b|vs\.?|versus|requiring|"
                       r"resulting in|leading to)\b|[,;(:]|\s-\s)", re.I)
LEAD_PREFIX_RX = re.compile(r"^\s*(?:h/o|hx of|history of|s/p|s\\p|status post|r/o|rule out)\b\.?\s*", re.I)


def _pl(w: str) -> str:
    return w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w


def _cw2(s: str) -> set:
    return {_pl(w) for w in content_words(s)}


def head2(name: str) -> str | None:
    """The head noun: the last content word (generic nouns included) of the part before the first linking word ("LGIB secondary to diverticulosis" -> lgib), after a leading "s/p" or "h/o"; plural folded."""
    core = LEAD_PREFIX_RX.sub("", name or "")
    m = LINKER_RX.search(core)
    part = core[:m.start()] if m and m.start() > 0 else core
    w = content_words(part, keep_generic=True) or content_words(core, keep_generic=True)
    return _pl(w[-1]) if w else None


def word_strong(a: str, b: str) -> bool:
    """Head nouns equal, and the content words of one name inside the other's or at least two shared: never one shared word only."""
    if _norm(LEAD_PREFIX_RX.sub("", a)) == _norm(LEAD_PREFIX_RX.sub("", b)) and _norm(a):
        return True
    ha, hb = head2(a), head2(b)
    if not ha or ha != hb:
        return False
    ca, cb = _cw2(a) | {ha}, _cw2(b) | {hb}
    return ca <= cb or cb <= ca or len(ca & cb) >= 2


def acronym_strong(a: str, b: str) -> bool:
    """One name is the acronym of the other's words, and it stands in the head part."""
    for x, y in ((a, b), (b, a)):
        ac = _acronym(LEAD_PREFIX_RX.sub("", x))
        if not (2 <= len(ac) <= 6) or len(re.findall(r"[A-Za-z]+", x)) < 2:
            continue
        core = LEAD_PREFIX_RX.sub("", y)
        m = LINKER_RX.search(core)
        part = core[:m.start()] if m and m.start() > 0 else core
        if re.search(rf"(?<![A-Za-z0-9]){ac}(?![A-Za-z0-9])", part):
            return True
    return False


def _entry_concepts(e: dict) -> set:
    return _concepts([e["name"]] + list(e.get("mentions") or []))


def dx_identity(e2: dict, e1: dict) -> dict:
    """The identity tests between a V2 list entry and a V1 list entry."""
    rel = _related_of()
    c2, c1 = _entry_concepts(e2), _entry_concepts(e1)
    shared_words = (_cw2(e2["name"]) & _cw2(e1["name"])) - {""}
    return {"word_head": word_strong(e2["name"], e1["name"]),
            "acronym": acronym_strong(e2["name"], e1["name"]),
            "engine_link": bool(set(e2.get("clusters") or []) & set(e1.get("clusters") or [])),
            "one_word": bool(shared_words) or lexical_match(e2["name"], e1["name"]),
            "umls_same": bool(c2 & c1),
            "umls_one_step": bool({c for c in c2 if set(rel.get(c, ())) & c1}
                                  | {c for c in c1 if set(rel.get(c, ())) & c2})}


DX_DECISIONS: dict = {}


def dx_list_decisions(pid: str) -> list[dict]:
    """Each entry of the V2 discharge diagnosis list: 'second_not_first', 'both', 'abstain' (the tests disagree about the V1 list), 'fragment', or none of these when a visit has no discharge diagnosis list (the list is empty)."""
    key = (pid)
    if key in DX_DECISIONS:
        return DX_DECISIONS[key]
    rec = patient(pid)
    e1s = _dx_entries(rec, "V1")
    e2s, seen = [], set()
    for e in _dx_entries(rec, "V2"):
        if e["name"].lower() not in seen:
            seen.add(e["name"].lower())
            e2s.append(e)
    out = []
    if not e1s or not e2s:
        DX_DECISIONS[key] = [{"name": e["name"], "decision": "no_list",
                              "why": "no V1 list" if not e1s else "no V2 list"} for e in e2s]
        return DX_DECISIONS[key]
    for e2 in e2s:
        d = {"name": e2["name"], "entry": e2["sentence"], "clusters": e2["clusters"]}
        if not fragment_ok(e2, "step3_dx", pid):
            d.update(decision="fragment", why=fragment_reason(e2))
            out.append(d)
            continue
        tests = [(e1["name"], dx_identity(e2, e1)) for e1 in e1s]
        strong = [(n, t) for n, t in tests if t["word_head"] or t["acronym"]]
        weak = [(n, t) for n, t in tests if any(t[k] for k in ("engine_link", "one_word", "umls_same",
                                                                "umls_one_step"))]
        if strong:
            d.update(decision="both", v1_match=strong[0][0],
                     why="word_head" if strong[0][1]["word_head"] else "acronym")
        elif weak:
            n, t = weak[0]
            d.update(decision="abstain", v1_match=n,
                     why="+".join(k for k in ("engine_link", "one_word", "umls_same", "umls_one_step") if t[k]))
        else:
            d.update(decision="second_not_first", why=None)
        out.append(d)
    DX_DECISIONS[key] = out
    return out


DX_PREFIX = {"dx_second_not_first": "On the discharge diagnosis list of the second admission and not of the first: ",
             "dx_both_lists": "On the discharge diagnosis lists of both admissions: "}


def dx_list_sentences(pid: str, debug: Counter | None = None) -> list[dict]:
    dec = dx_list_decisions(pid)
    for d in dec:
        _bump(debug, "dx2_" + d["decision"])
    out = []
    for kind, want in (("dx_second_not_first", "second_not_first"), ("dx_both_lists", "both")):
        ents = [d for d in dec if d["decision"] == want]
        for ch in _chunks(ents):
            out.append({"kind": kind, "text": f"{DX_PREFIX[kind]}{'; '.join(d['name'] for d in ch)}.",
                        "items": [d["name"] for d in ch], "clusters": [(d["clusters"] or [None])[0] for d in ch],
                        "evidence": {"entries": [{k: d.get(k) for k in ("name", "entry", "v1_match", "why")}
                                                 for d in ch]}})
    return out
