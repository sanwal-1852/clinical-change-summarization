"""The cut step of the augmented summary: a sentence keeps its part that the note supports.

Two detectors are used in the final experiment. The follow-up detector removes a follow-up role or time that the note
does not state, and the number detector removes a number or time span that the note does not hold (for two visits it
also checks an interval against the visit dates). A cut sentence is replaced by its shortened text.
"""
from __future__ import annotations

import re
from datetime import date

import check as C
import record as R

DETECTORS = ("expansion", "number", "detail", "status", "follow_up", "list_item", "cause")
ITEM_TYPES = {"DISEASE", "SYMPTOM", "FINDING", "PROCEDURE", "MEDICATION", "LAB"}


def cut_config() -> dict:
    cfg = C.config()
    on = cfg.get("cut") or {}
    return {"enabled": bool(cfg.get("cut_enabled")),
            "detectors": {d: bool(on.get(d, True)) for d in DETECTORS}}


_PARA_RX = re.compile(r"\n\s*\n|\n(?=[ \t]*(?:\d{1,2}[.)]|[-*•])[ \t])")
_LINES: dict = {}


def note_lines(ctx: dict) -> list[dict]:
    """Sentences/lines of the note(s): {"visit", "section", "text", "wi"} in note order."""
    key = id(ctx)
    if key in _LINES:
        return _LINES[key]
    out = []
    for v, h, body in ctx["sections"]:
        for para in _PARA_RX.split(body):
            for s in C.split_sentences(re.sub(r"\s+", " ", para).strip()):
                out.append({"visit": v, "section": h, "text": s, "wi": C.WordIndex(s)})
    _LINES[key] = out
    return out


def _cw(s: str) -> list[str]:
    return [w for w in C.content_words(s)]


def mentions(line: dict, names: list[str]) -> bool:
    """The note line mentions the concept: at least half of its content words (loose)."""
    for n in names:
        cw = _cw(n)
        if cw and sum(line["wi"].has(w) for w in cw) * 2 >= len(cw):
            return True
    return False


def note_has(names: list[str], cui: str | None, ctx: dict) -> bool:
    """The note has the concept under any name."""
    names = [n for n in names if n]
    if not names:
        return True
    if any(R.lexical_match(x, y) for x in names for y in ctx["names"]):
        return True
    if C.cui_set(names, cui) & ctx["all_cuis"]:
        return True
    for n in names:
        cw = [w for w in re.findall(r"[a-z]+", n.lower()) if len(w) >= 4 and w not in C.GENERAL]
        if not cw:
            return True
        if sum(C.word_in_note(w, ctx) or _inside_note_word(w, ctx) for w in cw) * 2 >= len(cw):
            return True
        ab = re.findall(r"\b[A-Z][A-Za-z0-9]{1,6}\b", n)
        if ab and any(re.search(r"(?<![a-z0-9])" + re.escape(x.lower()) + r"(?![a-z0-9])",
                                ctx["low"]) for x in ab):
            return True
    return False


def _inside_note_word(w: str, ctx: dict) -> bool:
    """A summary word of 6+ letters (stemmed) inside a longer note word (statin/atorvastatin)."""
    st = C.stem(w)
    if len(st) < 5:
        return False
    return any(st in x for x in ctx["words"].words if len(x) > len(st))


def concepts(text: str, ass: list[dict], orig: str, offset: int) -> list[dict]:
    """Engine assertions of the sentence, re-located in the CURRENT text: {"start", "end", "surface", "names", "type", "polarity", "cui"}."""
    out, used = [], []
    for a in ass:
        cs, ce = a.get("char_start"), a.get("char_end")
        if not isinstance(cs, int):
            continue
        surf = orig[cs - offset:ce - offset] if 0 <= cs - offset < len(orig) else (a.get("surface_form") or "")
        if not surf.strip():
            continue
        for m in re.finditer(re.escape(surf), text, re.I):
            if any(m.start() < e and s < m.end() for s, e in used):
                continue
            used.append((m.start(), m.end()))
            out.append({"start": m.start(), "end": m.end(), "surface": m.group(0),
                        "names": [x for x in {a.get("object"), a.get("surface_form"), surf} if x],
                        "type": (a.get("object_type") or "").upper(), "polarity": a.get("polarity"),
                        "cui": a.get("cui")})
            break
    return sorted(out, key=lambda c: c["start"])


SEP_RX = re.compile(r",\s*(?:and|or)\s+|,\s+|\s+(?:and|or)\s+")
OPENERS = set("""including include includes included with of for on to from by had has have
underwent received revealed showed shows demonstrated experienced developed presented was were
is are as and or but then also plus despite required requiring after following in at into
treated managed given started placed diagnosed found noted history included showing revealing
indicated suggested confirmed due leading prompting resulting necessitating causing which
who that when while where""".split())
CLOSERS = set("""was were is are which who that with for in on to at after by from during
following despite while when as""".split())


def _words_back(text: str, pos: int, limit: int = 3) -> int:
    """Move the start left over up to `limit` modifier words (stop at an opener)."""
    start = pos
    for _ in range(limit):
        m = re.search(r"([A-Za-z0-9'\-]+)\s+$", text[:start])
        if not m or m.group(1).lower() in OPENERS or text[m.start() - 1:m.start()] in (",", "("):
            break
        if m.start() > 0 and text[m.start() - 1] not in " ":
            break
        start = m.start()
    return start


def chunks(text: str) -> list[dict]:
    """Text pieces between list separators: {"start", "end", "sep_after"}."""
    out, last = [], 0
    for m in SEP_RX.finditer(text):
        out.append({"start": last, "end": m.start(), "sep_after": m.group(0)})
        last = m.end()
    out.append({"start": last, "end": len(text.rstrip(" .")), "sep_after": ""})
    return out


