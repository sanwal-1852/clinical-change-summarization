# Prompts and briefs

All prompts and briefs are given word for word as they were used. Only local file paths in the briefs were
shortened. A word in braces, for example `{visit1}`, is replaced by the program with the text it names.

| File | Used for | Thesis |
|---|---|---|
| `summary_writer/writer_one_visit.txt` | the writer (LLM alone), summary of one visit | Appendix 5, T1 |
| `summary_writer/writer_two_visits.txt` | the writer (LLM alone), summary of two visits | Appendix 5, T2 |
| `summary_writer/structured_request_one_visit.txt` | added to T1 for the structured prompt | Appendix 5, T3 |
| `summary_writer/structured_request_two_visits.txt` | added to T2 for the structured prompt | Appendix 5, T4 |
| `prompt_optimization/starting_prompt.txt` | starting prompt of the optimization loops | Section 3.7 |
| `fine_tuning/list_only.txt` | list-only prompt: prompt draft and direct extractor | Appendix 5, A1 |
| `fine_tuning/list_and_summary.txt` | list and summary in one answer | Appendix 5, A2 |
| `fine_tuning/checker.txt` | the checker (notes and a draft list) | Appendix 5, A3 |
| `fine_tuning/summary_writer.txt` | summary writer of the fine-tuning path | Appendix 5, A4 |
| `fine_tuning/list_only_medications.txt` | medication extractor (A1 with two lines changed) | Section 4.6.4 |
| `references/checklist_augmented_summary_test.md` | checklists of the test of the augmented summary | Section 3.8 |
| `references/checklist_reference_a.md` | reference A of the fine-tuning path | Section 3.9.2 |
| `references/checklist_reference_b.md` | reference B, written by a model of another family | Section 3.9.2 |
| `judges/sentence_judge_augmented_summary_test.md` | judge of the sentences and changes of the summaries | Section 3.8 |
| `judges/summary_judge_fine_tuning.md` | the two judges of the summaries of the fine-tuning path | Section 3.9.6 |
| `judges/reference_a_audit.md` | audit of reference A by two models of other families | Section 3.9.2 |
| `judges/unlisted_entry_audit.md` | audit of entries that reference A does not list | Section 3.9.6 |
| `raters/rater_instructions.md` | instructions of the two human raters | Section 3.8 |
