# Brief for the cold checklist of one test patient

You write the checklist of ONE patient from the real discharge notes (MIMIC-III). The patient id and the folder of your task are in the task message.

## Files of your task (folder `TASK` in the task message)
- `TASK/note.json` — the patient's two visits (V1 earlier, V2 later), each a dict of sections. READ it in full.
- You write `TASK/checklist.json`.

Read nothing else. Do not list or open any other folder, any other patient, or any output of an extraction system. Do not search the repository. Write no other file.

## Step 1 — the checklist, written COLD from the notes

Read both visits in full. Write `TASK/checklist.json`:

```json
{
 "patient_id": "<id>",
 "V1": {"major_items": [{"id": "V1-1", "item": "<short name>", "kind": "diagnosis|problem|procedure|medication|result|other", "why": "<one line>"}, ...]},
 "V2": {"major_items": [{"id": "V2-1", ...}, ...]},
 "changes": [{"id": "C1", "concept": "<short name>", "label": "<one of the 16 labels>", "what": "<one line: what changed between V1 and V2, with values when there are values>"}, ...]
}
```

- **Major items of a visit: 10 to 15.** The things a colleague must know about this admission: the reason for admission, the main diagnoses, the main procedures, the key abnormal results, the medications that were started, stopped or changed, the main complications, the disposition. Not every finding; the major ones.
- **Main changes between the two visits: 10 to 25.** What is clinically different at V2 compared with V1: a new diagnosis, a problem that resolved, got better or got worse, a result that moved, a medication started, stopped or with a new dose, a diagnosis confirmed or excluded. Also include up to 5 important things that did NOT change (label `persisted` or `stable`).
- Labels: `new_onset persisted worsening improving stable resolved provisional confirmed refuted contradiction corroborated started stopped dose_changed assessed_absent not_mentioned`. `stable` = visit 2 says in words that the item is unchanged or well controlled; `persisted` = present at both visits with no such words.

Save the file. Then run, and fix what it reports:
```
python3 validate_checklist.py "TASK"
```

## Report back
Reply with ONLY the last line that the validator printed. Do not describe the patient or the notes.
