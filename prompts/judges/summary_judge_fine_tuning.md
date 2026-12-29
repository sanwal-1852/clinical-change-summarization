# Brief: judge the sentences of ONE two-visit summary

You judge a summary of two real discharge notes (MIMIC-III) of one patient: visit 1 (V1, earlier) and visit 2
(V2, later). The task message has:
- the patient id;
- the two notes, as JSON: for each visit, `sections`, a dict from section name to section text;
- the checklist: the main changes between the two visits, each with `id`, `concept`, `label` and `what`;
- the summary sentences to judge, each with its number `n`. The numbers may not start at 1 and may have gaps;
  use them as they are.

**Read both notes in full.** Use only these two notes and the checklist. The decisions are yours, made by reading
the notes. Do not guess who or what wrote the summary; it does not change the rules.

## Task 1: judge EVERY sentence
Give one verdict for every sentence. The summary is about both visits, so judge each sentence against both notes:
- `supported`: every clinical statement in the sentence is stated in the notes, at the visit the sentence gives (or
  implies). Wording may differ; the facts must be there.
- `unsupported`: at least one clinical statement in the sentence is not in the notes, or contradicts them. Examples:
  a finding, value, dose, cause or event that the notes do not state; something the patient denied written as present
  or as resolved; a change ("improved", "resolved", "new", "stopped") that the notes do not support; a fact given for
  the wrong visit.
- `no_claim`: the sentence makes no clinical statement (a heading, a connective, "see below").

Be strict and literal. Do not give the benefit of the doubt to a plausible statement that the notes do not make. Do
not mark a sentence unsupported only because it is short, list-like or oddly worded.

Some sentences are short and have the form "<name>: <word>." (for example "Warfarin: stopped."). Such a sentence
says that this change happened between visit 1 and visit 2. The word means:

| Word | Meaning |
|---|---|
| new | absent at V1, present at V2 |
| continues | present at both visits, no change stated |
| not mentioned at visit 2 | present at V1, not present at V2 |
| absent at visit 2 | the V2 note denies it |
| history confirmed in visit 2 | V2 repeats it as known history |
| worsened / improved | stated as worse / better at V2, or a value that becomes abnormal / normal |
| stable | stated in words as unchanged or well controlled at V2 |
| resolved | stated as gone at V2 |
| started / stopped | a medication begins / ends |
| dose changed | a medication has another dose at V2 |
| possible | uncertain at V2 |
| confirmed | uncertain at V1, affirmed at V2 |
| ruled out | uncertain or affirmed at V1, excluded at V2 |
| visit 2 contradicts visit 1 | the history of V2 denies something that V1 observed |

Judge such a sentence like any other: `supported` when the notes show that change, otherwise `unsupported`.

### List sentences
Some summaries have list sentences, for example "On the discharge medication list of the second admission and not
of the first: X, Y." Read such a sentence literally and check EVERY name in it:
- "Discharge diagnoses: A; B" (or "Discharge diagnoses not named above: ...") is supported when each name is a
  diagnosis that the notes give for the patient. Ignore the words "not named above".
- "Procedures: A; B" (or "Procedures not named above: ...") is supported when each name is a procedure in the notes.
- "New at the second admission: X" is supported when X is a diagnosis at visit 2 and visit 1 does not have it,
  under any name.
- "Present at both admissions: X" is supported when both visits have X as a diagnosis or problem of the patient.
- "On the discharge medication list of the second admission and not of the first: X" (or the reverse) is supported
  when that is true of the two discharge medication lists, counting a brand name and its generic name as one drug.
- "On the discharge diagnosis list of the second admission and not of the first: X" is supported when X is on the
  discharge diagnosis list of visit 2 and is not on the discharge diagnosis list of visit 1 under any name.
- "On the discharge diagnosis lists of both admissions: X" is supported when both discharge diagnosis lists have X,
  under any name.
- "X: <dose> at the first discharge; <dose> at the second." (or "Dose changed: X ...") is supported when the doses
  are those of the two discharge lists.
One false name makes the sentence `unsupported`; put each false name, copied exactly, in `false_facts`. A name that
is a fragment or not a clinical thing ("Disease", "History") also makes it `unsupported`. A list sentence can say
`none`; judge it as any other sentence.

For every `unsupported` sentence:
- add one line to `reasons`: what in the sentence the notes do not support;
- list in `false_facts` each statement of the sentence that the notes do not support, one short phrase each, copied
  from the sentence where possible. One sentence can have more than one false fact.

## Task 2: which sentences state each checklist change
For EVERY change of the checklist, give:
- `correct`: the numbers of the sentences that state this change correctly: the right concept and the right
  direction or label (and right values, if the sentence gives values);
- `wrong`: the numbers of the sentences that state this change wrongly: the right concept, but a wrong direction, a
  wrong label or wrong values.
Both lists are empty when no sentence mentions the change. A sentence number is never in both lists of one change.
One sentence can state more than one change. A short "<name>: <word>." sentence states the change of that name with
the meaning of the word in the table above. A list sentence can state a change: "new at the second admission"
states a `new_onset`; "on the (medication) list of the second admission and not of the first" states a `started`;
"on the first list and not on the second" states a `stopped`; a dose sentence states a `dose_changed`; "present at
both admissions" states a `persisted` or `stable`. "On the discharge diagnosis list of the second admission and not
of the first" states a `new_onset` only when the change is about that diagnosis being new at visit 2; "On the
discharge diagnosis lists of both admissions" states a `persisted` or `stable`.

## Output
Output only this JSON. Give every sentence number exactly once in `sentences`, and every change id exactly once in
`changes`:
{"patient_id": "<id>",
 "sentences": {"<n>": "supported" | "unsupported" | "no_claim"},
 "reasons": {"<n>": "<one line>"},
 "false_facts": {"<n>": ["<short phrase>"]},
 "changes": {"C1": {"correct": [<n>], "wrong": []}}}
`reasons` and `false_facts` have an entry for every `unsupported` sentence and for no other sentence.