def coordinations(text: str, is_item) -> list[list[dict]]:
    """Runs of 2+ coordinated items.  is_item(start, end) -> (s, e) of the item inside the piece, or None.  A middle piece is an item only when it is short."""
    ch = chunks(text)
    runs, cur = [], []
    for i, c in enumerate(ch):
        seg = text[c["start"]:c["end"]]
        it = is_item(c["start"], c["end"])
        ok = it is not None
        if ok and cur:
            w0 = (seg.split() or [""])[0].lower()
            ok = (len(seg.split()) <= 7 and it[0] <= c["start"] + 12 and w0 not in OPENERS
                  and not re.fullmatch(r"[a-z]+(?:ing|ed)", w0))
        if ok:
            s, e = it
            if cur:
                s = c["start"]
            cur.append({"start": s, "end": e, "chunk": c})
            if not c["sep_after"] or c["sep_after"].strip(" ,") not in ("and", "or", ""):
                pass
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = [] if it is None else [{"start": it[0], "end": it[1], "chunk": c}]
        if cur and not c["sep_after"]:
            break
    if len(cur) >= 2:
        runs.append(cur)
    good = []
    for run in runs:
        seps = [r["chunk"]["sep_after"] for r in run[:-1]]
        if not any(re.search(r"\b(and|or)\b", s) for s in seps):
            continue
        for r in run[:-1]:
            r["end"] = r["chunk"]["end"]
        good.append(run)
    return good


def rebuild(text: str, run: list[dict], keep: list[bool]) -> str:
    items = [text[r["start"]:r["end"]].strip() for r in run]
    kept = [x for x, k in zip(items, keep) if k]
    seps = [r["chunk"]["sep_after"] for r in run[:-1]]
    conj = "or" if seps and re.search(r"\bor\b", seps[-1]) else "and"
    oxford = bool(seps) and seps[-1].startswith(",")
    if len(kept) == 1:
        new = kept[0]
    elif len(kept) == 2:
        new = f"{kept[0]} {conj} {kept[1]}"
    else:
        new = ", ".join(kept[:-1]) + ("," if oxford else "") + f" {conj} {kept[-1]}"
    return text[:run[0]["start"]] + new + text[run[-1]["end"]:]


def tidy(text: str) -> str:
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([,.;:)])", r"\1", t)
    t = re.sub(r"([,;])\s*([,.;])", r"\2", t)
    t = re.sub(r"\b(and|or|with|which|who|that|including|of|to|for|but)\s*([.;])", r"\2", t, flags=re.I)
    t = re.sub(r",\s*(and|or)\s*([.;])", r"\2", t)
    t = re.sub(r"\b(and|or)\s+(and|or)\b", r"\1", t, flags=re.I)
    t = re.sub(r"^[,;\s]+", "", t)
    t = re.sub(r"^(and|or|but|with|which)\s+", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip()
    if t and not t.endswith((".", "!", "?")):
        t = t.rstrip(",;:") + "."
    if t:
        t = t[0].upper() + t[1:]
    t = re.sub(r"(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\bDr)(?<!\bSt)\.\s+([a-z])", lambda m: ". " + m.group(1).upper(), t)
    return t


ABBR_RX = re.compile(r"\(([A-Z][A-Za-z0-9\-/\.]{1,9})\)")
LONG_AFTER_RX = re.compile(r"\b([A-Z][A-Za-z0-9\-/]{1,9})\s*\(([A-Za-z][^()]{3,80})\)")


def _long_form_before(text: str, pos: int, abbr: str) -> tuple[int, str] | None:
    letters = [c.lower() for c in abbr if c.isalpha()]
    words = list(re.finditer(r"[A-Za-z][A-Za-z'\-]*", text[:pos]))
    if not letters or not words:
        return None
    for k in range(1, min(7, len(words)) + 1):
        w = words[-k]
        if w.group(0)[0].lower() == letters[0] and k >= min(len(letters), 2) - 1:
            if text[w.start():pos].strip().count(",") == 0:
                return w.start(), text[w.start():pos].strip()
    return None


def _note_has_long(long_form: str, ctx: dict) -> bool:
    cw = [w for w in re.findall(r"[a-z]+", long_form.lower()) if len(w) >= 4]
    return all(C.word_in_note(w, ctx) for w in cw) if cw else True


def _note_has_abbr(abbr: str, ctx: dict) -> bool:
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(abbr.lower()) + r"(?![a-z0-9])", ctx["low"]))


def d_expansion(text, st):
    ctx, edits = st["ctx"], []
    for m in list(ABBR_RX.finditer(text))[::-1]:
        abbr = m.group(1)
        lf = _long_form_before(text, m.start(), abbr)
        if not lf:
            continue
        s, long_form = lf
        if _note_has_abbr(abbr, ctx) and not _note_has_long(long_form, ctx):
            edits.append({"detector": "expansion", "removed": long_form,
                          "why": f"note has {abbr}, not the long form"})
            text = text[:s] + abbr + text[m.end():]
    for m in list(LONG_AFTER_RX.finditer(text))[::-1]:
        abbr, long_form = m.group(1), m.group(2)
        if abbr.lower() in ("i", "a") or not re.search(r"[A-Z]{2}", abbr):
            continue
        if _note_has_abbr(abbr, ctx) and not _note_has_long(long_form, ctx):
            edits.append({"detector": "expansion", "removed": f"({long_form})",
                          "why": f"note has {abbr}, not the long form"})
            text = text[:m.start()] + abbr + text[m.end():]
    return text, edits


ORD = {w: i + 1 for i, w in enumerate("first second third fourth fifth sixth seventh eighth ninth "
                                       "tenth eleventh twelfth".split())}
