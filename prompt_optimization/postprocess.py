"""The word ceiling applied after generation: a summary above the ceiling loses its least important lines first."""
import re

_CITE = re.compile(r"\[[AT]:[^\]]*\]")

CEILING = 350

BANDS = [
    ("assessment_plan", re.compile(
        r"\b(assessment|impression|plan|start(ed|ing)?|increase|decrease|"
        r"titrat|continue|stop(ped)?|discontinue|refer|follow.?up|repeat|"
        r"consider|discharged? (to|on|home))\b", re.I)),
    ("medication", re.compile(
        r"\b\d+\s*(mg|mcg|g|units?|ml|meq)\b|\b(daily|twice|nightly|once daily|"
        r"as needed|prn|bid|tid|qid|q\d+h)\b", re.I)),
    ("diagnosis", re.compile(
        r"\b(diagnos|admitted (for|with)|presented with|secondary to|"
        r"status post|s/p|history of)\b", re.I)),
    ("abnormal_result", re.compile(
        r"\b(high|low|elevated|raised|reduced|abnormal|above|below|positive|"
        r"negative)\b.*\d|\d.*\b(high|low|elevated|raised|reduced)\b", re.I)),
    ("symptom", re.compile(
        r"\b(reports?|describes?|complain|symptom|pain|fatigue|dyspnea|"
        r"shortness of breath|cough|nausea|vomiting|dizz|fever|chills)\b", re.I)),
    ("denial", re.compile(r"\b(denies|denied|no |absent|not present|without|"
                          r"no history of)\b", re.I)),
    ("examination", re.compile(
        r"\b(examination|exam|palpable|reflex|sensation|auscultat|murmur|"
        r"edema|oedema|tender|pulse|vitals?)\b", re.I)),
    ("allergy", re.compile(r"\ballerg", re.I)),
    ("imaging", re.compile(r"\b(imaging|x.?ray|scan|ultrasound|ct|mri|"
                           r"radiograph|echo)\b", re.I)),
]
OTHER = len(BANDS)


def word_count(text: str) -> int:
    return len(_CITE.sub(" ", text or "").split())


def classify(line: str) -> int:
    for i, (_name, rx) in enumerate(BANDS):
        if rx.search(line):
            return i
    return OTHER


_SENT_END = re.compile(r"(?<=[.!?;])\s+")


def enforce(text: str, ceiling: int = CEILING) -> dict:
    """Drop whole units, lowest band first and latest first within a band, until the summary is inside the ceiling. A unit is a line; a line that alone exceeds the ceiling (a single long paragraph) is trimmed by whole sentences from its end instead, so enforcement can never empty a summary that has content within budget. Nothing is ever cut inside a sentence."""
    raw_words = word_count(text)
    lines = (text or "").splitlines()
    if raw_words <= ceiling:
        return {"summary": text, "raw_words": raw_words, "words": raw_words,
                "fired": False, "dropped": [], "n_dropped": 0}
    units = []
    for i, ln in enumerate(lines):
        if not ln.strip():
            continue
        band = classify(ln)
        parts = [ln] if len(ln.split()) <= ceiling else [s for s in _SENT_END.split(ln.strip()) if s]
        for j, s in enumerate(parts):
            units.append({"i": i, "j": j, "text": s, "band": band, "w": len(s.split()),
                          "whole_line": len(parts) == 1})
    order = sorted(units, key=lambda k: (-k["band"], -k["i"], -k["j"]))
    dropped, total = [], raw_words
    for k in order:
        if total <= ceiling:
            break
        dropped.append(k)
        total -= k["w"]
    drop_keys = {(k["i"], k["j"]) for k in dropped}
    kept_lines = []
    for i, ln in enumerate(lines):
        parts = [u for u in units if u["i"] == i and (u["i"], u["j"]) not in drop_keys]
        if not ln.strip():
            kept_lines.append(ln)
        elif parts:
            kept_lines.append(ln if parts[0]["whole_line"] else " ".join(u["text"] for u in parts))
    out = "\n".join(kept_lines).strip("\n")
    return {
        "summary": out, "raw_words": raw_words, "words": word_count(out),
        "fired": True, "n_dropped": len(dropped),
        "dropped": [{"band": BANDS[k["band"]][0] if k["band"] < OTHER else "other",
                     "line": k["text"].strip()} for k in dropped],
    }


def strip_thinking(text: str):
    think_chars = 0
    if "</think>" in text:
        head, _, tail = text.rpartition("</think>")
        think_chars, text = len(head), tail.strip()
    elif "<think>" in text:
        think_chars, text = len(text), ""
    return text, think_chars


def finish(decoded: str, at_cap: bool, ceiling: int = CEILING) -> dict:
    """Everything between a raw generation and a scored summary: strip a thinking block, drop a final line cut by the token cap, enforce the ceiling. One definition, used in the kernel and on the laptop."""
    text, think_chars = strip_thinking(decoded)
    cut_line = ""
    if at_cap and text:
        lines = text.splitlines()
        cut_line = lines[-1]
        text = "\n".join(lines[:-1]).strip()
    enf = enforce(text, ceiling)
    return {**enf, "think_chars": think_chars, "cut_line": cut_line}
