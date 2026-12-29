"""Claims and windows: how a summary is cut into claims, how a text is cut into windows of sentences, and the two
form checks (verbatim copying from the note and repeated lines)."""
import re

_CITE = re.compile(r"\[[AT]:[^\]]*\]")
_MD = re.compile(r"\*\*|__|`")
_LABEL = re.compile(r"^\s*[-*#\d.)\s]*([A-Z][A-Za-z /]{2,40}):\s*")
_SENT = re.compile(r"(?<=[.!?;])\s+")
_ENDER = re.compile(r"[.!?;](?:\s|$)")
_HEADER = re.compile(
    r"^\s*[-*#]*\s*(presenting problems?|findings|medications?|pertinent "
    r"negatives?|assessment|assessment and plan|plan|summary|labs?|laboratory "
    r"results?|vital signs?|examination|physical exam(?:ination)?|imaging|"
    r"allergies|symptoms|history|diagnos[ei]s|hospital course|procedures?|"
    r"follow.?up|discharge (?:diagnos[ei]s|medications?|condition|instructions))"
    r"\s*:?\s*$", re.I)
_LIST_LINE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s+")
_MIN_COMMAS = 3
_MIN_WORDS = 2
_MAX_SENT_WORDS = 60


def atomise(text: str) -> list:
    out = []
    for raw in (text or "").splitlines():
        line = _MD.sub("", _CITE.sub("", raw)).strip(" \t-*#")
        if not line or _HEADER.match(line):
            continue
        label = ""
        m = _LABEL.match(line)
        if m:
            label = m.group(1).strip()
            line = line[m.end():].strip()
            if not line:
                continue
        for part in (p.strip() for p in _SENT.split(line) if p.strip()):
            if not _ENDER.search(part) and part.count(",") >= _MIN_COMMAS:
                frags = [f.strip() for f in part.split(",")]
            else:
                frags = [part]
            for frag in frags:
                if len(frag.split()) >= _MIN_WORDS:
                    out.append(f"{label}: {frag}" if label else frag)
    return out


def unwrap(text: str) -> str:
    """Join wrapped lines inside a paragraph or list item."""
    paras, buf = [], []
    for line in (text or "").splitlines():
        s = line.strip()
        if not s or _LIST_LINE.match(line) or _LABEL.match(line):
            if buf:
                paras.append(" ".join(buf))
            buf = [s] if s else []
            continue
        buf.append(s)
    if buf:
        paras.append(" ".join(buf))
    return "\n".join(paras)


def sentences(text: str) -> list:
    """Sentences for premise windows: each unwrapped line (a paragraph, a list item or a heading) is split on sentence enders on its own, so heading and list lines without punctuation never merge into one oversized sentence."""
    out = []
    for line in unwrap(text).splitlines():
        for s in (x.strip() for x in _SENT.split(line) if x.strip()):
            w = s.split()
            out.extend(" ".join(w[i:i + _MAX_SENT_WORDS]) for i in range(0, len(w), _MAX_SENT_WORDS))
    return out


def windows(text: str, size: int = 3, stride: int = 1) -> list:
    ss = sentences(text)
    if len(ss) <= size:
        return [" ".join(ss)] if ss else []
    return [" ".join(ss[i:i + size]) for i in range(0, len(ss) - size + 1, stride)]


_WORD_RX = re.compile(r"[a-z0-9]+")


def _grams(text: str, n: int) -> list:
    t = _WORD_RX.findall((text or "").lower())
    return [tuple(t[i:i + n]) for i in range(len(t) - n + 1)]


def verbatim_overlap(summary: str, note: str, n: int = 8) -> float:
    g = _grams(summary, n)
    if not g:
        return 0.0
    bank = set(_grams(note, n))
    return sum(1 for x in g if x in bank) / len(g)


def duplicate_lines(summary: str) -> float:
    lines = [l.strip().lower() for l in (summary or "").splitlines() if l.strip()]
    if len(lines) < 2:
        return 0.0
    seen, dup = set(), 0
    for l in lines:
        if l in seen:
            dup += 1
        seen.add(l)
    return dup / len(lines)
