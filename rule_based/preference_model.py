"""A logistic regression model of the assertions that a reviewer marks as not relevant."""
from __future__ import annotations

import collections
import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

_MEM_DIR = Path(os.environ.get(
    "KGP_MEMORY_DIR", str(Path(__file__).resolve().parents[1] / "data")))
DEFAULT_PATH = _MEM_DIR / "preference_model.json"

MAX_KEEP_LOSS = 0.02
MIN_NOTES = 3
N_HASH = 4096

_CAT = ("source", "object_type", "polarity", "experiencer", "temporality")


def _pick(r: dict, *names, default=""):
    """The GUI table and the visit store spell fields differently (`Surface_Form` vs `surface_form`).  Accept either — a silent miss here degrades to 'learned nothing' and would be invisible."""
    for n in names:
        v = r.get(n)
        if v not in (None, ""):
            return v
    return default


def note_context(rows: Sequence[dict]) -> dict:
    """Per-note counts the structural features need.  Computed once per note."""
    by_concept = collections.Counter()
    secs = collections.defaultdict(set)
    by_sentence = collections.Counter()
    for r in rows:
        obj = _pick(r, "object", "Object", "surface_form", "Surface_Form")
        by_concept[obj] += 1
        secs[obj].add(_pick(r, "section", "Section"))
        s = _pick(r, "sentence", "Original_Sentence")
        if s:
            by_sentence[s] += 1
    return {"count": by_concept, "secs": secs, "sent": by_sentence}


def features(r: dict, ctx: dict) -> Dict[str, float]:
    q = r.get("qualifiers") or r.get("Qualifiers") or {}
    if not isinstance(q, dict):
        q = {}
    obj = _pick(r, "object", "Object", "surface_form", "Surface_Form")
    surf = _pick(r, "surface_form", "Surface_Form", "object", "Object")
    d = {f"{k}={_pick(r, k, k.title(), k.capitalize())}": 1.0 for k in _CAT}
    d[f"section={_pick(r, 'section', 'Section')}"] = 1.0
    d["exact"] = 1.0 if r.get("match_exact") else 0.0
    d["sim"] = float(r.get("match_similarity", 0.0) or 0.0)
    d["cov"] = float(r.get("match_coverage", 0.0) or 0.0)
    d["n_tok"] = min(len(str(surf).split()), 8) / 8.0
    d["has_qual"] = 1.0 if q else 0.0
    d["n_qual"] = min(len(q), 5) / 5.0
    for name in ("dose", "value", "abnormal", "route", "unit"):
        d[f"qual_{name}"] = 1.0 if name in q else 0.0
    d["abnormal_true"] = 1.0 if q.get("abnormal") == "true" else 0.0
    d["mention_count"] = min(ctx["count"].get(obj, 1), 8) / 8.0
    d["n_sections"] = min(len(ctx["secs"].get(obj, ())), 5) / 5.0
    d["n_co_sentence"] = min(
        ctx["sent"].get(_pick(r, "sentence", "Original_Sentence"), 1) - 1, 10) / 10.0
    d["bias"] = 1.0
    return d


def _bucket(name: str) -> int:
    """⚠ A STABLE hash.  Python's built-in `hash()` for strings is randomised per process (PYTHONHASHSEED), so coefficients saved in one GUI session would be indexed by different buckets in the next — the model would silently come back as noise after every restart.  crc32 is fixed for all time."""
    import zlib
    return zlib.crc32(name.encode("utf-8")) % N_HASH


def _vec(d: Dict[str, float]):
    import numpy as np
    x = np.zeros(N_HASH)
    for k, v in d.items():
        x[_bucket(k)] += v
    return x


