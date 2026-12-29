# The augmented summary

This folder holds the second path of the thesis (Sections 3.6 and 4.4): the language model writes the summary alone,
and the rule-based system then deletes certain unsupported details and adds fixed sentences from the discharge lists.

## Files

| File | What it does |
|---|---|
| `augment.py` | registers a patient and runs the three steps on one summary |
| `check.py` | the delete step: a sentence with a number the note does not hold, or with the opposite polarity, is removed |
| `cut.py` | the cut step: a sentence keeps the part that the note supports (follow-up and number detectors) |
| `add.py` | the add step: fixed sentences for the items and changes that the kept summary does not name |
| `record.py` | the major items of each visit and the change sentences of the two discharge lists |
| `sentences.py` | the sentence splitter of the summaries |
| `settings.py` | the settings of the final experiment |

## Use

The folder `rule_based/` must be on the Python path.

```python
import augment

augment.prepare_patient(pid, visits, raw_assertions, "umls_index.json", related)
result = augment.augment(pid, "LONG", sentences)   # "V1" or "V2" for the summary of one visit
summary = result["kept"] + result["added"]
```

`visits` holds the date and the sections of each note, `raw_assertions` the stored assertions of the rule-based
system for each note, and `related` the related UMLS concepts. Build the UMLS files with
`rule_based/build_umls_index.py` (a UMLS license is needed).
