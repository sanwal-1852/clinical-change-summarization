# The rule-based system

This folder holds the first path of the thesis (Sections 3.3 to 3.5): a program with fixed rules and dictionaries that
turns a discharge note into clinical assertions and compares the assertions of two visits. It uses no language model
and writes no text; every assertion keeps the sentence it comes from.

## Files

| File | What it does |
|---|---|
| `clinical_extractor.py` | assertions of one note: sections, sentences, mentions, polarity, experiencer, temporality, course, qualifiers, links |
| `clinical_lexicon.py` | the hand-written dictionaries and trigger lists |
| `clinical_typing.py` | semantic types of concept names (lexicon, QuickUMLS, stored UMLS cache) |
| `gliner_tier.py` | GLiNER as an optional extra source of candidate mentions |
| `visit_state.py` | the state of each concept at one visit |
| `transitions.py` | the comparison of two visits: 16 change labels with basis and evidence |
| `visit_store.py`, `shared_types.py` | storage of visit records and shared data types |
| `correction_memory.py`, `transition_memory.py`, `preference_model.py` | learning from the corrections of a reviewer |
| `kg_builder.py`, `kg_query.py` | the patient knowledge graph and its template questions |
| `constraint_builder.py`, `summary.py` | assertions as a block for a prompt, and a short text of the changes |
| `extended_comparison.py` | the extended configuration of the comparison of two visits (Section 4.2) |
| `identity.py` | identity across names: canonical names, shared UMLS concepts, trade names, acronyms |
| `value_direction.py` | the direction of a value from the flag that the note prints after it |
| `medication_lists.py` | started, stopped and changed doses from the two discharge medication lists |
| `stated_stability.py` | a persisted concept that the second note calls unchanged becomes stable |
| `build_umls_index.py` | the small UMLS index that identity across names reads |

## Use

```python
from clinical_extractor import ClinicalExtractor
from transitions import diff_visits, snapshot

extractor = ClinicalExtractor()
assertions_1, _ = extractor.extract(note_text_1, doc_id="patient_V1")
assertions_2, _ = extractor.extract(note_text_2, doc_id="patient_V2")
changes = diff_visits(snapshot(assertions_1, "V1", "2150-01-01"), snapshot(assertions_2, "V2", "2150-06-01"),
                      patient_id="patient")
```

A note text is the sections of the note, each written as `NAME:` and its body, separated by a blank line.

The extended configuration works on the stored assertions of both visits:

```python
from extended_comparison import compare_two_visits
from identity import UmlsIndex

changes, rows = compare_two_visits(
    {"V1": {"assertions": rows_1, "visit_date": "2150-01-01", "sections": sections_1},
     "V2": {"assertions": rows_2, "visit_date": "2150-06-01", "sections": sections_2}},
    patient_id="patient", index=UmlsIndex("umls_index.json"))
```

## Resources that are not in this repository

- **UMLS.** The typing uses a QuickUMLS index built from the UMLS (folder `QuickUMLS/quickumls_index_new` next to this
  folder, or the environment variable `QUICKUMLS_PATH`) and two cached files in `data/` (`umls_type_cache.json`,
  `lexicon_cui.json`). The UMLS license does not allow their redistribution; build them with your own UMLS license.
- **spaCy models.** scispaCy `en_core_sci_md` and, for typing, `en_ner_bc5cdr_md`.
- **GLiNER.** The GLiNER-BioMed large model in `models/gliner-biomed-large`, or set `KGP_GLINER_MODEL`. Set
  `KGP_USE_GLINER=0` to run with rules only.
- **Learning from corrections** stores its memory in `data/` or in the folder of `KGP_MEMORY_DIR`.

## Rules added for the fine-tuning study

| File | What it does |
|---|---|
| `lab_changes.py` | change sentences for laboratory values (new abnormal, worse, better, abnormal at both admissions) |
| `procedure_changes.py` | change sentences for procedures |
| `finding_changes.py` | change sentences for imaging and test findings |
| `semtypes.py` | UMLS semantic types of a concept, read from MRSTY.RRF |

In this study the extractor also keeps the flag `abnormal` of a lab value that is outside its reference range.
`fine_tuning/engine_draft.py` turns all change sentences of a patient into the engine draft.
