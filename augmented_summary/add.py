"""The add step of the augmented summary: fixed sentences for what the kept summary does not name.

For one visit these are the discharge diagnoses and procedures; for two visits the change sentences of the two
discharge lists. A sentence is not added when the kept summary already names its items.
"""
from __future__ import annotations

import re

import record as R
from check import WordIndex, content_words, stem

MAX_NAMES = 6


def _loose_has(w: str, words: set[str], p5: set[str], stems: set[str]) -> bool:
    return w in words or stem(w) in stems or (len(w) >= 5 and w[:5] in p5)


def is_named(text: str, name: str, cluster_names=()) -> bool:
    """The kept summary text names the item."""
    low = " " + R._norm(text) + " "
    nn = R._norm(name)
    if nn and f" {nn} " in low:
        return True
    cw = R.content_words(name)
    if cw:
        wi = WordIndex(text)
        head = cw[-1]
        hit = [w for w in cw if wi.has(w) or (len(w) < 4 and f" {w} " in low)]
        if wi.has(head) or f" {head} " in low:
            if len(hit) >= 0.6 * len(cw):
                return True
    for n in cluster_names:
        n = (n or "").strip()
        if len(R._norm(n)) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(R._norm(n)) + r"(?![a-z0-9])",
                                               R._norm(text)):
            return True
    return False


def _chunks(xs, n=MAX_NAMES):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def _one_visit(pid: str, unit: str, kept: list[str]) -> tuple[list[str], dict]:
    text = " ".join(kept)
    miss = {"diagnosis": [], "procedure": []}
    for it in R.major_items(pid, unit):
        if it["kind"] not in miss:
            continue
        if not is_named(text, it["name"], it.get("names") or []):
            miss[it["kind"]].append(it["name"])
    out, kinds = [], {"diagnosis": 0, "procedure": 0}
    for ch in _chunks(miss["diagnosis"]):
        out.append(f"Discharge diagnoses not named above: {'; '.join(ch)}.")
        kinds["diagnosis"] += 1
    for ch in _chunks(miss["procedure"]):
        out.append(f"Procedures not named above: {'; '.join(ch)}.")
        kinds["procedure"] += 1
    return out, kinds


def _long(pid: str, kept: list[str]) -> tuple[list[str], dict]:
    text = " ".join(kept)
    rec = R.patient(pid)
    out, kinds = [], {}
    for s in R.change_sentences(pid):
        t = s["text"]
        if s["kind"] == "both_diagnosis":
            keep = [n for n, c in zip(s["items"], s["clusters"])
                    if not is_named(text, n, R.names_of(rec, c) if c else ())]
            if not keep:
                continue
            if len(keep) < len(s["items"]):
                t = "Present at both admissions: " + ", ".join(keep) + "."
        out.append(t)
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    return out, kinds


def added_detail(pid: str, unit: str, kept: list[str]) -> tuple[list[str], dict]:
    return _long(pid, kept) if unit == "LONG" else _one_visit(pid, unit, kept)


def added_sentences(pid: str, unit: str, kept_sentences: list[str]) -> list[str]:
    return added_detail(pid, unit, kept_sentences)[0]


def _one_visit_full(pid: str, unit: str, kept: list[str]):
    """As _one_visit; with the fragment filter on, a name that fails it is not written."""
    text = " ".join(kept)
    miss = {"diagnosis": [], "procedure": []}
    for it in R.major_items(pid, unit):
        if it["kind"] not in miss:
            continue
        if not is_named(text, it["name"], it.get("names") or []):
            if R.fragment_ok(it, f"step2_{unit}", pid):
                miss[it["kind"]].append(it["name"])
    out, kinds, detail = [], {"diagnosis": 0, "procedure": 0}, []
    for kind, prefix in (("diagnosis", "Discharge diagnoses not named above: "),
                         ("procedure", "Procedures not named above: ")):
        for ch in _chunks(miss[kind]):
            out.append(f"{prefix}{'; '.join(ch)}.")
            kinds[kind] += 1
            detail.append({"kind": kind, "names": list(ch)})
    return out, kinds, detail


def _long_full(pid: str, kept: list[str]):
    text = " ".join(kept)
    rec = R.patient(pid)
    drop_named = R.config().get("both_drop_named_in_summary", True)
    out, kinds, detail = [], {}, []
    for s in R.change_sentences(pid):
        t, names = s["text"], list(s["items"])
        if s["kind"] == "both_diagnosis" or (s["kind"] == "dx_both_lists" and drop_named):
            keep = [n for n, c in zip(s["items"], s["clusters"])
                    if not is_named(text, n, R.names_of(rec, c) if c else ())]
            if not keep:
                continue
            if len(keep) < len(s["items"]):
                t = ("Present at both admissions: " + ", ".join(keep) + "." if s["kind"] == "both_diagnosis"
                     else R.DX_PREFIX["dx_both_lists"] + "; ".join(keep) + ".")
            names = keep
        out.append(t)
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
        detail.append({"kind": s["kind"], "names": names})
    return out, kinds, detail


def added_full(pid: str, unit: str, kept: list[str]):
    """(sentences, kinds, detail [{kind, names}] in sentence order)."""
    return _long_full(pid, kept) if unit == "LONG" else _one_visit_full(pid, unit, kept)


def dx_decisions_out(pid: str) -> list:
    if R.dx_rule() == "v2_lists":
        return R.dx_list_decisions(pid)
    return [{"name": d["name"], "decision": d["decision"], "why": d["abstain_reason"]}
            for d in R.diagnosis_decisions(pid)]


def fragment_log(pid: str) -> list:
    seen, out = set(), []
    for x in R.FRAGMENT_LOG:
        k = (x["where"], x["name"])
        if x["pid"] == pid and k not in seen:
            seen.add(k)
            out.append(x)
    return out


def med_log(pid: str) -> dict:
    ab = {(x["kind"], x["name"]) for x in R.MED_ABSTAIN if x["pid"] == pid}
    fb = {(x["visit"], x["name"], x["entry"]) for x in R.FALLBACK_LOG if x["pid"] == pid}
    return {"abstain_overlap": [{"kind": k, "name": n} for k, n in sorted(ab)],
            "fallback_entries": [{"visit": v, "name": n, "entry": e} for v, n, e in sorted(fb)]}
