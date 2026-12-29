"""The training schedule, fixed before training: three orders of the training patients in rounds of 20.

Each order shuffles the patients of each service with its own seed and fills each round in proportion to the patients
that each service still has (largest remainder). The last round takes the rest. From round 2 on, a round also repeats
20 patients of earlier rounds (seed + 1000), and no patient is repeated more than three times.
"""
import random
from collections import Counter

SERVICES = ("medicine", "neurosurgery", "neurology")
SEEDS = (20261223, 20261224, 20261225)
ROUND_SIZE = 20
MAX_REPEATS = 3


def round_quotas(remaining, size):
    """Patients of each service in a round of the given size, in proportion to the remaining patients."""
    total = sum(remaining.values())
    exact = {service: size * count / total for service, count in remaining.items()}
    quotas = {service: int(exact[service]) for service in remaining}
    left = size - sum(quotas.values())
    by_remainder = sorted(remaining, key=lambda s: (-(exact[s] - quotas[s]), SERVICES.index(s)))
    for service in by_remainder[:left]:
        quotas[service] += 1
    return quotas


def build_order(patients_by_service, seed):
    rng = random.Random(seed)
    queues = {}
    for service in SERVICES:
        patients = sorted(patients_by_service[service])
        rng.shuffle(patients)
        queues[service] = patients
    total = sum(len(queue) for queue in queues.values())
    n_rounds = total // ROUND_SIZE
    sizes = [ROUND_SIZE] * (n_rounds - 1) + [total - ROUND_SIZE * (n_rounds - 1)]
    rounds = []
    for size in sizes:
        quotas = round_quotas({service: len(queues[service]) for service in SERVICES}, size)
        members = []
        for service in SERVICES:
            members += [queues[service].pop(0) for _ in range(quotas[service])]
        rng.shuffle(members)
        rounds.append(members)
    repeat_rng = random.Random(seed + 1000)
    times_repeated = Counter()
    seen, schedule = [], []
    for number, members in enumerate(rounds, start=1):
        repeated = []
        if number >= 2:
            eligible = [pid for pid in seen if times_repeated[pid] < MAX_REPEATS]
            repeated = eligible if len(eligible) <= ROUND_SIZE else repeat_rng.sample(eligible, ROUND_SIZE)
            repeated = sorted(repeated)
            times_repeated.update(repeated)
        schedule.append({"round": number, "new": members, "replay": repeated})
        seen += members
    return {"seed": seed, "rounds": schedule}


def build_schedule(training_patients, service_of):
    """{"1": order, "2": order, "3": order} for the training patients (the patients that watch the loss excluded)."""
    by_service = {service: [pid for pid in training_patients if service_of[pid] == service] for service in SERVICES}
    return {str(number): build_order(by_service, seed) for number, seed in enumerate(SEEDS, start=1)}


def all_examples(order):
    """Every patient of an order as often as the rounds use it (new and repeated)."""
    return [pid for one_round in order["rounds"] for pid in one_round["new"] + one_round["replay"]]
