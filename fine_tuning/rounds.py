"""Round-based training of the checker with a simulated reviewer.

In each round the current checker corrects the drafts of the new patients, the reviewer rebuilds each list against
the reference, and the adapter is trained for one epoch on these lists together with the stored lists of repeated
patients. The learning rate is 1e-4 in round 1 and 5e-5 afterwards; it is halved once if the held-out loss rises in
two rounds after its best value.
"""
import json
import random
from pathlib import Path

from change_list import reading_order, to_json
from inputs import checker_input
from steps import decode_step, train_step

FIRST_LEARNING_RATE = 1e-4
LATER_LEARNING_RATE = 5e-5


def loss_rose_twice(losses):
    """True when each of the last two held-out losses is above the best loss before it."""
    if len(losses) < 3:
        return False
    rose = [losses[i] > min(losses[:i]) for i in range(1, len(losses))]
    return rose[-1] and rose[-2]


def train_rounds(order, records, reviewers, held_out_rows, folder):
    """Train the checker over the rounds of one order.

    records: {pid: patient record with a draft}; reviewers: {pid: Reviewer of the patient}.
    Each round is stored in folder/round_<n>: the corrected lists (targets.json), the order of training and the adapter.
    """
    folder = Path(folder)
    first_round = {}
    losses = []
    learning_rate = FIRST_LEARNING_RATE
    halved = False
    adapter = None
    for spec in order["rounds"]:
        number = spec["round"]
        round_folder = folder / f"round_{number}"
        round_folder.mkdir(parents=True, exist_ok=True)
        outputs = decode_step([checker_input(records[pid]) for pid in spec["new"]], adapter)
        targets = {}
        for output in outputs:
            record = records[output["pid"]]
            corrected, _ = reviewers[output["pid"]].review(output["parsed"])
            targets[output["pid"]] = reading_order(corrected, record["v1_text"], record["v2_text"])
            first_round[output["pid"]] = number
        repeated = {pid: json.loads((folder / f"round_{first_round[pid]}" / "targets.json").read_text())[pid]
                    for pid in spec["replay"]}
        rows = []
        for pid in spec["new"] + spec["replay"]:
            row = checker_input(records[pid])
            row["answer"] = to_json(targets[pid] if pid in targets else repeated[pid])
            rows.append(row)
        seed = order["seed"] + 2000 + number
        random.Random(seed).shuffle(rows)
        (round_folder / "targets.json").write_text(json.dumps(targets, ensure_ascii=False))
        (round_folder / "examples.json").write_text(json.dumps({"order_of_training": [row["pid"] for row in rows]}))
        result = train_step(rows, round_folder / "adapter", adapter, learning_rate, seed, held_out_rows)
        losses.append(result["held_out_loss"])
        adapter = round_folder / "adapter"
        if number == 1:
            learning_rate = LATER_LEARNING_RATE
        if not halved and loss_rose_twice(losses):
            learning_rate /= 2
            halved = True
    return {"adapter": str(adapter), "held_out_losses": losses}
