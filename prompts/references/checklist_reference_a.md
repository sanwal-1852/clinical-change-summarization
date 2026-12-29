# Brief: the checklist of ONE patient (category analysis, version 2, approved by the user 14 Dec 2026)

You write the checklist of ONE patient from two real discharge notes (MIMIC-III). The patient id and your task folder (`TASK`) are in the task message.

## Files
- `TASK/note.json`: the two visits (V1 earlier, V2 later). Each visit has `sections`, a dict from section name to section text. **Read both visits in full.**
- You write `TASK/checklist.json`.

Read nothing else. Do not open any other folder or patient, any summary, or any output of an extraction system. Do not search the repository. Write no other file. A small Python script that reads `note.json` to copy text exactly is allowed. The clinical decisions are yours, made by reading the note.

## Step 1: ALL major items of each visit (at least 10 per visit, no upper limit)
These are the things a colleague must know about this admission:
- the reason for admission,
- the main diagnoses,
- the main procedures,
- the key abnormal results,
- the medications that were started, stopped or changed,
- the main complications,
- the disposition.

List EVERY major item of the visit. A long, complex admission has more major items than a short one, so the number must follow the note. There is no target number.

An item is major when a colleague who takes over the patient would act on it or must know it. Minor means: a normal finding, a routine detail, a single unremarkable lab value, or a chronic problem that played no role in this admission. **Do not add minor findings to reach a number**, and do not leave out a major item to keep the list short.

One entry per item: name an item ONCE, even if the note repeats it.

## Step 2: ALL main changes between the visits (at least 10, no upper limit)
Every clinically important difference at V2 compared with V1. The number must follow the notes; there is no target number. Do not add minor changes to reach a number, and do not leave out an important change. Also include up to 5 important things that did NOT change (`persisted` or `stable`). Each change has exactly one label from this table (the definitions of the thesis):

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

## Step 3: every occurrence of every item and every change
The note often names the same thing several times: in the chief complaint, the history, the hospital course, the medication lists and the discharge diagnoses. For EVERY major item, list EVERY place in that visit's note where it is named. For EVERY change, list every place in V1 and every place in V2.
- An occurrence is a name, a synonym, an abbreviation or a brand name ("HTN", "HD", "Lasix" for furosemide), or a value of a result item ("Creat-4.6").
- Count occurrences in history sections, in lists and in negated statements ("no tamponade" is an occurrence of tamponade).
- If an item joins several things, list the occurrences of each part.
- An item or change that has no quotable occurrence in a visit gets an empty list for that visit.

## Output: `TASK/checklist.json`
```json
{
 "patient_id": "<id>",
 "V1": {"major_items": [
   {"id": "V1-1", "item": "<short name>", "kind": "diagnosis|problem|procedure|medication|result|other",
    "why": "<one line>",
    "occurrences": [{"section": "<exact section key>", "mention": "<exact words>", "context": "<5 to 20 exact words around it>"}]}
 ]},
 "V2": {"major_items": [ ... same ... ]},
 "changes": [
   {"id": "C1", "concept": "<short name>", "label": "<one of the 16 labels>",
    "what": "<one line: what changed, with values when there are values>",
    "occurrences": {"V1": [ ... ], "V2": [ ... ]}}
 ]
}
```
- `section` must be a key of that visit's `sections`, spelled exactly.
- `context` must be an exact substring of that section's text. Copy every character, including line breaks (`\n` in JSON), punctuation and typing errors. It must be unique in the section (make it longer if needed).
- `mention` must be an exact substring of `context`.

Save the file. Then run this and fix every error it reports:
```
python3 validate_checklist.py "TASK"
```

## Report back
Reply with ONLY the last line that the validator printed. Do not describe the patient or the notes.
