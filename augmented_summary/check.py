"""The delete step of the augmented summary.

The rule-based system reads every sentence of the summary. A sentence is removed when it holds a number that the note
does not contain (number_absent) or when it affirms a concept that the note negates, or the reverse
(polarity_conflict). When more than half of the sentences would be removed, the step removes nothing.
"""
from __future__ import annotations

import contextlib
import functools
import io
import re
from datetime import date

import record as R
from sentences import split_sentences
from settings import config

UNITS = ("V1", "V2", "LONG")
RULES = ("concept_absent", "number_absent", "polarity_conflict", "discharge_med")
CONCEPT_TYPES = {"DISEASE", "SYMPTOM", "FINDING", "PROCEDURE", "MEDICATION", "LAB"}


_EXTRACTOR = None
_READINGS: dict = {}


def _extractor():
    global _EXTRACTOR
    if _EXTRACTOR is None:
        from clinical_extractor import ClinicalExtractor
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            _EXTRACTOR = ClinicalExtractor()
    return _EXTRACTOR


_KEEP = ("object", "surface_form", "object_type", "polarity", "experiencer", "temporality",
         "cui", "char_start", "char_end")


def _plain(a) -> dict:
    d = a if isinstance(a, dict) else vars(a)
    return {k: d.get(k) for k in _KEEP}


def read_summary(pid: str, unit: str, sentences: list[str]) -> list[list[dict]]:
    """The assertions of the rule-based system for each sentence of a summary (index 0 = sentence 1).

    The summary is read as one section "SUMMARY"; each assertion is placed in its sentence by its position.
    """
    key = (pid, unit, tuple(sentences))
    if key in _READINGS:
        return _READINGS[key]
    body, spans, pos = "", [], 0
    for s in sentences:
        s1 = s.replace("\n", " ")
        spans.append((pos, pos + len(s1)))
        body += s1 + " "
        pos += len(s1) + 1
    body = body.rstrip()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assertions, _ = _extractor().extract("SUMMARY:\n" + body, doc_id=f"{pid}_{unit}_SUM")
    per = [[] for _ in sentences]
    for a in assertions:
        d = _plain(a)
        cs = d.get("char_start")
        if not isinstance(cs, int) or cs < 0:
            continue
        k = next((i for i, (s, e) in enumerate(spans) if s <= cs < e + 1), None)
        if k is not None:
            per[k].append(d)
    _READINGS[key] = per
    return per


GENERAL = set("""
patient patients admission admissions admitted hospital hospitalization course history
noted showed shows found treated treatment therapy management managed given started
continued stable status level levels value values result results test tests normal
abnormal elevated increased decreased high higher low lower mild moderate severe acute
chronic left right bilateral significant possible likely presumed known prior previous
recent new initial further follow followup multiple several other some also with
without from that this these those which while during after before following within
including include included evidence consistent suggestive concern concerning likely
condition conditions disease diseases disorder problem problems issue issues symptom
symptoms finding findings procedure procedures medication medications medicine medicines
drug drugs dose doses daily total time times year years month months week weeks days
hours body area side sign signs care unit service work workup evaluation exam
examination imaging study studies report reported underwent received require required
requiring needed further improvement improved worsening worsened episode episodes event
events change changes type well poor good positive negative presence present absent
regimen volume failure elevation elevated comfort issue measures measure supportive support
consultation consult consults care effect effects adverse stabilization stability stabilized
laboratory labs post plan plans comorbidities comorbidity complication complications
intensive clinic visits visit appointment appointments instructions monitoring course
baseline maintenance existing additional ongoing continued focus focused related
hemodynamic hemodynamically instability unstable reduction reduced increase decrease
control rate rates medical
""".split())
DRUG_CLASS_RX = re.compile(
    r"^(anti\w*|\w*inhibitors?|\w*blockers?|\w*suppress\w*|\w*softeners?|\w*pressors?|"
    r"statins?|ppis?|diuretics?|steroids?|corticosteroids?|bronchodilators?|analgesics?|"
    r"laxatives?|sedatives?|opioids?|narcotics?|nsaids?|immunosuppress\w*|supplement\w*|"
    r"replacement|pump|proton|beta|ace|channel|calcium|agents?|thinners?|nebuli[sz]ers?|"
    r"inhalers?|antibiotics?|anticoagula\w*|vasopress\w*|vasodilat\w*|insulin|fluids?|"
    r"electrolytes?|repletion|hydration|oxygen)$")


