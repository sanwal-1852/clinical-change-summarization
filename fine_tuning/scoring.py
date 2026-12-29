"""Scores of change lists against a reference, and paired comparisons of two systems."""
import random

from matching import match_names

LENIENT_GROUPS = {"persisted": "same", "stable": "same", "corroborated": "same",
                  "stopped": "gone", "not_mentioned": "gone"}
SERVICES = ("medicine", "neurosurgery", "neurology")


def lenient(label):
    return LENIENT_GROUPS.get(label, label)


def f1(precision, recall):
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def score_patient(reference, entries):
    """Strict and lenient precision, recall and F1 of one patient.

    entries: [(concept, label)] of the system. A link is correct (strict) when the labels are equal, and correct
    (lenient) when the labels fall in the same lenient group.
    """
    links = match_names(reference, [concept for concept, _ in entries])
    result = {"n_reference": len(reference), "n_entries": len(entries), "linked": len(links)}
    for mode, same in (("strict", lambda a, b: a == b), ("lenient", lambda a, b: lenient(a) == lenient(b))):
        correct = sum(same(reference[change_index]["label"], entries[entry_index][1])
                      for change_index, entry_index in links.items())
        precision = correct / len(entries) if entries else 0.0
        recall = correct / len(reference) if reference else 0.0
        result[mode] = {"correct": correct, "P": precision, "R": recall, "F1": f1(precision, recall)}
    return result


def mean(values):
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def summarize(patients):
    """Means over the patients of each service and over all patients. patients: [{"service", "strict", ...}]."""
    summary = {}
    for name in list(SERVICES) + ["pooled"]:
        selected = [p for p in patients if name == "pooled" or p["service"] == name]
        summary[name] = {"patients": len(selected)}
        for mode in ("strict", "lenient"):
            summary[name][mode] = {measure: mean([p[mode][measure] for p in selected]) for measure in ("P", "R", "F1")}
    return summary


def bootstrap_intervals(differences_by_service, seed=20261214, repeats=10000):
    """95% percentile intervals of the mean difference for each service and pooled.

    The pooled interval resamples the patients inside each service, so every resample keeps the number of patients of
    each service.
    """
    rng = random.Random(seed)
    groups = {service: values for service, values in differences_by_service.items() if values}
    intervals = {}
    for service, values in groups.items():
        means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(repeats))
        intervals[service] = (means[int(0.025 * repeats)], means[int(0.975 * repeats) - 1])
    all_values = [value for values in groups.values() for value in values]
    means = []
    for _ in range(repeats):
        total = 0.0
        for values in groups.values():
            total += sum(rng.choices(values, k=len(values)))
        means.append(total / len(all_values))
    means.sort()
    intervals["pooled"] = (means[int(0.025 * repeats)], means[int(0.975 * repeats) - 1])
    return intervals


def wilcoxon_p(differences):
    from scipy.stats import wilcoxon
    nonzero = [value for value in differences if value != 0]
    if not nonzero:
        return None
    return float(wilcoxon(nonzero).pvalue)


def compare(first, second, measure="R", mode="strict"):
    """Paired difference second minus first of a per-patient measure, with intervals and the Wilcoxon p value.

    first, second: {patient id: patient score with its "service"}; both must hold the same patients.
    """
    if set(first) != set(second):
        raise ValueError("the two systems were scored on different patients")
    by_service = {service: [second[p][mode][measure] - first[p][mode][measure]
                            for p in sorted(first) if first[p]["service"] == service]
                  for service in SERVICES}
    intervals = bootstrap_intervals(by_service)
    result = {}
    for name in list(SERVICES) + ["pooled"]:
        values = [v for service in SERVICES for v in by_service[service]] if name == "pooled" else by_service[name]
        result[name] = {"n": len(values), "difference": mean(values), "interval": list(intervals[name]),
                        "wilcoxon_p": wilcoxon_p(values)}
    return result


def holm(p_values):
    """Holm step-down adjustment of {name: p value}."""
    ordered = sorted((p, name) for name, p in p_values.items() if p is not None)
    adjusted = {}
    running = 0.0
    for position, (p, name) in enumerate(ordered):
        running = max(running, min(1.0, (len(ordered) - position) * p))
        adjusted[name] = running
    return {name: adjusted.get(name) for name in p_values}
