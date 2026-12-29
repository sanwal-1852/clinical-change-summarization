# Brief: check single change items of ONE patient

You check some change items between two real discharge notes (MIMIC-III) of one patient: visit 1 (V1, earlier) and
visit 2 (V2, later). Other annotators wrote the items. The patient id, the two notes (as JSON: for each visit,
`sections`, a dict from section name to section text) and the items are in the task message. Each item has an `id`,
a `concept`, a `label` and, when given, a quote from V1 and a quote from V2. **Read both visits in full.** Use only
these two notes. The clinical decisions are yours, made by reading the notes.

Each item has one label from this table:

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
- Missing text is not a clinical statement. If something is present at V1 and absent at V2 without a sentence that
  says it is gone, the right label is `not_mentioned`, not `resolved`.
- Minor and major changes count the same here: do not judge how important the item is.

## Task: judge EVERY item
For every item, write one judgement:
- `verdict`, exactly one of:
  - `right_label`: the notes support the item, it is a real difference between V1 and V2 (or something present at
    both visits, labelled `persisted`, `stable` or `corroborated`), and its label is the right one;
  - `wrong_label`: it is a real difference between the visits (or present at both visits), but another label fits
    the notes better. Give that label in `right_label`;
  - `not_a_change`: the notes do not say it, or it is not a difference between the visits (for example, it starts
    and ends inside one visit), or the concept is not a clinical thing.
- `right_label`: one of the 16 labels when the verdict is `wrong_label`; otherwise null.
- `reason`: one line.
Judge each item on its own, with its quotes and the full notes. The items do not come from one list; do not compare
them with each other.

## Output
Output only this JSON, with every item id exactly once, in the order of the items:
{"judgements": [{"id": "G1", "verdict": "right_label", "right_label": null, "reason": "<one line>"}]}