def is_class_word(w: str) -> bool:
    return bool(DRUG_CLASS_RX.match(w)) or w in CLASS_MED or w in GENERAL


ABBREV = {
    "hypertens": ["htn"], "hypotens": ["hypotn"], "diabet": ["dm", "iddm", "niddm", "dm2"],
    "hyperlipid": ["hld", "hl"], "hypercholest": ["hld", "chol"], "tachycard": ["tachy", "svt"],
    "bradycard": ["brady"], "fibrillat": ["afib", "af", "vf", "vfib"],
    "potassium": ["k", "hyperkal", "hypokal"], "sodium": ["na"], "creatinin": ["cr", "creat"], "hematocrit": ["hct"],
    "hemoglobin": ["hgb", "hb"], "leukocyt": ["wbc"], "platelet": ["plt"], "troponin": ["trop", "tnt", "tni"],
    "echocardiog": ["echo", "tte", "tee"], "electrocardiog": ["ekg", "ecg"], "catheteriz": ["cath"],
    "gastrointestin": ["gi"], "hematolog": ["heme"], "respirator": ["resp"], "pulmonar": ["pulm"],
    "pneumonia": ["pna"], "urinary": ["uti", "ua"], "infarct": ["mi", "stemi", "nstemi"],
    "intubat": ["ett", "intub"], "ventilat": ["vent"], "dialysis": ["hd", "crrt", "cvvh", "cvvhd"],
    "hemodialysis": ["hd"], "congestive": ["chf"], "obstructive": ["copd", "osa"],
    "embolism": ["pe"], "hepatit": ["hcv", "hbv", "hep"], "natriuret": ["bnp", "probnp"], "thrombosis": ["dvt"], "saturation": ["sat", "sats", "spo2", "o2"],
    "abdominal": ["abd"], "transfus": ["prbc", "prbcs", "ffp"], "magnesium": ["mg"],
    "phosph": ["phos"], "bicarbonat": ["hco3", "bicarb"], "glucose": ["bg", "fs", "fsbg"],
    "temperatur": ["temp", "tmax"], "febrile": ["fever"], "fever": ["febrile"],
    "shortness": ["sob", "doe"], "dyspnea": ["sob", "doe"], "nausea": ["n/v"], "vomit": ["n/v", "emesis"],
    "radiograph": ["cxr", "xray"], "tomograph": ["ct"], "resonance": ["mri"],
    "intensive": ["icu", "micu", "sicu", "ccu", "csru"], "physical": ["pt"], "occupational": ["ot"],
}
CLASS_MED = set("""
medication medications medicine medicines drug drugs agent agents therapy therapies
antibiotic antibiotics antibiotic antimicrobial antimicrobials analgesic analgesics
diuretic diuretics anticoagulant anticoagulants anticoagulation antihypertensive
antihypertensives steroid steroids insulin vitamin vitamins supplement supplements
fluids fluid oxygen pain control regimen iv oral home prescription prescriptions
""".split())
SUFFIXES = ("ations", "ation", "ities", "ity", "ically", "ical", "ness", "ments", "ment",
            "ings", "ing", "ies", "ied", "ed", "es", "s", "ic", "al", "ous", "ive", "ia", "y",
            "e")


def stem(w: str) -> str:
    for s in SUFFIXES:
        if w.endswith(s) and len(w) - len(s) >= 4:
            return w[: -len(s)]
    return w


def tokens(s: str) -> list[str]:
    return re.findall(r"[a-z]+", (s or "").lower())


def content_words(s: str) -> list[str]:
    return [w for w in tokens(s) if len(w) >= 4 and w not in GENERAL]


class WordIndex:
    def __init__(self, text: str):
        ws = set(tokens(text))
        self.words = ws
        self.p5 = {w[:5] for w in ws if len(w) >= 5}
        self.stems = {stem(w) for w in ws}

    def has(self, w: str) -> bool:
        if w in self.words or stem(w) in self.stems:
            return True
        return len(w) >= 5 and w[:5] in self.p5


NUM_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
NUM_WORDS_NOTE = dict(NUM_WORDS, thirteen=13, fourteen=14, fifteen=15, sixteen=16,
                      seventeen=17, eighteen=18, nineteen=19, twenty=20, thirty=30,
                      forty=40, fifty=50, sixty=60, seventy=70, eighty=80, ninety=90,
                      hundred=100)
