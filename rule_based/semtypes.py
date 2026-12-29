"""The UMLS semantic types of a concept, read from MRSTY.RRF."""
from __future__ import annotations
import re
from collections import defaultdict
from pathlib import Path

REAL_CUI = re.compile(r"^C\d{7}$")


def load(cuis, mrsty) -> dict:
    """{cui: set of TUI} for the real CUIs in `cuis` (a CUI without a row has no entry)."""
    want = {c for c in cuis if REAL_CUI.match(c or "")}
    out = defaultdict(set)
    with Path(mrsty).open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            f = line.split("|", 2)
            if f[0] in want:
                out[f[0]].add(f[1])
    return dict(out)