DAYPOS_RX = re.compile(r"\s*,?\s*\b(?:on|by|during)\s+the\s+(" + "|".join(ORD) + r"|\d+(?:st|nd|rd|th))\s+"
                       r"(day|night|week)\s+of\s+(?:(?:his|her|the)\s+)?(?:hospitali[sz]ation|admission|"
                       r"hospital stay|stay)\b", re.I)
PHRASE_LEFT_RX = re.compile(r"(?:\b(?:for|of|to|at|in|on|within|about|approximately|nearly|roughly|"
                            r"around|over|after|by)\s+){0,2}$", re.I)
UNIT_RIGHT_RX = re.compile(r"^(?:\s*(?:-|to)\s*\d+(?:\.\d+)?)?\s*(?:%|°\s*[CF]|[a-zA-Z/]{1,8}(?:/[a-zA-Z]{1,5})?)?"
                           r"(?:\s+(?:later|apart|ago|earlier|after (?:(?:his|her|the) )?(?:first|initial|"
                           r"previous|prior) (?:admission|hospitali[sz]ation|discharge|visit)))?", re.I)


def _cut_span(text, s, e):
    """Remove text[s:e]; when the clause is left broken (a dangling preposition or verb before the cut), cut back to the previous clause boundary."""
    before = text[:s]
    if re.search(r"\b(?:to|down to|up to|of|at|was|were|is|are|reached|measuring)\s*$", before, re.I) \
            and not re.search(r"\b(?:for|in|within|after|approximately|about)\s*$", before, re.I):
        b = max(before.rfind(","), before.rfind(";"))
        s = b if b >= 0 else 0
    return text[:s] + text[e:]


def d_number(text, st):
    ctx, unit, edits = st["ctx"], st["unit"], []
    if unit == "LONG" and C.READMIT_RX.search(text):
        d1, d2 = (date.fromisoformat(x[:10]) for x in ctx["dates"])
        real = abs((d2 - d1).days)
        for days, kind, s, e in sorted(C._intervals(text), key=lambda x: -x[2]):
            bad = real > 0 and ((kind == "upper" and real > days * 1.35) or
                                (kind == "equal" and abs(days - real) / real > 0.35))
            if not bad:
                continue
            m = PHRASE_LEFT_RX.search(text[:s])
            s2 = m.start() if m else s
            r = UNIT_RIGHT_RX.match(text[e:])
            e2 = e + (r.end() if r else 0)
            r2 = re.match(r"\s*(?:(?:his|her|the)\s+)?(?:first|initial|previous|prior|index|last)\s+"
                          r"(?:admission|hospitali[sz]ation|discharge|visit|stay)", text[e2:], re.I)
            if r2:
                e2 += r2.end()
            if s2 > 0 and text[s2 - 1:s2] == " " and text[:s2].rstrip().endswith(","):
                s2 = text[:s2].rstrip().rfind(",")
            edits.append({"detector": "number", "removed": text[s2:e2].strip(" ,"),
                          "why": f"interval {days:.0f} d, dates give {real} d"})
            text = text[:s2] + text[e2:]
    for m in list(DAYPOS_RX.finditer(text))[::-1]:
        tok = m.group(1).lower()
        k = ORD.get(tok) or int(re.match(r"\d+", tok).group(0))
        if not re.search(rf"\b(?:hospital day|hd|day|pod|post-?op(?:erative)? day)\s*#?\s*{k}\b", ctx["low"]):
            edits.append({"detector": "number", "removed": m.group(0).strip(" ,"),
                          "why": "day position not in the note"})
            text = text[:m.start()] + text[m.end():]
    for tok, s, e in sorted(C.sentence_numbers(text), key=lambda x: -x[1]):
        v = C._num(tok)
        if any(abs(v - x) < 1e-9 for x in ctx["numbers"]):
            continue
        if re.match(r"-year-old|\s*year-old|-yo\b", text[e:e + 10]):
            s2, e2 = s, e + re.match(r"[\s-]*years?[\s-]*old", text[e:]).end()
        else:
            m = PHRASE_LEFT_RX.search(text[:s])
            s2 = m.start() if m else s
            r = UNIT_RIGHT_RX.match(text[e:])
            e2 = e + (r.end() if r else 0)
        edits.append({"detector": "number", "removed": text[s2:e2].strip(), "why": f"{tok} not in the note"})
        text = _cut_span(text, s2, e2)
    for m in list(C.NUMWORD_UNIT_RX.finditer(text))[::-1]:
        w, u = m.group(1).lower(), m.group(2).lower().rstrip("s")
        alts = {w, str(C.NUM_WORDS[w])}
        ualt = {"hr": "hour", "wk": "week", "yr": "year"}.get(u, u)
        if re.search(r"\b(?:" + "|".join(alts) + r")\s*(?:\(\d+\)\s*)?[\s-]*" + ualt[:3], ctx["low"]):
            continue
        if unit == "LONG" and C.READMIT_RX.search(text) and re.match(r"\s+(later|apart|after)", text[m.end():]):
            continue
        pm = PHRASE_LEFT_RX.search(text[:m.start()])
        s2 = pm.start() if pm else m.start()
        r = UNIT_RIGHT_RX.match(text[m.end():])
        e2 = m.end() + (r.end() if r and r.group(0).strip().lower().startswith(("later", "apart", "ago", "earlier", "after"))
                        else 0)
        edits.append({"detector": "number", "removed": text[s2:e2].strip(), "why": f"'{m.group(0)}' not in the note"})
        text = _cut_span(text, s2, e2)
    return text, edits


SIDE = {"left": ("left", "l", "lt", "lle", "lue", "lll", "lul"),
        "right": ("right", "r", "rt", "rle", "rue", "rll", "rul", "rml"),
        "bilateral": ("bilateral", "bilaterally", "bilat", "b", "both", "bibasilar", "bibasal"),
        "both": ("both", "bilateral", "bilaterally", "bilat")}
