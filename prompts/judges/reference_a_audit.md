# Brief: check the change list of ONE patient

You check a list of changes between two real discharge notes (MIMIC-III) of one patient: visit 1 (V1, earlier) and
visit 2 (V2, later). Another annotator made the list. The patient id, the two notes (as JSON: for each visit,
`sections`, a dict from section name to section text) and the list are in the task message. **Read both visits in
full.** Use only these two notes. The clinical decisions are yours, made by reading the notes.

## What a correct list contains
The list should contain every clinically important difference at V2 compared with V1, and up to 5 important things
that did NOT change (`persisted` or `stable`). Minor changes do not belong in it.

An item is major when a colleague who takes over the patient would act on it or must know it. Minor means: a normal finding, a routine detail, a single unremarkable lab value, or a chronic problem that played no role in this admission. **Do not add minor findings to reach a number**, and do not leave out a major item to keep the list short.

Each change has exactly one label from this table:

| Label | Meaning |
|---|---|
| new_onset | absent at V1, affirmed at V2 |
| persisted | present at both visits, no change stated |
| not_mentioned | present at V1, not present at V2, and no other label applies |
| assessed_absent | the V2 note denies the concept |
| corroborated | V2 only repeats a known concept in its history |
| worsening | stated as worse at V2, or a value that becomes abnormal |
| improving | stated as better at V2, or a value that becomes normal |
| stable | stated in words as unchanged or well controlled at V2 |
| resolved | stated as gone at V2 |
| started | a medication begins |
| stopped | a medication ends |
| dose_changed | a medication has another dose at V2 |
| provisional | the concept is uncertain at V2 |
| confirmed | uncertain at V1, affirmed at V2 |
| refuted | uncertain or affirmed at V1, excluded at V2 |
| contradiction | the history of V2 denies a concept that V1 observed |

Rules:
- Missing text is not a clinical statement. If something is present at V1 and absent at V2 without a sentence that says it is gone, use `not_mentioned`, not `resolved`.
- If two labels truly apply to one concept (for example a drug that is `started` at V1 and has a `dose_changed` at V2), write two change entries.

## Task 1: judge EVERY change of the list
For every change, write one judgement:
- `verdict`: `correct` if the notes support the change, it is a difference between V1 and V2 (or an important thing
  that did not change, labelled `persisted` or `stable`), it is major, and its label is the right one. Otherwise
  `wrong`.
- `error` (only when `wrong`; otherwise null): exactly one of these. If several apply, take the first in this order:
  - `not_supported`: the notes do not say it.
  - `not_a_change`: it is not a difference between the visits (for example, it starts and ends inside one visit).
  - `not_major`: it is a minor finding (see the definition of major above).
  - `wrong_label`: the change is real and major, but another label fits the notes better. Give that label in
    `right_label`.
- `right_label`: one of the 16 labels when `error` is `wrong_label`; otherwise null.
- `reason`: one line.
Judge each change on its own, with the quotes given and the full notes.

## Task 2: major changes that the list misses
List the major changes between the visits that the list does NOT have, at most 15. Use the same labels and
rules. Do not list a change that the list already has under another name. For each: `concept`, `label`, one exact
quote from V1 (or empty) and one exact quote from V2 (or empty), copied character by character from the notes.

## Output
Output only this JSON, with every id of the list exactly once in `judgements`, in the order of the list:
{"judgements": [{"id": "C1", "verdict": "correct", "error": null, "right_label": null, "reason": "<one line>"}],
 "missed": [{"concept": "<short name>", "label": "<one of the 16 labels>", "visit1_quote": "<exact words or empty>",
 "visit2_quote": "<exact words or empty>"}]}
