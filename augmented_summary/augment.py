"""The augmented summary of one patient: the delete and cut steps on the writer's summary, then the add step.

Usage:
    prepare_patient(pid, visits, raw_assertions, umls_index_path, related)
    result = augment(pid, unit, sentences)      # unit: "V1", "V2" (one visit) or "LONG" (two visits)

visits: {"V1": {"visit_date", "sections"}, "V2": {...}}; raw_assertions: {"V1": [rows], "V2": [rows]}, the stored
assertions of the rule-based system for each note; umls_index_path: the index of build_umls_index.py; related:
related UMLS concepts used to compare diagnosis names.
"""
import add as A
import check as C
import cut as K
import record as R
from extended_comparison import compare_two_visits
from identity import UmlsIndex


def prepare_patient(pid, visits, raw_assertions, umls_index_path, related):
    """Run the extended comparison and register the patient for the three steps."""
    index = UmlsIndex(umls_index_path)
    R.set_resources({"str2cui": index.concepts_of_string, "bridge": index.trade_name_links}, related)
    notes = {visit: {"visit_date": visits[visit]["visit_date"], "sections": visits[visit]["sections"]}
             for visit in ("V1", "V2")}
    inputs = {visit: {"assertions": raw_assertions[visit], **notes[visit]} for visit in ("V1", "V2")}
    transitions, per_visit = compare_two_visits(inputs, pid, index)
    R.add_patient(pid, notes, raw_assertions, transitions, per_visit)


def delete_and_cut(pid, unit, sentences):
    """The delete and cut steps: the kept sentences, why each sentence was removed or cut, and the cut sentences.

    A sentence that a rule removes stays removed even when a detector could cut it.
    """
    detail = C.check_detail(pid, unit, sentences)
    reasons = {number: list(codes) for number, codes in detail["removed"].items()}
    settings = K.cut_config()
    detectors = [d for d in K.DETECTORS if settings["detectors"][d]] if settings["enabled"] else []
    rewritten = {}
    if detectors and sentences:
        for number, result in K.cut_unit(pid, unit, sentences, detectors).items():
            if number in reasons:
                continue
            reasons[number] = sorted({"cut_" + edit["detector"] for edit in result["edits"]})
            if result["text"]:
                rewritten[number] = C.split_sentences(result["text"])
    kept = [part for number, sentence in enumerate(sentences, 1)
            if number not in reasons or number in rewritten for part in rewritten.get(number, [sentence])]
    return kept, reasons, rewritten, detail


def augment(pid, unit, sentences):
    """The kept sentences, the rewritten sentences and the added sentences of one summary."""
    kept, reasons, rewritten, detail = delete_and_cut(pid, unit, sentences)
    added, kinds, added_detail = A.added_full(pid, unit, kept)
    rewritten_list = [part for number in sorted(rewritten) for part in rewritten[number]]
    return {"removed": sorted(reasons), "added": rewritten_list + added,
            "why": {str(number): codes for number, codes in sorted(reasons.items())},
            "abstained": detail["abstained"], "fixes": {str(n): v for n, v in sorted(rewritten.items())},
            "add": added, "add_kinds": kinds, "kept": kept}