SEVERITY = ("severe", "severely", "mild", "mildly", "moderate", "moderately", "marked", "markedly",
            "significant", "significantly", "extensive", "massive", "slightly", "slight", "minimal")
DETAIL_RX = re.compile(r"\b(" + "|".join(list(SIDE) + list(SEVERITY)) + r")(-sided)?\b", re.I)
NEG_BEFORE_RX = re.compile(r"\b(no|not|without|nor|neither|denies|denied|negative for)\s+(\w+\s+)?$", re.I)


def d_detail(text, st):
    ctx, edits = st["ctx"], []
    lines = note_lines(ctx)
    for m in list(DETAIL_RX.finditer(text))[::-1]:
        word = m.group(1).lower()
        if NEG_BEFORE_RX.search(text[:m.start()]):
            continue
        con = next((c for c in st["concepts_fn"](text) if c["type"] in ITEM_TYPES and
                    (c["start"] <= m.start() < c["end"] or
                     (0 <= c["start"] - m.end() <= 15 and len(text[m.end():c["start"]].split()) <= 1
                      and not re.search(r"\b(?:in|of|to|for|with|and|or|at|on)\b", text[m.end():c["start"]], re.I)))),
                   None)
        if con is None:
            continue
        names = [re.sub(DETAIL_RX, "", n).strip() for n in con["names"]]
        names = [n for n in names if C.content_words(n)]
        if not names:
            continue
        hits = [ln for ln in lines if mentions(ln, names)]
        if not hits:
            continue
        alts = SIDE.get(word, (word, re.sub(r"ly$", "", word), word + "ly"))
        if any(any(a in ln["wi"].words for a in alts) or
               (word in SIDE and re.search(r"\b[lr]\s*[<>]\s*[lr]\b", ln["text"].lower())) or
               (word in ("left", "right") and re.search(r"\b" + word[0].upper() + r"[A-Z]{1,3}\b", ln["text"]))
               for ln in hits):
            continue
        e = m.end()
        if m.group(2):
            e = m.end()
        edits.append({"detector": "detail", "removed": text[m.start():e],
                      "why": f"'{word}' not in the note lines on {names[0]}"})
        text = text[:m.start()] + text[e:].lstrip()
        text = re.sub(r"\b([Aa])\s+(?=[aeiou])", r"\1n ", text)
    return text, edits


COURSE = {
    "resolved": r"resolved|resolution|resolving|cleared|subsided|no longer",
    "improved": r"improved|improvement|improving|better|normali[sz]ed|decreased|reduced|decreasing",
    "worsened": r"worsened|worsening|deteriorated|deterioration|progressed|progression|increased|increasing",
    "stable": r"stable|unchanged|stabili[sz]ed|stabili[sz]ation",
}
COURSE_RX = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in COURSE.items()}
ANY_COURSE = "|".join(f"(?:{v})" for v in COURSE.values())
WITH_COURSE_RX = re.compile(rf",?\s*\bwith\s+(?:(?:complete|full|gradual|eventual|subsequent)\s+)?"
                            rf"(resolution|improvement|worsening|stabili[sz]ation)\s+(?:of|in)\s+[^,.;]+", re.I)
WHICH_COURSE_RX = re.compile(rf",?\s*\b(?:which|that|all of which|both of which)\s+(?:(?:had|has|have|was|were|"
                             rf"eventually|subsequently|later|gradually|then)\s+)*({ANY_COURSE})\b[^,.;]*", re.I)
SUBJ_COURSE_RX = re.compile(rf"\b(?:has|had|was|were|is|are|eventually|subsequently|later|gradually|"
                            rf"then|\s)*\b({ANY_COURSE})\b", re.I)
NEWLY_RX = re.compile(r"\b(newly)\s+(?=diagnosed\b)|\b(new)\s+(?=diagnos[ie]s\s+of\b)|\b(new)(?=\s+diagnosis\b)", re.I)
PAST_HEAD_RX = re.compile(r"PAST|PMH|HISTORY OF", re.I)


def _course_class(word: str) -> str:
    for k, rx in COURSE_RX.items():
        if rx.fullmatch(word.strip()):
            return k
    return ""


def _course_supported(names_list: list[list[str]], cls: str, lines: list[dict]) -> bool:
    """Every concept has a note line that mentions it with a cue of the same class."""
    if not names_list:
        return True
    for names in names_list:
        if not any(mentions(ln, names) and COURSE_RX[cls].search(ln["text"]) for ln in lines):
            return False
    return True


