"""One-pass training: the single-pass checker, the direct extractor and the medication extractor.

The examples are exactly those of the round-based training of the same order (new and repeated patients), shuffled
once (order seed + 3000). The first 20 are trained from the base model at 1e-4, the others from that adapter at 5e-5.
"""
import random

from change_list import reading_order, to_json
from inputs import checker_input, notes_input
from schedule import all_examples
from steps import train_step

FIRST_PART = 20
LEARNING_RATES = (1e-4, 5e-5)
SYSTEMS = ("single_pass_checker", "direct_extractor", "medication_extractor")


def example_order(order):
    patients = all_examples(order)
    random.Random(order["seed"] + 3000).shuffle(patients)
    return patients, order["seed"] + 3000


def example_row(system, record, target):
    """One training row: the input of the system and its answer in the reading order of the notes."""
    if system == "single_pass_checker":
        row = checker_input(record)
    elif system == "direct_extractor":
        row = notes_input(record, "P7_change_list")
    else:
        row = notes_input(record, "P11_medication_extractor")
    row["answer"] = to_json(reading_order(target, record["v1_text"], record["v2_text"]))
    return row


def train_one_pass(system, order, records, targets, held_out_rows, folder):
    """Train one system in two parts and return the adapter of the second part.

    targets: {pid: entries}; for the single-pass checker the reviewer-corrected draft, for the direct extractor the
    reference list, for the medication extractor the medication part of the reference list.
    """
    if system not in SYSTEMS:
        raise ValueError(f"unknown system {system}")
    patients, seed = example_order(order)
    rows = [example_row(system, records[pid], targets[pid]) for pid in patients]
    first = train_step(rows[:FIRST_PART], f"{folder}/part_1", None, LEARNING_RATES[0], seed + 1, held_out_rows)
    second = train_step(rows[FIRST_PART:], f"{folder}/part_2", f"{folder}/part_1", LEARNING_RATES[1], seed + 2,
                        held_out_rows)
    return {"adapter": f"{folder}/part_2", "order_of_training": patients, "first_part": first, "second_part": second}
