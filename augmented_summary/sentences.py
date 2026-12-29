"""The sentence splitter of the summaries: a line break, a bullet or a sentence end starts a new sentence."""
import re

ABBREVIATIONS = {a.lower() for a in (
    "Dr", "Mr", "Mrs", "Ms", "vs", "e.g", "i.e", "etc", "approx", "No", "pt", "Pt",
    "q.d", "b.i.d", "t.i.d", "q.i.d", "p.o", "i.v", "mg", "mcg", "mL", "St")}

_BULLET = re.compile(r"^(?:[-*•](?:\s+|$)|\d+[.)]\s+)")
_CANDIDATE = re.compile(r"[.!?](?=\s+[A-Z0-9\"'“‘(\[{])")
_LEADING = "\"'“‘([{"


def _keeps_together(block: str, i: int) -> bool:
    """True when the period at index i must not end a sentence."""
    if block[i] != ".":
        return False
    start = i
    while start > 0 and not block[start - 1].isspace():
        start -= 1
    token = block[start:i].lstrip(_LEADING)
    if not token:
        return False
    if re.fullmatch(r"[A-Z]", token):
        return True
    if token.lower() in ABBREVIATIONS:
        return True
    if re.fullmatch(r"\d+", token) and i + 1 < len(block) and block[i + 1].isdigit():
        return True
    return False


def _split_block(block: str) -> list:
    out, last = [], 0
    for m in _CANDIDATE.finditer(block):
        i = m.start()
        if _keeps_together(block, i):
            continue
        out.append(block[last:i + 1])
        last = i + 1
    out.append(block[last:])
    return out


def split_sentences(text: str) -> list:
    """Split a summary into sentences, in the order of the text."""
    text = (text or "").replace("**", "")
    sentences = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = _BULLET.match(line)
        if m:
            pieces = [line[m.end():]]
        else:
            pieces = _split_block(line)
        sentences.extend(p.strip() for p in pieces if p.strip())
    return sentences