def d_status(text, st):
    ctx, edits = st["ctx"], []
    lines = note_lines(ctx)
    for m in list(WITH_COURSE_RX.finditer(text))[::-1]:
        cls = _course_class(m.group(1))
        cons = [c["names"] for c in st["concepts_fn"](text) if m.start() <= c["start"] < m.end()
                and c["type"] in ITEM_TYPES]
        if cons and not _course_supported(cons, cls, lines):
            edits.append({"detector": "status", "removed": m.group(0).strip(" ,"),
                          "why": f"no '{cls}' cue for it in the note"})
            text = text[:m.start()] + text[m.end():]
    for m in list(WHICH_COURSE_RX.finditer(text))[::-1]:
        cls = _course_class(m.group(1))
        if re.match(r"\s+(?:to|into)\b", text[m.end(1):]):
            continue
        b = max(text.rfind(".", 0, m.start()), 0)
        cons = [c["names"] for c in st["concepts_fn"](text) if b <= c["start"] < m.start()
                and c["type"] in ITEM_TYPES and c["polarity"] == "affirmed"]
        cons = cons[-4:]
        if cons and not _course_supported(cons, cls, lines):
            edits.append({"detector": "status", "removed": m.group(0).strip(" ,"),
                          "why": f"no '{cls}' cue for these concepts in the note"})
            text = text[:m.start()] + text[m.end():]
    def is_res_item(s, e):
        mm = re.search(rf"\b(resolution|improvement|worsening)\s+(?:of|in)\s+", text[s:e], re.I)
        return (s + mm.start(), e) if mm else None
    for run in coordinations(text, is_res_item)[::-1]:
        keep = []
        for r in run:
            seg = text[r["start"]:r["end"]]
            mm = re.match(r"\s*(resolution|improvement|worsening)", seg, re.I)
            cons = [c["names"] for c in st["concepts_fn"](text) if r["start"] <= c["start"] < r["end"]
                    and c["type"] in ITEM_TYPES]
            keep.append(not (mm and cons and not _course_supported(cons, _course_class(mm.group(1)), lines)))
        if not all(keep) and any(keep):
            for r, k in zip(run, keep):
                if not k:
                    edits.append({"detector": "status", "removed": text[r["start"]:r["end"]].strip(),
                                  "why": "course not stated in the note"})
            text = rebuild(text, run, keep)
    for m in list(re.finditer(rf"\b({ANY_COURSE})\b", text, re.I))[::-1]:
        if re.match(r"(?:of|in)\b", text[m.end():].lstrip(), re.I) or \
                re.search(r"\b(?:which|that|with)\s+(?:\w+\s+){0,2}$", text[:m.start()], re.I):
            continue
        cls = _course_class(m.group(1))
        if cls != "resolved":
            continue
        if cls in ("improved", "worsened", "stable") and re.match(r"\s+\w", text[m.end():]) and \
                not re.match(r"\s+(?:by|on|after|with|over|and|to|in|at|during)\b", text[m.end():], re.I):
            continue
        b = max(text.rfind(",", 0, m.start()), text.rfind(";", 0, m.start()), -1)
        clause_cons = [c for c in st["concepts_fn"](text) if b < c["start"] < m.start()
                       and c["type"] in ITEM_TYPES and c["polarity"] == "affirmed"]
        if not clause_cons:
            continue
        con = clause_cons[-1]
        if _course_supported([con["names"]], cls, lines):
            continue
        e = len(text)
        nb = re.search(r"[,;]|\.(?=\s|$)", text[m.end():])
        if nb:
            e = m.end() + nb.start()
        s = b + 1 if b >= 0 else 0
        rest = text[e:]
        edits.append({"detector": "status", "removed": text[s:e].strip(),
                      "why": f"no '{cls}' cue for {con['surface']} in the note"})
        if s == 0:
            text = re.sub(r"^[,;\s]*(?:and|but|while)?\s*", "", rest)
        else:
            text = text[:s] + rest
    if st["unit"] in ("V1", "V2") and C.DISCHARGE_CUE_RX.search(text):
        meds = st["meds"]()
        if meds:
            secs = [b for v, h, b in ctx["sections"] if R.is_med_list_heading(h)]
            list_text = " ".join(secs)

            def is_med(s, e):
                c = next((c for c in st["concepts_fn"](text) if s <= c["start"] < e and c["type"] == "MEDICATION"), None)
                return (_words_back(text, c["start"], 2), max(c["end"], e if False else c["end"])) if c else None
            for run in coordinations(text, is_med)[::-1]:
                keep = []
                for r in run:
                    c = next((c for c in st["concepts_fn"](text) if r["start"] <= c["start"] < r["end"]
                              and c["type"] == "MEDICATION"), None)
                    cw = [w for n in c["names"] for w in C.tokens(n) if len(w) >= 3] if c else []
                    if not c or not cw or any(C.DRUG_CLASS_RX.match(w) or w in C.CLASS_MED for w in cw):
                        keep.append(True)
                        continue
                    a = {"object": c["names"][0], "surface_form": c["surface"], "cui": c["cui"]}
                    keep.append(C._on_list(a, meds, list_text))
                if not all(keep) and any(keep) and not C.STOP_CUE_RX.search(text):
                    for r, k in zip(run, keep):
                        if not k:
                            edits.append({"detector": "status", "removed": text[r["start"]:r["end"]].strip(),
                                          "why": "not on the discharge medication list"})
                    text = rebuild(text, run, keep)
    if st["unit"] in ("V1", "V2"):
        for m in list(NEWLY_RX.finditer(text))[::-1]:
            con = next((c for c in st["concepts_fn"](text) if c["start"] > m.end() and c["type"] in ITEM_TYPES), None)
            if not con:
                continue
            past = [ln for ln in note_lines(ctx) if PAST_HEAD_RX.search(ln["section"]) and mentions(ln, con["names"])]
            if past:
                g = m.group(1) or m.group(2) or m.group(3)
                edits.append({"detector": "status", "removed": g, "why": f"{con['surface']} is in the past history"})
                text = text[:m.start()] + text[m.start() + len(g):].lstrip(" -")
    return text, edits


FU_CUE_RX = re.compile(r"\b(follow[\s-]?ups?|followup|appointments?|referred to|referral|outpatient|"
                       r"clinic visit|to see|will see|see)\b", re.I)
ROLE_RX = re.compile(
    r"\b(?:(?:[a-z]+\s+)?(?:surgeons?|surgery(?:\s+clinic)?)|primary care(?:\s+(?:physician|provider|doctor|clinic))?|"
    r"pcp|physical therapy|occupational therapy|"
    r"[a-z]+(?:ology|ologists?|iatry|iatrists?|icians?)(?:\s+(?:clinic|consultation|team|service|follow[\s-]?up))?|"
    r"[a-z]{4,}ists?|specialists?|referring (?:physician|doctor)|(?:wound|transplant|[a-z]{5,}) clinic)\b", re.I)
ROLE_GENERAL = {"physician", "physicians", "clinician", "clinicians", "list", "lists", "assist", "exist",
                "insist", "consist", "persist", "resist", "dentist"}
