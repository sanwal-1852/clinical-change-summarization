# Clinical change summarization

Code and prompts of the PhD thesis *Evaluation of Methodologies for Summarizing Changes Between Hospital Visits in
Clinical Text* (Muhammad Sanwal, Akdeniz University, Department of Computer Engineering, 2026).

The thesis asks how a small language model can write a summary of one or two hospital visits that leaves out less
and does not invent more. It follows four paths:

1. **A rule-based system** that turns a discharge note into clinical statements and labels each concept with one of
   16 changes between two visits.
2. **The rule-based system with a language model**: the model writes the summary, and the system adds the changes
   that the two discharge lists show (the augmented summary).
3. **Prompt optimization**: the model revises its own prompt from evidence, compared with ProTeGi and GEPA.
4. **Fine-tuning a small model** (Qwen3.5-9B with low-rank adapters) to write the list of changes between two
   discharge notes.

## Contents

| Folder | What it holds | Status |
|---|---|---|
| `prompts/` | every prompt and brief of the experiments, word for word | available |
| `tested_prompts/` | prompts that were tried during the work but are not part of the final methods | available |
| `fine_tuning/` | change lists, training targets, training, decoding and scoring of the fourth path | available |
| `rule_based/` | the rule-based system and the comparison of two visits | available |
| `augmented_summary/` | the delete, cut and add steps of the augmented summary | available |
| `prompt_optimization/` | the prompt optimization loop, ProTeGi and GEPA, and the two scores | available |

## Data

The experiments use MIMIC-III discharge notes, which are available from PhysioNet to credentialed users under a data
use agreement. This repository contains no patient data: no note text, no checklist, no model output and no verdict
that is derived from the notes. To run the code, obtain MIMIC-III from PhysioNet and build the patient files as the
README of each folder describes.

## License

MIT, see `LICENSE`.