TIME_UNIT = r"(hour|hr|day|week|wk|month|year|yr)s?"
UNIT_DAYS = {"hour": 1 / 24, "hr": 1 / 24, "day": 1, "week": 7, "wk": 7, "month": 30.44,
             "year": 365.25, "yr": 365.25}


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def note_numbers(text: str) -> set[float]:
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    out = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)}
    for w in tokens(text):
        if w in NUM_WORDS_NOTE:
            out.add(float(NUM_WORDS_NOTE[w]))
    return out


SENT_NUM_RX = re.compile(
    r"(?<![A-Za-z0-9.,/])(?<![A-Za-z]-)(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(?!\d)(?!(?:st|nd|rd|th)\b)"
    r"(?![A-Za-z]*\d)")
SLASH_NUM_RX = re.compile(r"(?<=\d/)(\d+(?:\.\d+)?)")
ORDINAL_ADM_RX = re.compile(r"\b(\d+)(?:st|nd|rd|th)?\s+(?:admission|hospitali[sz]ation|visit|stay)",
                            re.I)


def sentence_numbers(s: str) -> list[tuple[str, int, int]]:
    out = []
    for m in SENT_NUM_RX.finditer(s):
        out.append((m.group(1), m.start(1), m.end(1)))
    for m in SLASH_NUM_RX.finditer(s):
        out.append((m.group(1), m.start(1), m.end(1)))
    bad = {m.start(1) for m in ORDINAL_ADM_RX.finditer(s)}
    bad |= {m.start(1) for m in re.finditer(r"\((\d)\)", s)}
    return [x for x in out if x[1] not in bad]


_CTX: dict = {}


def _note_text(sections: dict) -> str:
    return "\n\n".join(f"{h}:\n{b}" for h, b in sections.items())


