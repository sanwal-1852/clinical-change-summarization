"""Learning the corrected change labels of a reviewer."""
from __future__ import annotations

import collections
import json
import os
from dataclasses import replace
from pathlib import Path
from typing import Dict, Iterable, List, Optional

_MEM_DIR = Path(os.environ.get(
    "KGP_MEMORY_DIR", str(Path(__file__).resolve().parents[1] / "data")))
DEFAULT_PATH = _MEM_DIR / "transition_memory.json"

MIN_PURITY = 0.80
MIN_SUPPORT = 1

_IGNORED_STATUS = ("wrong",)


def signature(t) -> str:
    """The state tuple, as one string so the store stays JSON."""
    f = t.from_state if isinstance(t.from_state, dict) else {}
    c = t.to_state if isinstance(t.to_state, dict) else {}
    parts = (
        t.object_type or "",
        "1" if f else "0", "1" if c else "0",
        f.get("polarity", ""), f.get("course", ""), f.get("state_basis", ""),
        c.get("polarity", ""), c.get("course", ""), c.get("state_basis", ""),
        "1" if getattr(t, "copied_forward", False) else "0",
        "1" if getattr(t, "conflicted", False) else "0",
    )
    return "\t".join(parts)


class TransitionMemory:
    """Accumulates label verdicts and replays them onto the frozen diff."""

    def __init__(self, min_purity: float = MIN_PURITY,
                 min_support: int = MIN_SUPPORT, enabled: bool = True):
        self.mem: Dict[str, Dict[str, int]] = {}
        self.n_observations = 0
        self.n_relabels = 0
        self.min_purity = min_purity
        self.min_support = min_support
        self.enabled = enabled
        self.last_stats: collections.Counter = collections.Counter()

    @classmethod
    def load(cls, path: Path | str = DEFAULT_PATH, **kw) -> "TransitionMemory":
        m = cls(**kw)
        p = Path(path)
        if p.exists():
            try:
                d = json.loads(p.read_text())
            except (json.JSONDecodeError, OSError):
                return m
            m.mem = {k: dict(v) for k, v in d.get("mem", {}).items()}
            m.n_observations = d.get("n_observations", 0)
            m.n_relabels = d.get("n_relabels", 0)
        return m

    def save(self, path: Path | str = DEFAULT_PATH) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps({"mem": self.mem,
                                   "n_observations": self.n_observations,
                                   "n_relabels": self.n_relabels}, indent=1))
        tmp.replace(p)

    def observe(self, sig: str, label: str) -> None:
        if not sig or not label:
            return
        self.mem.setdefault(sig, {})
        self.mem[sig][label] = self.mem[sig].get(label, 0) + 1
        self.n_observations += 1

    def observe_transitions(self, rows: Iterable[dict]) -> int:
        """Absorb one finished visit from `gui._collect_transitions()`."""
        n = 0
        for r in rows:
            if r.get("review_status") in _IGNORED_STATUS:
                continue
            sig = r.get("signature") or ""
            if not sig:
                continue
            label = r.get("corrected_label") or r.get("original_label") or \
                r.get("label", "")
            if not label:
                continue
            self.observe(sig, label)
            if r.get("corrected_label"):
                self.n_relabels += 1
            n += 1
        return n

    def verdict(self, sig: str) -> Optional[str]:
        """The learned label for this signature, or None when the corrections do not agree well enough to overrule the engine."""
        c = self.mem.get(sig)
        if not c:
            return None
        total = sum(c.values())
        if total < self.min_support:
            return None
        label, k = max(c.items(), key=lambda kv: kv[1])
        return label if (k / total) >= self.min_purity else None

    def apply(self, transitions: List) -> List:
        """Relabel what has been learned.  Returns NEW Transition objects; the originals are not mutated, so a caller can always show both."""
        stats = collections.Counter()
        out = []
        for t in transitions:
            stats["seen"] += 1
            if not self.enabled:
                out.append(t)
                continue
            sig = signature(t)
            v = self.verdict(sig)
            if v and v != t.label:
                stats["relabelled"] += 1
                t = replace(t, label=v, basis="learned",
                            review_status=getattr(t, "review_status", "accepted"))
            elif v:
                stats["confirmed"] += 1
            else:
                stats["unknown"] += 1
            out.append(t)
        self.last_stats = stats
        return out

    def summary(self) -> str:
        firing = sum(1 for s in self.mem if self.verdict(s))
        return (f"{self.n_observations} transition verdicts · {len(self.mem)} "
                f"signatures · {firing} confident (purity ≥ "
                f"{self.min_purity:.0%}) · {self.n_relabels} relabels")