class PreferenceModel:
    """Online keep/hide learner.  Degrades to 'hide nothing' whenever it is not confident, is untrained, or sklearn is unavailable."""

    def __init__(self, max_keep_loss: float = MAX_KEEP_LOSS,
                 min_notes: int = MIN_NOTES, enabled: bool = True):
        self.max_keep_loss = max_keep_loss
        self.min_notes = min_notes
        self.enabled = enabled
        self.n_notes = 0
        self.n_rows = 0
        self.n_kept = 0
        self.threshold: float = float("-inf")
        self._coef: Optional[list] = None
        self._intercept: float = 0.0
        self._cal: List[List[float]] = []
        self._model = None
        self.last_stats: collections.Counter = collections.Counter()

    @classmethod
    def load(cls, path: Path | str = DEFAULT_PATH, **kw) -> "PreferenceModel":
        m = cls(**kw)
        p = Path(path)
        if p.exists():
            try:
                d = json.loads(p.read_text())
            except (json.JSONDecodeError, OSError):
                return m
            m.n_notes = d.get("n_notes", 0)
            m.n_rows = d.get("n_rows", 0)
            m.n_kept = d.get("n_kept", 0)
            m.threshold = d.get("threshold", float("-inf"))
            m._coef = d.get("coef")
            m._intercept = d.get("intercept", 0.0)
            m._cal = d.get("calibration", [])[-20000:]
        return m

    def save(self, path: Path | str = DEFAULT_PATH) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(json.dumps({
            "n_notes": self.n_notes, "n_rows": self.n_rows,
            "n_kept": self.n_kept, "threshold": self.threshold,
            "coef": self._coef, "intercept": self._intercept,
            "calibration": self._cal[-20000:],
        }))
        tmp.replace(p)

    def _ensure(self):
        if self._model is not None:
            return self._model
        try:
            import numpy as np
            from sklearn.linear_model import SGDClassifier
        except Exception:
            return None
        m = SGDClassifier(loss="log_loss", alpha=1e-3,
                          learning_rate="optimal", random_state=20260810)
        if self._coef is not None:
            m.coef_ = np.array([self._coef])
            m.intercept_ = np.array([self._intercept])
            m.classes_ = np.array([0, 1])
            m.t_ = max(self.n_rows, 1)
        self._model = m
        return m

    def score(self, rows: Sequence[dict]):
        """P(kept) per row.  0.5 for everything when untrained — a flat score is never split by the threshold, so nothing gets hidden."""
        import numpy as np
        if not rows:
            return np.zeros(0)
        m = self._ensure()
        if m is None or self._coef is None:
            return np.full(len(rows), 0.5)
        ctx = note_context(rows)
        X = np.vstack([_vec(features(r, ctx)) for r in rows])
        try:
            return m.predict_proba(X)[:, 1]
        except Exception:
            return np.full(len(rows), 0.5)

    def hide_mask(self, rows: Sequence[dict]):
        """True where this annotator would almost certainly delete the row."""
        import numpy as np
        s = self.score(rows)
        if (not self.enabled or self.n_notes < self.min_notes
                or self.threshold == float("-inf")):
            return np.zeros(len(rows), dtype=bool)
        return s < self.threshold

    def observe(self, rows: Sequence[dict], kept: Sequence[int]) -> int:
        """One finished note.  `kept[i]` is 1 when the annotator kept row i."""
        import numpy as np
        if not rows:
            return 0
        m = self._ensure()
        if m is None:
            return 0
        trained = self._coef is not None
        pre = self.score(rows)
        if trained:
            self._cal.extend([[float(p), int(k)] for p, k in zip(pre, kept)])

        ctx = note_context(rows)
        X = np.vstack([_vec(features(r, ctx)) for r in rows])
        y = np.asarray(list(kept), dtype=int)
        try:
            m.partial_fit(X, y, classes=np.array([0, 1]))
        except Exception:
            return 0
        self._coef = m.coef_[0].tolist()
        self._intercept = float(m.intercept_[0])
        self.n_notes += 1
        self.n_rows += len(rows)
        self.n_kept += int(y.sum())
        self._recalibrate()
        return len(rows)

    def _recalibrate(self) -> None:
        """Highest cut that loses <= max_keep_loss of the KEEPs, on prequential scores only.  Cuts may only fall BETWEEN distinct score values."""
        import numpy as np
        if len(self._cal) < 50:
            return
        arr = np.array(self._cal[-4000:], dtype=float)
        s, k = arr[:, 0], arr[:, 1]
        if k.sum() == 0:
            self.threshold = float("-inf")
            return

        budget = self.max_keep_loss * k.sum()
        best = float("-inf")
        for cut in (0.01, 0.02, 0.05, 0.10, 0.20, 0.30, 0.40, 0.50):
            hidden = s < cut
            if not hidden.any():
                continue
            if float(((k == 1) & hidden).sum()) <= budget:
                best = cut
        self.threshold = best

    def summary(self) -> str:
        if self.n_notes < self.min_notes:
            return (f"learning ({self.n_notes}/{self.min_notes} notes) — "
                    f"hiding nothing yet")
        pct = "off" if self.threshold == float("-inf") else f"cut {self.threshold:.3f}"
        return (f"{self.n_notes} notes · {self.n_rows} rows · {pct} · "
                f"holds ≤{self.max_keep_loss:.0%} of your keeps")
