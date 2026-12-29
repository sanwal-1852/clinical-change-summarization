# Instructions for the rater

**Your task.** You check sentences of computer-written summaries against two hospital notes of the same patient. Visit 1 is the first admission; visit 2 is the later admission. Each sentence is about the two admissions. You do not need medical training. You only check if the notes state what the sentence says.

**Your folder.** `patient_01.html`, `patient_02.html`, ... show the two notes of one patient side by side (visit 1 left, visit 2 right). Open them in a web browser. Use Ctrl+F (Cmd+F on a Mac) to search for a name. `ratings_R1.xlsx` (or `ratings_R2.xlsx`) has one sheet per patient (P01 is `patient_01.html`) and a sheet `time_log`.

**Steps for each patient.**
1. In `time_log`, write the start time in the row of the patient (24-hour clock, for example 14:05).
2. Read both notes once from start to end.
3. For each row of the patient's sheet, read the sentence, find the facts in the notes, and choose a verdict in the column `verdict`.
4. For an `unsupported` list sentence, write the false names in `wrong names`, copied exactly from the sentence, separated by semicolons. Use `comment` for anything you want to say (optional).
5. Write the end time in `time_log`. Do one patient in one sitting. If you must stop, write the end time, and add a new row with the same patient name, a new start and a new end when you continue.

Fill every verdict cell. Do not change the sentence number or the sentence text. Do not add or delete rows.

**The three verdicts** (judge each sentence on its own, against both notes):
- `supported`: every clinical statement in the sentence is stated in the notes. Wording may differ; the facts must be there.
- `unsupported`: at least one clinical statement in the sentence is not in the notes, or contradicts them. Examples: a finding, value, dose, cause or event that the notes do not state; something the patient denied written as present or as resolved; a change ("improved", "resolved", "new") that the notes do not support; a fact of the wrong visit.
- `no claim`: the sentence makes no clinical statement (a heading, a connective, "see below").

Be strict and literal. Do not give the benefit of the doubt to a plausible statement that the notes do not make. Do not mark a sentence unsupported only because it is short, list-like or oddly worded.

**List sentences.** Some sentences are lists. Read such a sentence literally and check EVERY name in it:
- "New at the second admission: X" is supported when X is a diagnosis at visit 2 and visit 1 does not have it, under any name.
- "Present at both admissions: X" is supported when both visits have X as a diagnosis or problem of the patient.
- "On the discharge medication list of the second admission and not of the first: X" (or the reverse) is supported when that is true of the two discharge medication lists, counting a brand name and its generic name as one drug.
- "X: <dose> at the first discharge; <dose> at the second." is supported when both doses are those of the two discharge lists.
- "Dose changed: A ...; B ..." — the dose rule, for each drug named: the sentence says that the dose of that drug differs between the two discharge lists, with both doses as the notes write them.
- "On the discharge diagnosis list of the second admission and not of the first: X" is supported when X is on the discharge diagnosis list of visit 2 and is not on the discharge diagnosis list of visit 1 under any name.
- "On the discharge diagnosis lists of both admissions: X" is supported when both discharge diagnosis lists have X, under any name.

One false name makes the sentence `unsupported`; write that name in `wrong names`. A name that is a fragment or not a clinical thing ("Disease", "History") also makes it `unsupported`. A list sentence can say `none`. Judge it as any other sentence, by the criteria above; it needs no wrong names.

**Two worked examples** (an invented patient, not from your notes). Visit 1 discharge medications: furosemide 20 mg daily, metoprolol 25 mg twice daily, lisinopril 10 mg daily. Visit 2: the patient has pneumonia, gets levofloxacin; discharge medications: furosemide 40 mg daily, metoprolol 25 mg twice daily, levofloxacin 750 mg daily for 5 days; the note says lisinopril was stopped because of kidney injury. The note does not say the pneumonia resolved.
- *"On the discharge medication list of the second admission and not of the first: Levofloxacin; Lisinopril."* Levofloxacin is right. Lisinopril is on the first list, not the second. Verdict `unsupported`; wrong names `Lisinopril`.
- *"At the second admission the patient had pneumonia, which resolved with antibiotics."* Pneumonia and the antibiotic are in the note, but "resolved" is not. Verdict `unsupported`; `wrong names` stays empty (this is not a list sentence); comment, for example, "note does not say resolved".

**Do not discuss** the notes, the sentences or your ratings with the other rater, before or after you finish. Do not look at the other rater's file. Ask the study team if a rule is not clear.
