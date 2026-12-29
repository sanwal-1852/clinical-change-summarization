"""Learning from the corrections of a reviewer at the level of concept names: missed names, types and names that are not relevant."""
from __future__ import annotations

import collections
import json
import os
import re
from pathlib import Path
from typing import Iterable

_PUNCT = re.compile(r"[^\w\s]+")
_WS = re.compile(r"\s+")
_WORD = re.compile(r"\w+")

MAX_NGRAM = 6
_MEM_DIR = Path(os.environ.get(
    "KGP_MEMORY_DIR", str(Path(__file__).resolve().parents[1] / "data")))
DEFAULT_PATH = _MEM_DIR / "correction_memory.json"


def _singular(t: str) -> str:
    """English + Greco-Latin singularisation, as a rule and not a word list."""
    if len(t) <= 3:
        return t
    if t.endswith("ses") and len(t) > 4:
        return t[:-3] + "sis"
    if t.endswith(("ss", "us", "is")):
        return t
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith("es") and len(t) > 4 and t[-3] in "sxzo":
        return t[:-2]
    return t[:-1] if t.endswith("s") else t


def norm_key(surface: str) -> str:
    s = _WS.sub(" ", _PUNCT.sub(" ", (surface or "").lower())).strip()
    return " ".join(_singular(t) for t in s.split())


def learnable_as_add(key: str) -> bool:
    """Can this key be fired on string match alone?  A key with no lexical content of its own — pure digits, or too short to disambiguate — cannot.  This names no specific term; it is a property of the string."""
    if not key:
        return False
    if all(t.isdigit() for t in key.split()):
        return False
    return len(key.replace(" ", "")) >= 3


def overlaps(a0: int, a1: int, b0: int, b1: int) -> bool:
    return a0 < b1 and b0 < a1


def sec_key(section: str, key: str) -> str:
    """The (section, term) memory key, as ONE string so the store stays JSON."""
    import re
    from clinical_lexicon import SECTION_CANONICAL
    raw = re.sub(r"\s+", " ", section or "").strip().lower().rstrip(":")
    sec = SECTION_CANONICAL.get(raw, (section or "").strip().upper())
    return f"{sec}\t{key}"


