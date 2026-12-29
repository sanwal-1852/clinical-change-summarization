"""GLiNER as an optional extra source of candidate mentions for the rule-based system."""
from __future__ import annotations

import os
from typing import List, Tuple

_LABELS = [
    "clinical finding",
    "physical examination finding",
    "sign",
    "symptom",
    "procedure",
    "laboratory test",
    "medication",
    "disease",
]
_LABEL_TYPE = {
    "clinical finding": "FINDING",
    "physical examination finding": "FINDING",
    "sign": "FINDING",
    "symptom": "SYMPTOM",
    "procedure": "PROCEDURE",
    "laboratory test": "LAB",
    "medication": "MEDICATION",
    "disease": "DISEASE",
}

_DEFAULT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "models", "gliner-biomed-large")


class GlinerTier:
    """Lazy-loaded zero-shot span proposer. Load once, reuse across notes."""

    def __init__(self, model_path: str = None, threshold: float = 0.35):
        self.model_path = (model_path
                           or os.environ.get("KGP_GLINER_MODEL")
                           or _DEFAULT_PATH)
        self.threshold = float(os.environ.get("KGP_GLINER_THRESHOLD", threshold))
        self._model = None

    def _load(self):
        if self._model is None:
            from gliner import GLiNER
            self._model = GLiNER.from_pretrained(self.model_path)
            self._model.eval()
        return self._model

    def spans(self, text: str) -> List[Tuple[int, int, str]]:
        """Return [(char_start, char_end, object_type)] for findings in `text`."""
        if not text.strip():
            return []
        model = self._load()
        out: List[Tuple[int, int, str]] = []
        for e in model.predict_entities(text, _LABELS, threshold=self.threshold):
            out.append((e["start"], e["end"],
                        _LABEL_TYPE.get(e["label"], "FINDING")))
        return out