FU_TIME_RX = re.compile(r",?\s*\b(?:in|within)\s+(?:about\s+|approximately\s+|the next\s+)?"
                        r"((?:\d+|" + "|".join(C.NUM_WORDS) + r"|a|one)(?:\s*(?:-|to|or)\s*(?:\d+|" +
                        "|".join(C.NUM_WORDS) + r"))?(?:\s*,\s*\d+)*(?:,?\s*and\s+\d+)?)\s+(day|week|month)s?"
                        r"(?:,?\s*respectively)?\b", re.I)
ROLE_STEM_RX = re.compile(r"(ologists?|ology|ological|iatrists?|iatry|icians?|ists?|ery|eons?)$")


ROLE_ABBREV = {"gastroenterolog": ["gi"], "cardiolog": ["cards"], "neurolog": ["neuro"],
               "orthop": ["ortho"], "hematolog": ["heme"], "oncolog": ["onc"], "endocrin": ["endo"],
               "pulmon": ["pulm"], "infectious": ["id"], "physical therapy": ["pt"],
               "occupational therapy": ["ot"], "urolog": ["uro"], "dermatolog": ["derm"],
               "rheumatolog": ["rheum"], "psychiatr": ["psych"], "ophthalmolog": ["ophtho"],
               "otolaryngolog": ["ent"], "primary care": ["pcp"]}
FU_HEAD_RX = re.compile(r"FOLLOW|INSTRUCTION|DISPOSITION|APPOINTMENT", re.I)
FU_LINE_RX = re.compile(r"\b(follow[\s-]?up|f/u|appointment|appt|call|see|clinic|visit|referr\w*|"
                        r"outpatient|weeks?|days?)\b", re.I)


def _fu_text(ctx: dict) -> str:
    """The note text about follow-up: lines of follow-up/instruction sections and lines with a follow-up cue.  The whole note when there is none."""
    key = "_fu_text"
    if key not in ctx:
        lines = [ln["text"] for ln in note_lines(ctx)
                 if FU_HEAD_RX.search(ln["section"]) or re.search(r"\b(follow[\s-]?up|f/u|appointment|appt|"
                                                                  r"referr\w*|outpatient)\b", ln["text"], re.I)]
        ctx[key] = re.sub(r"\s+", " ", " ".join(lines).lower()) if lines else ctx["low"]
    return ctx[key]


def _role_in_note(role: str, ctx: dict) -> bool:
    low = role.lower()
    ctx = dict(ctx, low=_fu_text(ctx))
    for full, shorts in ROLE_ABBREV.items():
        if full in low and any(re.search(r"\b" + re.escape(x) + r"\b", ctx["low"]) for x in shorts):
            return True
    if re.search(r"primary care|pcp", low):
        return bool(re.search(r"\bpcp\b|primary care|\bprimary\b.{0,20}\b(?:doctor|physician|provider)", ctx["low"]))
    words = [w for w in re.findall(r"[a-z]+", low) if w not in ("clinic", "consultation", "team", "service",
                                                                  "follow", "up", "referring")]
    if "referring" in low:
        return "referring" in ctx["low"]
    for w in words:
        st = ROLE_STEM_RX.sub("", w)
        st = st[:max(4, min(len(st), 7))]
        if w in ("surgeon", "surgeons", "surgery"):
            st = "surg"
        if not re.search(r"\b" + re.escape(st), ctx["low"]):
            return False
    return True


def _roles(text):
    out = []
    for m in ROLE_RX.finditer(text):
        r = m.group(0)
        if r.lower() in ROLE_GENERAL or r.lower().split()[0] in ("a", "an", "the", "this", "that"):
            continue
        if re.fullmatch(r"[a-z]{4,}ists?", r.lower()) and not r.lower().endswith(("ologist", "ologists", "iatrist",
                                                                                   "specialist", "specialists",
                                                                                   "therapist", "therapists")):
            continue
        out.append(m)
    return out


def d_follow_up(text, st):
    ctx, edits = st["ctx"], []
    if not FU_CUE_RX.search(text):
        return text, edits
    roles = _roles(text)
    if roles:
        def is_role(s, e):
            m = next((m for m in _roles(text) if s <= m.start() < e), None)
            if m:
                return (_words_back(text, m.start(), 2), e)
            c = next((c for c in st["concepts_fn"](text) if s <= c["start"] < e and c["type"] in ITEM_TYPES), None)
            return (_words_back(text, c["start"], 3), e) if c else None
        runs = coordinations(text, is_role)
        handled = []
        for run in runs[::-1]:
            keep = []
            for r in run:
                rm = [m for m in _roles(text) if r["start"] <= m.start() < r["end"]]
                keep.append(all(_role_in_note(m.group(0), ctx) for m in rm) if rm else True)
            if all(keep):
                continue
            for r, k in zip(run, keep):
                if not k:
                    edits.append({"detector": "follow_up", "removed": text[r["start"]:r["end"]].strip(),
                                  "why": "role not in the note"})
            if any(keep):
                text = rebuild(text, run, keep)
            else:
                text, ed = _cut_role_phrase(text, run[0]["start"], run[-1]["end"])
                edits += ed
        for m in list(_roles(text))[::-1]:
            if _role_in_note(m.group(0), ctx):
                continue
            edits.append({"detector": "follow_up", "removed": m.group(0), "why": "role not in the note"})
            text, ed = _cut_role_phrase(text, m.start(), m.end())
            edits += ed
    for m in list(FU_TIME_RX.finditer(text))[::-1]:
        nums = re.findall(r"\d+|" + "|".join(C.NUM_WORDS) + r"|\ba\b", m.group(1).lower())
        u = m.group(2).lower()
        ok = True
        for x in nums:
            alts = {x}
            if x in C.NUM_WORDS:
                alts.add(str(C.NUM_WORDS[x]))
            elif x.isdigit() and int(x) < len(C.NUM_WORDS):
                alts.add(list(C.NUM_WORDS)[int(x)])
            if x == "a":
                alts = {"a", "one", "1"}
            if not re.search(r"\b(?:" + "|".join(alts) + r")\b[^.\n]{0,15}?\b" + u, ctx["low"]):
                ok = False
        if not ok:
            edits.append({"detector": "follow_up", "removed": m.group(0).strip(" ,"),
                          "why": "follow-up time not in the note"})
            text = text[:m.start()] + text[m.end():]
    return text, edits


