"""The prompt searches: the loop of this study, ProTeGi and GEPA, under one budget of prompt evaluations.

One evaluation is one pass of a prompt over the development notes, with scoring. A prompt replaces another when it is
admissible (every summary scored, no summary that fails a form check, none above the word ceiling) and either the
other is not admissible, or its mean coverage is higher, or its mean coverage is equal and its mean faithfulness is
higher.
"""
import random

import settings
from reflection import normalize_prompt, reflect, refusal

PROTEGI = {"beam": 2, "gradients": 2, "edits_per_gradient": 1, "paraphrases_per_edit": 1, "error_units": 4}
GEPA = {"minibatch": 3, "max_consecutive_refusals": 5}


def unit_values(score, summary):
    """What the selection rule reads for one summary of one note."""
    return {"F": round(score["F"], 4), "coverage_core": round(score["coverage_core"], 4),
            "gate_pass": (score["verbatim_overlap"] <= settings.VERBATIM_OVERLAP_MAX
                          and score["duplicate_lines"] <= settings.DUPLICATE_LINES_MAX),
            "length_breach": summary["words"] > settings.WORD_CEILING}


def admissible(means, n_units):
    return means["n"] == n_units and means["gate_failures"] == 0 and means["length_breaches"] == 0


def beats(candidate, incumbent, n_units):
    """Whether the candidate replaces the incumbent, and why."""
    if not admissible(candidate, n_units):
        return False, "candidate not admissible (unscored rows, a gate failure or a ceiling breach)"
    if not admissible(incumbent, n_units):
        return True, "incumbent not admissible"
    if candidate["coverage_core"] > incumbent["coverage_core"]:
        return True, "higher mean coverage_core"
    if candidate["coverage_core"] == incumbent["coverage_core"] and candidate["F"] > incumbent["F"]:
        return True, "equal mean coverage_core, higher mean F"
    return False, "not higher on mean coverage_core"