def _normalize(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", (s or "").lower())).strip()


def cui_set(names, own: str | None = None) -> set[str]:
    return set(_cui_set(tuple(sorted(n for n in names if n)), own or ""))


@functools.lru_cache(maxsize=None)
def _cui_set(names: tuple, own: str) -> frozenset:
    ix = R.RESOURCES["index"]
    out = set()
    if own and str(own).startswith("C"):
        out.add(own)
    for n in names:
        for c in ix["str2cui"].get(_normalize(n or ""), []):
            out.add(c)
    for c in list(out):
        out.update(ix["bridge"].get(c, []))
    return frozenset(out)


def context(pid: str, unit: str) -> dict:
    """What the rules know about the note of a unit: its text, words, numbers, dates and raw assertions."""
    key = (pid, unit)
    if key in _CTX:
        return _CTX[key]
    rec = R.patient(pid)
    notes = rec["notes"]
    vids = ("V1", "V2") if unit == "LONG" else (unit,)
    text = "\n\n".join(_note_text(notes[v]["sections"]) for v in vids)
    ass = []
    for v in vids:
        for a in rec["raw_assertions"][v]:
            a = dict(a)
            a["_cuis"] = cui_set([a.get("object"), a.get("surface_form")], a.get("cui"))
            a["_vid"] = v
            ass.append(a)
    dates = [notes[v]["visit_date"] for v in ("V1", "V2")]
    ctx = {"text": text, "low": re.sub(r"\s+", " ", text.lower()), "ass": ass,
           "words": WordIndex(text), "numbers": note_numbers(text), "vids": vids,
           "all_cuis": set().union(*[a["_cuis"] for a in ass]) if ass else set(),
           "names": sorted({n for a in ass for n in (a.get("object"), a.get("surface_form")) if n}),
           "dates": dates,
           "sections": [(v, h, b or "") for v in vids for h, b in notes[v]["sections"].items()]}
    pre: dict = {}
    for w in ctx["words"].words:
        if len(w) >= 4:
            pre.setdefault(w[:4], set()).add(w)
    ctx["prefixes"] = pre
    _CTX[key] = ctx
    return ctx


def _names(a: dict) -> list[str]:
    return [n for n in {a.get("object"), a.get("surface_form")} if n]


def note_matches(a: dict, ctx: dict) -> list[dict]:
    """Note assertions that match a summary assertion lexically or by identity."""
    names = _names(a)
    cuis = a.get("_cuis") if "_cuis" in a else cui_set(names, a.get("cui"))
    out = []
    for b in ctx["ass"]:
        if cuis & b["_cuis"] or any(R.lexical_match(x, y) for x in names for y in _names(b)):
            out.append(b)
    return out


def _is_patient(a: dict) -> bool:
    return (a.get("experiencer") or "patient").lower() == "patient"


def _paren_abbrev(sent: str, a: dict) -> list[str]:
    """The short form the summary gives in brackets right after the name: 'X (ABC)'."""
    sf = a.get("surface_form") or a.get("object") or ""
    i = sent.lower().find(sf.lower()) if sf else -1
    if i < 0:
        return []
    m = re.match(r"\s*\(([^()]{1,15})\)", sent[i + len(sf):])
    return [m.group(1).strip()] if m else []


def word_in_note(w: str, ctx: dict) -> bool:
    """A content word of the summary occurs in the note, loosely: same stem or first 5 letters, a note word of 4+ letters that begins the summary word (echo/echocardiogram), a note word of 6+ letters inside it (dialysis/hemodialysis), or a common abbreviation of it."""
    wi = ctx["words"]
    if wi.has(w):
        return True
    if any(w.startswith(p) for p in ctx["prefixes"].get(w[:4], ())):
        return True
    if len(w) >= 8 and any(w[i:i + j] in wi.words for j in range(6, len(w)) for i in range(1, len(w) - j + 1)):
        return True
    for full, shorts in ABBREV.items():
        if w.startswith(full) and any(sh in wi.words or f" {sh} " in ctx["low"]
                                      or (len(sh) >= 5 and sh[:4] in ctx["prefixes"]
                                          and any(x.startswith(sh) for x in ctx["prefixes"][sh[:4]]))
                                      for sh in shorts):
            return True
    return False


def rule_concept_absent(sent: str, ass: list[dict], ctx: dict, unit: str,
                        pid: str) -> bool:
    for a in ass:
        if a.get("polarity") != "affirmed" or (a.get("object_type") or "").upper() not in CONCEPT_TYPES:
            continue
        names = _names(a)
        if any(DRUG_CLASS_RX.match(w) for n in names for w in tokens(n)):
            continue
        cw = sorted({w for n in names for w in content_words(n) if not is_class_word(w)})
        if not cw:
            continue
        if any(word_in_note(w, ctx) for w in cw):
            continue
        ab = _paren_abbrev(sent, a)
        if ab and any(re.search(r"(?<![a-z0-9])" + re.escape(x.lower()) + r"(?![a-z0-9])", ctx["low"])
                      for x in ab):
            continue
        if any(R.lexical_match(x, y) for x in names for y in ctx["names"]):
            continue
        if cui_set(names, a.get("cui")) & ctx["all_cuis"]:
            continue
        return f"concept {names}"
    return False


READMIT_RX = re.compile(r"\b(re-?admi\w*|second (?:admission|hospitali[sz]ation|visit|stay)|"
                        r"subsequent (?:admission|hospitali[sz]ation)|next admission|"
                        r"returned|re-?present\w*|admitted again|presented again|came back)\b", re.I)
NWORD = r"(\d+(?:\.\d+)?|" + "|".join(NUM_WORDS) + r"|a|an)"
INTERVAL_RXS = [
    re.compile(rf"\b{NWORD}[\s-]+{TIME_UNIT}\s+(later|apart|after)\b", re.I),
    re.compile(rf"\b(within|after|in)\s+(?:about\s+|approximately\s+|nearly\s+|roughly\s+|"
               rf"less than\s+|just\s+|only\s+)?{NWORD}[\s-]+{TIME_UNIT}\b", re.I),
]
NUMWORD_UNIT_RX = re.compile(r"\b(" + "|".join(w for w in NUM_WORDS if w != "zero") + r")[\s-]+"
                             + TIME_UNIT + r"\b", re.I)


def _val(tok: str) -> float:
    t = tok.lower()
    if t in ("a", "an"):
        return 1.0
    return float(NUM_WORDS[t]) if t in NUM_WORDS else _num(tok)


def _intervals(sent: str) -> list[tuple[float, str, int, int]]:
    """(stated days, kind, start, end) of a stated interval between the admissions."""
    out = []
    for i, rx in enumerate(INTERVAL_RXS):
        for m in rx.finditer(sent):
            if i == 0:
                n, u, kind = m.group(1), m.group(2), "equal"
            else:
                n, u = m.group(2), m.group(3)
                kind = "upper" if m.group(1).lower() == "within" else "equal"
            u = u.lower().rstrip("s")
            out.append((_val(n) * UNIT_DAYS[u], kind, m.start(), m.end()))
    return out


def rule_number_absent(sent: str, ass: list[dict], ctx: dict, unit: str,
                       pid: str) -> bool:
    skip = []
    if unit == "LONG" and READMIT_RX.search(sent):
        d1, d2 = (date.fromisoformat(x[:10]) for x in ctx["dates"])
        real = abs((d2 - d1).days)
        for days, kind, s, e in _intervals(sent):
            skip.append((s, e))
            if real <= 0:
                continue
            if kind == "upper":
                if real > days * 1.35:
                    return f"interval within {days:.0f}d, real {real}d"
            elif abs(days - real) / real > 0.35:
                return f"interval {days:.0f}d, real {real}d" 
    for tok, s, e in sentence_numbers(sent):
        if any(a <= s < b for a, b in skip):
            continue
        v = _num(tok)
        if not any(abs(v - x) < 1e-9 for x in ctx["numbers"]):
            return f"number {tok}" 
    for m in NUMWORD_UNIT_RX.finditer(sent):
        if any(a <= m.start() < b for a, b in skip):
            continue
        w, u = m.group(1).lower(), m.group(2).lower().rstrip("s")
        alts = {w, str(NUM_WORDS[w])}
        ualts = {"hour": "(?:hour|hr)", "hr": "(?:hour|hr)", "week": "(?:week|wk)",
                 "wk": "(?:week|wk)", "year": "(?:year|yr)", "yr": "(?:year|yr)"}.get(u, u)
        rx = re.compile(r"\b(?:" + "|".join(alts) + r")\s*(?:\(\d+\)\s*)?[\s-]*" + ualts + r"s?\b")
        if not rx.search(ctx["low"]):
            return f"numword {m.group(0)}" 
    return False


NEG_OR_HYPO_RX = re.compile(
    r"\b(no|not|non|never|without|negative|excluding|excluded|ruled out|rule out|denie[sd]|deny|"
    r"absence|free of|unremarkable|if|monitor\w*|watch|return|call\w*|should|would|risk|"
    r"concern|suspect\w*|possible|possibly|unlikely|prevent\w*|prophylaxis)\b", re.I)
PRE_NEG_RX = re.compile(r"\b(no|not|without|negative for|denie[sd]|free of|absence of)\b"
                        r"(?:\W+\w+){0,4}\W*$", re.I)


def _neg_before(sent: str, a: dict) -> bool:
    """A negation word stands within five words before the concept in the sentence."""
    sf = a.get("surface_form") or a.get("object") or ""
    i = sent.lower().find(sf.lower()) if sf else -1
    return i >= 0 and bool(PRE_NEG_RX.search(sent[:i]))


def exact_matches(a: dict, ctx: dict) -> list[dict]:
    """Note assertions of the SAME concept: same normalised name or a shared UMLS id."""
    names = {R._norm(n) for n in _names(a)} - {""}
    cuis = cui_set(_names(a), a.get("cui"))
    return [b for b in ctx["ass"]
            if names & {R._norm(n) for n in _names(b)} or cuis & b["_cuis"]]


def rule_polarity_conflict(sent: str, ass: list[dict], ctx: dict, unit: str,
                           pid: str) -> bool:
    for a in ass:
        pol = a.get("polarity")
        if pol not in ("affirmed", "negated") or not _is_patient(a):
            continue
        if (a.get("object_type") or "").upper() not in CONCEPT_TYPES:
            continue
        if not any(not is_class_word(w) for n in _names(a) for w in content_words(n)):
            continue
        m = [b for b in exact_matches(a, ctx) if _is_patient(b)]
        if len(m) < 2:
            continue
        if pol == "affirmed" and all(b.get("polarity") == "negated" for b in m) \
                and not NEG_OR_HYPO_RX.search(sent):
            return f"affirmed {_names(a)} vs negated {[_names(b) for b in m][:3]}"
        if pol == "negated" and all(b.get("polarity") == "affirmed" for b in m) \
                and not STOP_CUE_RX.search(sent) and not CHANGE_CUE_RX.search(sent) \
                and _neg_before(sent, a):
            return f"negated {_names(a)} vs affirmed {[_names(b) for b in m][:3]}"
    return False


DISCHARGE_CUE_RX = re.compile(
    r"\bdischarged\b(?:\s+\w+){0,3}?\s+(?:on|with)\b|\bdischarge medications?\b|"
    r"\bmedications?\s+(?:at|on|upon)\s+discharge\b|\b(?:at|upon|on)\s+(?:the time of\s+)?discharge\b|"
    r"\bsent home\s+(?:on|with)\b|\bgoing home\s+(?:on|with)\b", re.I)
STOP_CUE_RX = re.compile(r"\b(stop\w*|discontinu\w*|held|hold\w*|d/c'?d|ceased|switched from|"
                         r"changed from|instead of|replaced|no longer|avoid\w*|allerg\w*)\b", re.I)


CHANGE_CUE_RX = re.compile(r"\b(ruled out|resolv\w*|later|subsequent\w*|no longer|cleared|"
                           r"improv\w*|after|resum\w*|restart\w*)\b", re.I)


def _on_list(a: dict, meds: list[dict], list_text: str = "") -> bool:
    names = _names(a)
    lt = " " + R._norm(list_text) + " "
    for n in names:
        nn = R._norm(n)
        if nn and (f" {nn} " in lt or any(len(w) >= 5 and f" {w}" in lt for w in nn.split())):
            return True
    cuis = cui_set(names, a.get("cui"))
    for e in meds:
        enames = list(e.get("names") or []) + [e["name"]]
        if cuis & cui_set(enames):
            return True
        etext = " " + R._norm(e.get("entry", "") + " " + " ".join(enames)) + " "
        for n in names:
            nn = R._norm(n)
            if nn and (f" {nn} " in etext or any(f" {w} " in etext for w in content_words(n)
                                                 if len(w) >= 5)):
                return True
    return False


def rule_discharge_med(sent: str, ass: list[dict], ctx: dict, unit: str,
                       pid: str) -> bool:
    if unit == "LONG" or not DISCHARGE_CUE_RX.search(sent):
        return False
    meds = R.discharge_meds(pid, unit)
    if not meds:
        return False
    secs = R.patient(pid)["notes"][unit]["sections"]
    list_text = " ".join(b or "" for h, b in secs.items() if R.is_med_list_heading(h))
    clauses = re.split(r";|\bbut\b|\bwhile\b|\bwhereas\b|\bhowever\b", sent)
    for a in ass:
        if (a.get("object_type") or "").upper() != "MEDICATION" or a.get("polarity") == "negated":
            continue
        cw = [w for n in _names(a) for w in tokens(n) if len(w) >= 3]
        if not cw or all(is_class_word(w) for w in cw) \
                or any(DRUG_CLASS_RX.match(w) or w in CLASS_MED for w in cw):
            continue
        sf = (a.get("surface_form") or a.get("object") or "").lower()
        cl = next((c for c in clauses if sf and sf in c.lower()), "")
        if STOP_CUE_RX.search(cl):
            continue
        if not _on_list(a, meds, list_text):
            return f"med {_names(a)}" 
    return False


DETAIL: dict = {}

RULE_FN = {"concept_absent": rule_concept_absent, "number_absent": rule_number_absent,
           "polarity_conflict": rule_polarity_conflict, "discharge_med": rule_discharge_med}


def flags(pid: str, unit: str, sentences: list[str], rules=None) -> dict:
    """{n: [codes]} for every sentence that at least one of `rules` flags."""
    rules = list(rules) if rules is not None else [r for r, on in config()["rules"].items() if on]
    per = read_summary(pid, unit, sentences)
    ctx = context(pid, unit)
    out = {}
    for i, (s, ass) in enumerate(zip(sentences, per), 1):
        codes = []
        for r in rules:
            d = RULE_FN[r](s, ass, ctx, unit, pid)
            if d:
                codes.append(r)
                DETAIL[(pid, unit, i, r)] = d
        if codes:
            out[i] = codes
    return out


def check_detail(pid: str, unit: str, sentences: list[str], rules=None) -> dict:
    """{"removed": {n: codes}, "abstained": bool, "flagged": {n: codes}}. More than half of the sentences flagged: nothing is removed (abstained)."""
    fl = flags(pid, unit, sentences, rules)
    frac = config()["max_removed_fraction"]
    n_claim = len(sentences)
    if fl and len(fl) > frac * n_claim:
        return {"removed": {}, "abstained": True, "flagged": fl}
    return {"removed": fl, "abstained": False, "flagged": fl}


def check_summary(pid: str, unit: str, sentences: list[str]) -> dict:
    return check_detail(pid, unit, sentences)["removed"]