def _cut_role_phrase(text, s, e):
    """Cut the phrase that holds a role that the note does not have."""
    before = text[:s]
    co = re.search(r"(?:,\s*(?:and|or)?|\s+(?:and|or))\s+(?:(?:his|her|their|a|an|the|local|outside|own)\s+)*$",
                   before, re.I)
    if co and co.start() > 0 and not re.search(r"\b(with|by|see|to)\s*$", before[:co.start()], re.I):
        return text[:co.start()] + text[e:], []
    pm = re.search(r"\b(with|by|to see|see|to|for)\s+(?:(?:his|her|their|a|an|the|local|outside|own)\s+)*$",
                   before, re.I)
    if pm and (pm.group(1).lower() in ("see", "to see") or
               (pm.group(1).lower() == "to" and re.search(r"\breferred\s+to\s+\S*\s*$", before, re.I))):
        b = max(before.rfind(","), before.rfind(";"))
        nb = re.search(r"[,;]|\.(?=\s|$)", text[e:])
        e2 = e + nb.start() if nb else len(text)
        if b < 0:
            return "", [{"detector": "follow_up", "removed": text, "why": "the clause names only an absent role"}]
        return text[:b] + text[e2:], [{"detector": "follow_up", "removed": text[b:e2].strip(" ,"),
                                       "why": "the clause names only an absent role"}]
    if pm:
        s = pm.start()
    tail = re.match(r"\s+for\s+(?:a\s+)?(?:follow[\s-]?up|consultation|evaluation)\b", text[e:], re.I)
    if tail and pm and pm.group(1).lower() == "to":
        e += tail.end()
    return text[:s] + text[e:], []


def d_list_item(text, st):
    ctx, edits = st["ctx"], []

    def is_item(s, e):
        c = next((c for c in st["concepts_fn"](text) if s <= c["start"] < e and c["type"] in ITEM_TYPES
                  and c["polarity"] == "affirmed"), None)
        if not c:
            return None
        end = c["end"]
        m = re.match(r"((?:\s+(?!(?:" + "|".join(CLOSERS) + r")\b)[A-Za-z][A-Za-z\-]*){0,2})\s*$", text[end:e])
        if m:
            end = e
        p = re.match(r"\s*\([^()]*\)", text[end:])
        if p and end + p.end() <= e + 1:
            end += p.end()
        return (_words_back(text, c["start"], 3), end)
    for run in coordinations(text, is_item)[::-1]:
        keep = []
        for r in run:
            cons = [c for c in st["concepts_fn"](text) if r["start"] <= c["start"] < r["end"]
                    and c["type"] in ITEM_TYPES]
            cls = any(C.DRUG_CLASS_RX.match(w) or w in C.CLASS_MED
                      for c in cons for n in c["names"] for w in C.tokens(n))
            keep.append(cls or (any(note_has(c["names"], c["cui"], ctx) for c in cons) if cons else True))
        if all(keep) or not any(keep):
            continue
        for r, k in zip(run, keep):
            if not k:
                edits.append({"detector": "list_item", "removed": text[r["start"]:r["end"]].strip(),
                              "why": "item not in the note"})
        text = rebuild(text, run, keep)
    return text, edits


BACK_RX = re.compile(r"(?:,\s*)?(?:\b(?:likely|possibly|probably|presumably|most likely)\s+)?\b(due to|because of|"
                     r"secondary to|as a result of|caused by|attributed to|owing to|in the setting of|"
                     r"(?<=likely )related to|(?<=possibly )related to|(?<=probably )related to)\b", re.I)
FWD_RX = re.compile(r",?\s*\b(leading to|led to|resulting in|which resulted in|prompting|necessitating|causing)\b",
                    re.I)
GIVEN_RX = re.compile(r"^\s*(Given|Due to|Because of|Secondary to|As a result of)\b", re.I)
NOTE_CAUSE_RX = re.compile(r"\b(due to|because|secondary to|as a result|caused|attributed|owing to|in the setting of|"
                           r"from|2/2|d/t|likely|thought to be|felt to be|consistent with|leading to|led to|"
                           r"resulted|resulting|prompt\w*|necessitat\w*|causing|related to|given)\b", re.I)
NP_BAD_START = {"him", "her", "them", "it", "to", "the patient", "us", "he", "she"}


def _side_names(text, s, e, st):
    cons = [c["names"] for c in st["concepts_fn"](text) if s <= c["start"] < e]
    if not cons:
        cw = C.content_words(text[s:e])
        cons = [[w] for w in cw]
    return cons


def _loose_mention(wi, names) -> bool:
    return any(wi.has(w) for n in names for w in C.content_words(n) if len(w) >= 5)


ADMIT_EFFECT_RX = re.compile(r"\b(admi\w*|readmi\w*|present\w*|transferr\w*|hospitali\w*|returned|came)\b"
                             r"[^,;]*$", re.I)
CLAUSE_END_RX = re.compile(r"[,;]|\.(?=\s|$)|\s+and\s+(?=(?:was|were|had|has|is|remained|became|then|he|she|"
                           r"they|it|\w+ed)\b)|\s+(?:which|who|for which)\b", re.I)