class Search:
    """The prompts, their scores and the budget of one search.

    write_and_score(prompt_text, unit_ids) writes and scores the summaries of the given notes and returns
    {unit_id: (score, summary)}, with score from scores.score_summary plus "subject_id", and summary
    {"subject_id", "summary", "words", "enforced", "output_at_cap"}. model is the reflection model (see reflect).
    notes holds the development notes; protected_texts every text that a prompt may not quote.
    """

    def __init__(self, model, write_and_score, notes, protected_texts=None, seed_prompt=settings.SEED_PROMPT,
                 budget=settings.EVAL_BUDGET, rng_seed=settings.OPTIMISE_SEED, prefix="prompt_",
                 core_sections=settings.CORE_SECTIONS):
        self.model = model
        self.write_and_score = write_and_score
        self.notes = notes
        self.protected_texts = dict(notes, **(protected_texts or {}))
        self.units = list(notes)
        self.budget = float(budget)
        self.rng = random.Random(rng_seed)
        self.rng_seed = rng_seed
        self.prefix = prefix
        self.core_sections = core_sections
        self.seed = "seed"
        self.state = {"prompts": {self.seed: seed_prompt}, "parents": {}, "modes": {}, "evaluations": {},
                      "proposals": [], "budget_spent": 0.0, "log": [], "strategy": {}}
        self.results = {}

    def save(self):
        pass

    def log(self, message):
        self.state["log"].append(message)

    def spent(self):
        return round(self.state["budget_spent"], 4)

    def can_afford(self, n_units):
        return self.spent() + n_units / len(self.units) <= self.budget + 1e-9

    def scored_units(self, name):
        return set(self.state["evaluations"].get(name, {}))

    def evaluate(self, name, unit_ids):
        """Write and score the prompt on the notes not yet scored, charge the budget, and return its means."""
        need = [unit for unit in unit_ids if unit not in self.scored_units(name)]
        if need:
            if not self.can_afford(len(need)):
                raise RuntimeError(f"the budget does not cover {name} on {len(need)} notes")
            results = self.write_and_score(self.state["prompts"][name], need)
            self.results.setdefault(name, {}).update(results)
            values = {unit: unit_values(*results[unit]) for unit in need}
            self.state["evaluations"].setdefault(name, {}).update(values)
            self.state["budget_spent"] = round(self.state["budget_spent"] + len(need) / len(self.units), 4)
        return self.means(name, unit_ids)

    def means(self, name, unit_ids):
        per_unit = self.state["evaluations"].get(name, {})
        values = [per_unit[unit] for unit in unit_ids if unit in per_unit]
        if len(values) != len(unit_ids):
            return None
        n = len(values)
        return {"n": n, "F": round(sum(v["F"] for v in values) / n, 4),
                "coverage_core": round(sum(v["coverage_core"] for v in values) / n, 4),
                "gate_failures": sum(1 for v in values if not v["gate_pass"]),
                "length_breaches": sum(1 for v in values if v["length_breach"])}

    def beats(self, candidate, incumbent, unit_ids):
        return beats(self.means(candidate, unit_ids), self.means(incumbent, unit_ids), len(unit_ids))

    def key(self, name, unit_ids):
        means = self.means(name, unit_ids)
        return admissible(means, len(unit_ids)), means["coverage_core"], means["F"]

    def top(self, names, k, unit_ids=None):
        unit_ids = unit_ids or self.units
        return sorted(names, key=lambda name: self.key(name, unit_ids), reverse=True)[:k]

    def lowest_units(self, name, k, key="coverage_core"):
        per_unit = self.state["evaluations"][name]
        other = "F" if key == "coverage_core" else "coverage_core"
        return sorted(per_unit, key=lambda unit: (per_unit[unit][key], per_unit[unit][other]))[:k]

    def propose(self, mode, parent, unit_ids, extra=None, tried=None):
        """One reflection from the parent on the given notes: a new prompt name, reasons (gradient), or None."""
        scores = [self.results[parent][unit][0] for unit in unit_ids if unit in self.results.get(parent, {})]
        summaries = [self.results[parent][unit][1] for unit in unit_ids if unit in self.results.get(parent, {})]
        tried = [t for t in (tried or []) if t in self.state["prompts"]] if mode in ("edit", "revise") else []
        result = reflect(self.model, mode, self.state["prompts"][parent], scores, summaries, self.notes,
                         self.protected_texts, tried=[self.state["prompts"][t] for t in tried],
                         earlier=list(self.state["prompts"].values()), extra=extra,
                         core_sections=self.core_sections)
        record = {"mode": mode, "parent": parent, "units": unit_ids}
        if mode == "gradient":
            record["reasons"] = result["reasons"]
            self.state["proposals"].append(record)
            return result["reasons"]
        if result["prompt"] is None:
            record["name"] = None
            self.state["proposals"].append(record)
            return None
        name = f"{self.prefix}{sum(1 for p in self.state['proposals'] if p.get('name')) + 1}"
        self.state["prompts"][name] = result["prompt"]
        self.state["parents"][name] = parent
        self.state["modes"][name] = mode
        record["name"] = name
        self.state["proposals"].append(record)
        return name


def loop(search, iterations=settings.N_ITERATIONS, best_parent=True):
    """The loop of this study: each new prompt is reflected from the best prompt so far (or from the last one)."""
    incumbent = parent = search.seed
    search.evaluate(search.seed, search.units)
    for _ in range(iterations):
        tried = [name for name, p in search.state["parents"].items() if p == parent] if best_parent else []
        child = search.propose("revise", parent, search.units, tried=tried)
        if child is None:
            break
        search.evaluate(child, search.units)
        better, _ = search.beats(child, incumbent, search.units)
        if better:
            incumbent = child
        parent = incumbent if best_parent else child
    return incumbent