class CorrectionMemory:
    """Accumulates annotator corrections and replays them onto engine output."""

    ACCEPTED = "accepted"
    WRONG = "wrong"
    NOT_RELEVANT = "not_relevant"
    ADDED = "added"

    SUPPRESS_MODES = ("global", "section", "never_accepted",
                      "section_never_accepted")

    def __init__(self, enable_suppress: bool = True,
                 suppress_mode: str = "section"):
        self.type_mem: dict[str, dict[str, int]] = {}
        self.add_mem: dict[str, dict[str, int]] = {}
        self.add_axes: dict[str, dict] = {}
        self.add_surface: dict[str, str] = {}
        self.sup_mem: dict[str, int] = {}
        self.pos_mem: dict[str, int] = {}
        self.sup_sec: dict[str, int] = {}
        self.pos_sec: dict[str, int] = {}
        self.n_observations = 0
        self.enable_suppress = enable_suppress
        if suppress_mode not in self.SUPPRESS_MODES:
            raise ValueError(f"suppress_mode {suppress_mode!r} not in "
                             f"{self.SUPPRESS_MODES}")
        self.suppress_mode = suppress_mode
        self.legacy_suppression = False
        self.n_sectionless = 0
        self._idx_cache: dict[str, dict] = {}

    @classmethod
    def load(cls, path: Path | str = DEFAULT_PATH, **kw) -> "CorrectionMemory":
        m = cls(**kw)
        p = Path(path)
        if p.exists():
            try:
                d = json.loads(p.read_text())
            except (json.JSONDecodeError, OSError):
                return m
            m.type_mem = {k: dict(v) for k, v in d.get("type_mem", {}).items()}
            m.add_mem = {k: dict(v) for k, v in d.get("add_mem", {}).items()}
            m.add_axes = d.get("add_axes", {})
            m.add_surface = d.get("add_surface", {})
            m.sup_mem = d.get("sup_mem", {})
            m.pos_mem = d.get("pos_mem", {})
            m.sup_sec = d.get("sup_sec", {})
            m.pos_sec = d.get("pos_sec", {})
            m.n_observations = d.get("n_observations", 0)
            m.legacy_suppression = (bool(m.sup_mem) and not m.sup_sec
                                    and m.suppress_mode.startswith("section"))
        return m

    def save(self, path: Path | str = DEFAULT_PATH) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps({
            "type_mem": self.type_mem, "add_mem": self.add_mem,
            "add_axes": self.add_axes, "add_surface": self.add_surface,
            "sup_mem": self.sup_mem, "pos_mem": self.pos_mem,
            "sup_sec": self.sup_sec, "pos_sec": self.pos_sec,
            "n_observations": self.n_observations,
        }, indent=1))
        tmp.replace(p)

    def _bump(self, store: dict, key: str, val: str) -> None:
        store.setdefault(key, {})
        store[key][val] = store[key].get(val, 0) + 1

    def observe(self, status: str, surface: str, object_type: str = "",
                axes: dict | None = None, section: str = "") -> None:
        """Record ONE annotator verdict."""
        k = norm_key(surface)
        if not k:
            return
        sk = sec_key(section, k)
        self.n_observations += 1
        if not (section or "").strip():
            self.n_sectionless += 1
        if status == self.NOT_RELEVANT:
            self.sup_mem[k] = self.sup_mem.get(k, 0) + 1
            self.sup_sec[sk] = self.sup_sec.get(sk, 0) + 1
            return
        if not object_type:
            return
        self._bump(self.type_mem, k, object_type)
        self.pos_mem[k] = self.pos_mem.get(k, 0) + 1
        self.pos_sec[sk] = self.pos_sec.get(sk, 0) + 1
        if status == self.ADDED and learnable_as_add(k):
            self._bump(self.add_mem, k, object_type)
            self.add_axes.setdefault(k, axes or {})
            self.add_surface.setdefault(k, surface)

    @staticmethod
    def _pick(r: dict, *names, default=""):
        """The GUI table and the visit store spell the same field differently (`Surface_Form` vs `surface_form`). Accept either rather than making the caller normalise, because a silent miss here degrades to 'learned nothing' and would be invisible."""
        for n in names:
            v = r.get(n)
            if v:
                return v
        return default

    def observe_visit_triples(self, triples: Iterable[dict],
                              manually_added: set | None = None) -> int:
        """Absorb one finished visit."""
        added = manually_added or set()
        n = 0
        for r in triples:
            st = self._pick(r, "review_status", "status")
            if not st:
                continue
            if self._pick(r, "assertion_id", "Assertion_ID") in added:
                st = self.ADDED
            self.observe(
                st,
                self._pick(r, "surface_form", "Surface_Form", "object", "Object"),
                self._pick(r, "category", "Category", "object_type"),
                {"polarity": self._pick(r, "polarity", "Polarity", default="affirmed"),
                 "experiencer": self._pick(r, "experiencer", "Experiencer", default="patient"),
                 "temporality": self._pick(r, "temporality", "Temporality", default="current"),
                 "course": self._pick(r, "course", "Course")},
                self._pick(r, "section", "Section"))
            n += 1
        return n

    observe_gui_rows = observe_visit_triples

    def _suppressed(self, k: str, section: str) -> bool:
        """Should this row be dropped?"""
        if self.suppress_mode.startswith("section"):
            sk = sec_key(section, k)
            sup, pos = self.sup_sec.get(sk, 0), self.pos_sec.get(sk, 0)
        else:
            sup, pos = self.sup_mem.get(k, 0), self.pos_mem.get(k, 0)
        if self.suppress_mode.endswith("never_accepted"):
            return sup >= 1 and pos == 0
        return sup > pos and sup >= 1

    def _majority(self, counts: dict | None) -> str | None:
        if not counts:
            return None
        return max(counts.items(), key=lambda kv: (kv[1], kv[0]))[0]

    def _ngram_index(self, body: str) -> dict[str, list[tuple[int, int]]]:
        hit = self._idx_cache.get(body)
        if hit is not None:
            return hit
        toks = [(m.start(), m.end()) for m in _WORD.finditer(body or "")]
        idx: dict[str, list[tuple[int, int]]] = {}
        for i in range(len(toks)):
            for n in range(1, MAX_NGRAM + 1):
                if i + n > len(toks):
                    break
                s, e = toks[i][0], toks[i + n - 1][1]
                k = norm_key(body[s:e])
                if k:
                    idx.setdefault(k, []).append((s, e))
        self._idx_cache[body] = idx
        return idx

    def apply(self, assertions: list, sections: dict | None = None,
              canon=None) -> list:
        """Rewrite engine output.  `assertions` are Assertion objects; `sections` maps raw section name -> body text and is required for the ADD channel."""
        canon = canon or (lambda s: (s or "").strip().upper())
        kept, stats = [], collections.Counter()
        for a in assertions:
            k = norm_key(getattr(a, "surface_form", ""))
            if self.enable_suppress and self._suppressed(
                    k, getattr(a, "section", "")):
                stats["suppressed"] += 1
                continue
            t = self._majority(self.type_mem.get(k))
            if t and t != getattr(a, "object_type", None):
                a.object_type = t
                stats["retyped"] += 1
            kept.append(a)

        if sections:
            new = self._added(kept, sections, canon)
            kept.extend(new)
            stats["added"] = len(new)
        self.last_stats = stats
        return kept

    def _added(self, existing: list, sections: dict, canon) -> list:
        from clinical_extractor import Assertion
        by_sec: dict[str, list[tuple[int, int]]] = collections.defaultdict(list)
        for a in existing:
            by_sec[canon(a.section)].append((a.char_start, a.char_end))

        out = []
        for raw_sec, body in (sections or {}).items():
            if not body:
                continue
            sec, idx = canon(raw_sec), self._ngram_index(body)
            taken: list[tuple[int, int]] = []
            for k, counts in self.add_mem.items():
                spans = idx.get(k)
                if not spans:
                    continue
                t = self._majority(counts)
                if not t:
                    continue
                for s, e in spans:
                    if any(overlaps(s, e, a, b) for a, b in by_sec.get(sec, [])):
                        continue
                    if any(overlaps(s, e, a, b) for a, b in taken):
                        continue
                    taken.append((s, e))
                    ax = self.add_axes.get(k, {})
                    out.append(Assertion(
                        assertion_id=f"LEARNED-{sec}-{s}-{e}",
                        doc_id=getattr(existing[0], "doc_id", "") if existing else "",
                        section=raw_sec, subject="Patient", subject_type="PATIENT",
                        relation="has_finding", object=self.add_surface.get(k, k),
                        object_type=t, surface_form=body[s:e],
                        polarity=ax.get("polarity", "affirmed"),
                        experiencer=ax.get("experiencer", "patient"),
                        temporality=ax.get("temporality", "current"),
                        course=ax.get("course", ""),
                        char_start=s, char_end=e, source="LEARNED"))
        return out

    def summary(self) -> str:
        n_sup = (len(self.sup_sec) if self.suppress_mode.startswith("section")
                 else len(self.sup_mem))
        s = (f"{self.n_observations} corrections · {len(self.type_mem)} phrases "
             f"· {len(self.add_mem)} add-terms · {n_sup} suppressed "
             f"({self.suppress_mode})")
        if self.legacy_suppression:
            s += ("  ⚠ pre-2026-08-10 store: no section-scoped rejections, so "
                  "suppression is idle until these notes are re-saved")
        if self.n_sectionless and self.suppress_mode.startswith("section"):
            s += (f"  ⚠ {self.n_sectionless} corrections arrived with no section "
                  f"and can never suppress — the caller must pass section=")
        return s