def _cause_supported(effect, cause, st) -> bool:
    if not effect or not cause:
        return True
    lines = note_lines(st["ctx"])
    for i, ln in enumerate(lines):
        for win in ([ln], [ln, lines[i + 1]] if i + 1 < len(lines) and lines[i + 1]["visit"] == ln["visit"] else []):
            if not win:
                continue
            txt = " ".join(x["text"] for x in win)
            if not NOTE_CAUSE_RX.search(txt):
                continue
            wi = C.WordIndex(txt)
            fake = {"wi": wi}
            if any(_loose_mention(wi, n) for n in effect) and any(_loose_mention(wi, n) for n in cause):
                return True
    return False


def d_cause(text, st):
    edits = []
    g = GIVEN_RX.match(text)
    if g:
        c1 = text.find(",", g.end())
        while c1 >= 0 and re.match(r",\s*(?:including|such as|and|with)\b", text[c1:], re.I):
            c1 = text.find(",", c1 + 1)
        if c1 > 0:
            cause = _side_names(text, g.end(), c1, st)
            effect = _side_names(text, c1, len(text), st)
            if not _cause_supported(effect, cause, st):
                edits.append({"detector": "cause", "removed": text[:c1 + 1].strip(),
                              "why": "the note does not state this cause"})
                text = text[c1 + 1:].lstrip()
    for m in list(BACK_RX.finditer(text))[::-1]:
        if m.start() == 0:
            continue
        nb = CLAUSE_END_RX.search(text[m.end():])
        e = m.end() + nb.start() if nb else len(text)
        b = max(text.rfind(",", 0, m.start()), text.rfind(";", 0, m.start()), -1)
        if ADMIT_EFFECT_RX.search(text[b + 1:m.start()]):
            continue
        effect = _side_names(text, b + 1, m.start(), st)
        cause = _side_names(text, m.end(), e, st)
        if _cause_supported(effect, cause, st):
            continue
        edits.append({"detector": "cause", "removed": text[m.start():e].strip(" ,"),
                      "why": "the note does not state this cause"})
        text = text[:m.start()] + text[e:]
    for m in list(FWD_RX.finditer(text))[::-1]:
        b = max(text.rfind(".", 0, m.start()), -1)
        left = text[b + 1:m.start()]
        right = text[m.end():].strip()
        effect = _side_names(text, m.end(), len(text), st)
        cause = _side_names(text, b + 1, m.start(), st)
        if _cause_supported(effect, cause, st):
            continue
        first = (right.split() or [""])[0].lower()
        has_con = any(c["start"] >= m.end() for c in st["concepts_fn"](text))
        if right and has_con and first not in NP_BAD_START and not first.endswith("ing"):
            r = re.sub(r"^(?:a\s+diagnosis\s+of|the\s+diagnosis\s+of)\s+", "", right.rstrip(" ."), flags=re.I)
            new = text[:m.start()].rstrip(" ,") + ". There was also " + r[0].lower() + r[1:] + "."
            edits.append({"detector": "cause", "removed": m.group(1), "why": "the note does not state this link; split"})
        else:
            new = text[:m.start()].rstrip(" ,") + "."
            edits.append({"detector": "cause", "removed": text[m.start():].strip(" ,."),
                          "why": "the note does not state this link"})
        text = new
        break
    return text, edits


FNS = {"expansion": d_expansion, "number": d_number, "detail": d_detail, "status": d_status,
       "follow_up": d_follow_up, "list_item": d_list_item, "cause": d_cause}


def cut_sentence(pid: str, unit: str, n: int, sentence: str, ctx: dict,
                 detectors=None, per=None, offset: int | None = None) -> dict:
    """per: the cached engine assertions of this sentence (check.read_summary); offset: the sentence's start in the engine's body."""
    if detectors is None:
        cfg = cut_config()
        detectors = [d for d in DETECTORS if cfg["detectors"][d]]
    ass = per or []
    orig = sentence.replace("\n", " ")
    off = offset or 0
    st = {"ctx": ctx, "unit": unit, "pid": pid,
          "meds": lambda: R.discharge_meds(pid, unit)}
    st["concepts_fn"] = lambda t: concepts(t, ass, orig, off)
    text, edits = orig, []
    for d in DETECTORS:
        if d not in detectors:
            continue
        try:
            new, ed = FNS[d](text, st)
        except Exception as e:
            new, ed = text, []
            print(f"WARNING cut {d} {pid} {unit} {n}: {type(e).__name__}", file=sys.stderr)
        if ed and new is not None:
            text = new
            edits += ed
        if not text.strip():
            break
    if not edits:
        return {"text": sentence, "edits": []}
    text = tidy(text) if text.strip() else ""
    if "There was also" in text:
        parts = [p for p in C.split_sentences(text)]
        text = " ".join(tidy(p) for p in parts)
    elif len(text) > len(orig):
        return {"text": sentence, "edits": []}
    had = concepts(orig, ass, orig, off)
    if len(text.split()) < 4 or (had and not any(c["surface"].lower() in text.lower() for c in had)):
        text = ""
    return {"text": text, "edits": edits}


def sentence_offsets(sentences: list[str]) -> list[int]:
    out, pos = [], 0
    for s in sentences:
        out.append(pos)
        pos += len(s.replace("\n", " ")) + 1
    return out


def cut_unit(pid: str, unit: str, sentences: list[str], detectors=None) -> dict:
    """{n: result} for the sentences that at least one detector edits."""
    per = C.read_summary(pid, unit, sentences)
    ctx = C.context(pid, unit)
    offs = sentence_offsets(sentences)
    out = {}
    for n, s in enumerate(sentences, 1):
        r = cut_sentence(pid, unit, n, s, ctx, detectors, per[n - 1], offs[n - 1])
        if r["edits"]:
            out[n] = r
    return out
