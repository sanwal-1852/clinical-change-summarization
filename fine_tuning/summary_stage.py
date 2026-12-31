"""The summary stage of the fine-tuning path: the writer's input, then the delete step and one added step.

Before the writer reads a change list, an entry with a label outside the sixteen labels or with a quote that is not in
its note is removed, exact repeats are removed, and the entries are put in the reading order of the notes. After the
writer, the delete and cut steps of the augmented summary run on the summary. Then one of two steps adds sentences:
the coverage step writes a fixed sentence for every change of the list that the kept summary does not name, and the
add step writes the change sentences of the rule-based system that the kept summary does not name.

The folders augmented_summary/ and rule_based/ must be on the Python path, and each patient must be registered with
augment.prepare_patient first.
"""
import add
import augment
from change_list import LABELS, clean_entries, keep_found_quotes, reading_order, remove_repeats
from inputs import read_prompt
from sentences import split_sentences

UNIT = "LONG"
LABEL_WORDS = {
    "new_onset": "new", "persisted": "continues", "not_mentioned": "not mentioned at visit 2",
    "assessed_absent": "absent at visit 2", "corroborated": "history confirmed in visit 2",
    "worsening": "worsened", "improving": "improved", "stable": "stable", "resolved": "resolved",
    "started": "started", "stopped": "stopped", "dose_changed": "dose changed", "provisional": "possible",
    "confirmed": "confirmed", "refuted": "ruled out", "contradiction": "visit 2 contradicts visit 1",
}


def check_list(entries, visit1_text, visit2_text):
    """The entries that the writer reads, and the number of entries removed for each reason."""
    entries = entries if isinstance(entries, list) else []
    cleaned = clean_entries(entries)
    labelled = [entry for entry in cleaned if entry["label"] in LABELS]
    found, without_quote = keep_found_quotes(labelled, visit1_text, visit2_text)
    unique, repeats = remove_repeats(found)
    removed = {"label": len(cleaned) - len(labelled), "quote": without_quote, "repeat": repeats,
               "malformed": len(entries) - len(cleaned)}
    return reading_order(unique, visit1_text, visit2_text), removed


def change_lines(entries):
    """The change list as the writer reads it: one line with a name and a label for each change."""
    return "\n".join(f"- {entry.get('concept', '')}: {entry.get('label', '')}" for entry in entries) or "(no changes)"


def writer_input(record, entries):
    """The input of the summary writer: both notes and the checked change list."""
    system, template = read_prompt("P10_summary_writer")
    user = (template.replace("{visit1}", record["v1_text"]).replace("{visit2}", record["v2_text"])
            .replace("{change_list}", change_lines(entries)))
    return {"pid": record["pid"], "system": system, "user": user}


def delete_step(pid, summary):
    """The kept sentences of a written summary and a record of what the delete and cut steps did."""
    sentences = split_sentences(summary or "")
    kept, reasons, rewritten, detail = augment.delete_and_cut(pid, UNIT, sentences)
    record = {"n_sentences": len(sentences), "removed": sorted(n for n in reasons if n not in rewritten),
              "rewritten": sorted(rewritten), "why": {str(n): codes for n, codes in sorted(reasons.items())},
              "abstained": detail["abstained"], "n_flagged": len(detail["flagged"])}
    return kept, record


def coverage_step(kept_text, entries):
    """A fixed sentence "<concept>: <label word>." for each change that the kept summary does not name."""
    sentences = []
    for entry in entries:
        name = (entry.get("concept") or "").strip()
        label = entry.get("label")
        if name and label in LABEL_WORDS and not add.is_named(kept_text, name):
            sentences.append(f"{name}: {LABEL_WORDS[label]}.")
    return sentences


def add_step(kept_text, rule_sentences):
    """The change sentences of the rule-based system, except those whose items the kept summary all names."""
    sentences = []
    for sentence in rule_sentences:
        names = [name for name in (sentence.get("items") or []) if name and name.strip()]
        if names and all(add.is_named(kept_text, name) for name in names):
            continue
        if sentence.get("text"):
            sentences.append(sentence["text"].strip())
    return sentences


def finish_summary(pid, summary, entries=None, rule_sentences=None):
    """The delete step and then the add step (when rule_sentences is given) or the coverage step."""
    kept, record = delete_step(pid, summary)
    kept_text = " ".join(kept)
    if rule_sentences is not None:
        added = add_step(kept_text, rule_sentences)
    else:
        added = coverage_step(kept_text, entries or [])
    final = (kept_text + (" " if kept_text and added else "") + " ".join(added)).strip()
    return {"pid": pid, "writer_summary": summary, "before_step4": kept_text, "added": added, "after_step4": final,
            "words_before_step4": len(kept_text.split()), **record}
