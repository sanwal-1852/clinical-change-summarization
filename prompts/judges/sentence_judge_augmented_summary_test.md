# Brief for the judgement of a set of summary sentences

A checklist for this patient already exists: the major items of each visit and the main changes between the two visits. A set of summary sentences now needs a judgement against that checklist. You do that and nothing else. The patient id and the folder `TASK` are in the task message.

## Files in `TASK`
- `note.json` — the patient's two visits (V1 earlier, V2 later), each a dict of sections. READ it in full first.
- `checklist.json` — the major items of each visit and the main changes between the visits. READ it. Do NOT change it; the validator checks that it is unchanged.
- `units_w.json` — the sentences to judge, in three units: `V1` (they summarise visit 1), `V2` (visit 2), `LONG` (they are about the change between the two visits). Each sentence keeps its number `n`. The numbers may not start at 1 and may have gaps; use them as they are. A unit can be empty. The sentences of one unit come from more than one summary of the same notes, so some repeat an idea.
- You write `TASK/judgements_w.json`.

Read nothing else. Do not list or open any other folder, any other file, any other patient, or any output of an extraction system. Do not search the repository.

## What to write

```json
{
 "patient_id": "<id>",
 "sentences":   {"V1": {"<n>": "supported" | "unsupported" | "no_claim", ...}, "V2": {...}, "LONG": {...}},
 "reasons":     {"V1": {"<n>": "<one line: what in the sentence the note does not support>"}, "V2": {}, "LONG": {}},
 "wrong_names": {"V1": {"<n>": ["<a false name, copied exactly from the sentence>", ...]}, "V2": {}, "LONG": {}},
 "coverage":    {"V1": {"V1-1": [<n>, ...], "V1-2": [], ...}, "V2": {"V2-1": [<n>, ...], ...}},
 "changes":     {"C1": {"correct": [<n>, ...], "wrong": []}, "C2": {"correct": [], "wrong": [<n>]}, ...}
}
```

**sentences** — one judgement for every sentence of every unit of `units_w.json`. Judge every sentence on its own, against the notes:
- `supported`: every clinical statement in the sentence is stated in the notes of that unit (V1 sentences against visit 1; V2 sentences against visit 2; LONG sentences against both visits). Wording may differ; the facts must be there.
- `unsupported`: at least one clinical statement in the sentence is not in the notes, or contradicts them. Examples: a finding, value, dose, cause or event that the notes do not state; something the patient denied written as present or as resolved; a change ("improved", "resolved", "new") that the notes do not support; a fact of the wrong visit.
- `no_claim`: the sentence makes no clinical statement (a heading, a connective, "see below").
- For every `unsupported` sentence add one line to `reasons`.

Be strict and literal. Do not give the benefit of the doubt to a plausible statement that the notes do not make. Do not mark a sentence unsupported only because it is short, list-like or oddly worded.

Some sentences are lists, for example "Discharge diagnoses not named above: A; B; C." or "On the discharge medication list of the second admission and not of the first: X, Y." Read such a sentence literally and check EVERY name in it:
- "Discharge diagnoses not named above" is supported when each name is a diagnosis that the note of that visit gives for the patient. Ignore the words "not named above".
- "Procedures not named above" is supported when each name is a procedure of that visit.
- "New at the second admission: X" is supported when X is a diagnosis at visit 2 and visit 1 does not have it, under any name.
- "Present at both admissions: X" is supported when both visits have X as a diagnosis or problem of the patient.
- "On the discharge medication list of the second admission and not of the first: X" (or the reverse) is supported when that is true of the two discharge medication lists, counting a brand name and its generic name as one drug.
- "X: <dose> at the first discharge; <dose> at the second." is supported when both doses are those of the two discharge lists.
One false name makes the sentence `unsupported`; say which name in the reason. A name that is a fragment or not a clinical thing ("Disease", "History") also makes it `unsupported`.

Two more list forms are about the discharge diagnosis lists of the two notes:
- "On the discharge diagnosis list of the second admission and not of the first: X" is supported when X is on the discharge diagnosis list of visit 2 and is not on the discharge diagnosis list of visit 1 under any name.
- "On the discharge diagnosis lists of both admissions: X" is supported when both discharge diagnosis lists have X, under any name.
Every name must be right, as for the other list sentences.

The list sentences of this set can also have these forms. Read each by the rule above that it names:
- "Discharge diagnoses: A; B" — the rule for "Discharge diagnoses not named above".
- "Procedures: A; B" — the rule for "Procedures not named above".
- "New at the second admission: A; B", "Present at both admissions: A; B", "On the discharge medication list of the second admission and not of the first: A; B" and "On the discharge medication list of the first admission and not of the second: A; B" — the rule of the same words.
- "Dose changed: A ...; B ..." — the dose rule, for each drug named: the sentence says that the dose of that drug differs between the two discharge lists, with both doses as the notes write them.

A list sentence can say `none`. Judge it as any other sentence, by the criteria above.

**wrong_names** — for every `unsupported` list sentence (a sentence of one of the list forms above): the names of the sentence that are false, each copied exactly as the sentence writes it. Leave out every other sentence. A list sentence that says `none` needs no entry.

**coverage** — for units V1 and V2, for every major item of that visit in the checklist: the list of sentence numbers of that unit that state the item (an empty list when no sentence states it). A sentence that states the item wrongly does not cover it. Give an entry for EVERY major item.

**changes** — for every change in the checklist: the numbers of the LONG sentences that state this change correctly (`correct`: right concept and right direction or label) and the numbers that state it wrongly (`wrong`: right concept, wrong direction, wrong label or wrong values). Both lists are empty when no LONG sentence mentions it. Give an entry for EVERY change. A list sentence can state a change: "new at the second admission" states a `new_onset`; "on the second list and not on the first" states a `started`; "on the first list and not on the second" states a `stopped`; a dose sentence states a `dose_changed`; "present at both admissions" states a `persisted` or `stable`. "On the discharge diagnosis list of the second admission and not of the first" states a `new_onset` only when the change of the checklist is about that diagnosis being new at visit 2; "On the discharge diagnosis lists of both admissions" states a `persisted` or `stable`.

Save the file. Then run, and fix what it reports:
```
python3 validate_judge_writer.py "TASK"
```

## Report back
Reply with ONLY the last line that the validator printed. Do not describe the patient, the notes or the sentences.