def protegi(api):
    """ProTeGi: a beam of prompts; each step finds the notes with the lowest coverage, asks for reasons of the
    failures (text gradients), edits the prompt for each reason, paraphrases each edit, and keeps the best two."""
    state = api.state.setdefault("strategy", {})
    state.setdefault("beam", [api.seed])
    state.setdefault("steps", [])
    api.evaluate(api.seed, api.units)
    while True:
        successors = []
        for parent in state["beam"]:
            low = api.lowest_units(parent, PROTEGI["error_units"])
            reasons = api.propose("gradient", parent, low, {"n": PROTEGI["gradients"]}) or []
            for reason in reasons[:PROTEGI["gradients"]]:
                for _ in range(PROTEGI["edits_per_gradient"]):
                    child = api.propose("edit", parent, low, {"reason": reason})
                    if not child:
                        continue
                    successors.append(child)
                    for _ in range(PROTEGI["paraphrases_per_edit"]):
                        paraphrase = api.propose("paraphrase", child, low, {})
                        if paraphrase:
                            successors.append(paraphrase)
        if not successors:
            break
        scored, cut = [], False
        for child in successors:
            if not api.can_afford(len(api.units) - len(api.scored_units(child) & set(api.units))):
                cut = True
                break
            api.evaluate(child, api.units)
            scored.append(child)
        state["steps"].append({"successors": successors, "scored": scored})
        if scored:
            state["beam"] = api.top(list(state["beam"]) + scored, PROTEGI["beam"])
        if cut or not api.can_afford(len(api.units)):
            break
    final = api.top(state["beam"], 1)[0]
    state["final"] = final
    return final


def pareto_leads(api, pool):
    """For each prompt of the pool, the number of notes on which it holds the best (coverage, faithfulness)."""
    evaluations = api.state["evaluations"]
    leads = {name: 0 for name in pool}
    for unit in api.units:
        keyed = [((evaluations[name][unit]["coverage_core"], evaluations[name][unit]["F"]), name)
                 for name in pool if unit in evaluations.get(name, {})]
        if not keyed:
            continue
        best = max(key for key, _ in keyed)
        for key, name in keyed:
            if key == best:
                leads[name] += 1
    return leads


def gepa(api):
    """GEPA: a parent is drawn from the prompts that lead on some note, the model reflects on a minibatch of three
    notes, and a child that beats its parent on the minibatch is scored on all notes and joins the pool."""
    state = api.state.setdefault("strategy", {})
    state.setdefault("pool", [api.seed])
    state.setdefault("rounds", [])
    refusals = 0
    api.evaluate(api.seed, api.units)
    api.rng.seed(int(api.rng_seed) + len(state["rounds"]))
    size = min(GEPA["minibatch"], len(api.units))
    while api.can_afford(size):
        leads = pareto_leads(api, state["pool"])
        frontier = [name for name in state["pool"] if leads[name] > 0]
        parent = api.rng.choices(frontier, weights=[leads[name] for name in frontier])[0]
        previous = state["rounds"][-1]["minibatch"] if state["rounds"] else None
        minibatch = sorted(api.rng.sample(api.units, size))
        while minibatch == previous and size < len(api.units):
            minibatch = sorted(api.rng.sample(api.units, size))
        round_ = {"parent": parent, "minibatch": minibatch}
        child = api.propose("gepa", parent, minibatch, {})
        round_["child"] = child
        if child is None:
            refusals += 1
            round_["outcome"] = "refused"
            state["rounds"].append(round_)
            if refusals >= GEPA["max_consecutive_refusals"]:
                break
            continue
        refusals = 0
        api.evaluate(child, minibatch)
        better, _ = api.beats(child, parent, minibatch)
        if better:
            rest = [unit for unit in api.units if unit not in minibatch]
            if not api.can_afford(len(rest)):
                round_["outcome"] = "improved on the minibatch; budget cut before the full evaluation"
                state["rounds"].append(round_)
                break
            api.evaluate(child, api.units)
            state["pool"].append(child)
            round_["outcome"] = "accepted"
        else:
            round_["outcome"] = "discarded"
        state["rounds"].append(round_)
    final = api.top(state["pool"], 1)[0]
    state["final"] = final
    return final
