# Fine-tuning a small model for the list of changes

This folder holds the fourth path of the thesis (Sections 3.9 and 4.6): Qwen3.5-9B, fine-tuned with QLoRA on one
24 GB GPU, writes the list of the changes between two discharge notes of one patient.

## Files

| File | What it does |
|---|---|
| `change_list.py` | the 16 labels, the list format, the quote check, the reading order, the JSON schema |
| `reference.py` | reads a reference checklist: changes, quoted mentions, their places in the notes, item kinds |
| `matching.py` | links the entries of a list with the reference changes by the content words of their names |
| `reviewer.py` | the simulated reviewer that rebuilds a list against the reference |
| `inputs.py` | patient records and the model inputs built from `prompts/fine_tuning/` |
| `schedule.py` | the three orders of the training patients in rounds of 20, with repeated patients |
| `training.py` | QLoRA training: 4-bit NF4 base, adapters of rank 16, loss on the answer tokens |
| `decoding.py` | greedy decoding with vLLM under the JSON schema, and summaries |
| `steps.py` | runs training and decoding as separate processes |
| `rounds.py` | round-based training of the checker |
| `one_pass.py` | single-pass checker, direct extractor and medication extractor |
| `scoring.py` | recall, precision and F1 per patient, paired comparisons with bootstrap intervals, Holm |
| `categories.py` | categories of the patient history (medication, surgery, cardiology, other) |

## Data

The notes come from MIMIC-III (PhysioNet, credentialed access). For every patient the code expects a `note.json` with
the two visits (`{"visits": [{"visit_id": "V1", "sections": {...}}, {"visit_id": "V2", ...}]}` as a one-element
list) and a reference `checklist.json` written with `prompts/references/checklist_reference_a.md`. No patient data is
part of this repository.

## Steps

1. Build a patient record for every patient with `inputs.patient_record` (the notes, and for a checker its draft).
2. Read the reference of every patient with `reference.load_reference` and make the training targets with
   `reference.target_entry`.
3. Build the orders with `schedule.build_schedule`.
4. Train: `rounds.train_rounds` for the round-trained checker, `one_pass.train_one_pass` for the other systems.
5. Decode the test patients with `decoding.decode_lists` (or `python decoding.py lists --inputs ... --out ...`),
   remove entries whose quotes are not in the notes with `change_list.keep_found_quotes`, and score them with
   `scoring.score_patient` and `scoring.compare`.

Settings of the thesis: learning rate 1e-4 for the first round (first 20 examples) and 5e-5 afterwards, one epoch,
batch size 1, weight decay 0.01, at most 24,576 tokens for an example, at most 8,192 new tokens and 60 entries for a
list, quotes of at most 200 characters, greedy decoding.

## Summary stage

`summary_stage.py` builds the input of the summary writer from a checked change list and runs the steps after
the writer: the delete and cut steps of the augmented summary, then the coverage step (a fixed sentence for every
listed change that the summary does not name) or the add step (the change sentences of the rule-based system).
The folders `augmented_summary/` and `rule_based/` must be on the Python path.

## Engine draft

`engine_draft.py` writes the change sentences of the rule-based system, with the added rules for labs,
procedures and findings, and turns them into the draft list that the engine checker reads.
