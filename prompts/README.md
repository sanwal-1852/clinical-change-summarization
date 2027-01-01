# Prompts and briefs

All prompts and briefs are given word for word as they were used. Only local file paths in the briefs were
shortened. A word in braces, for example `{visit1}`, is replaced by the program with the text it names.

| File | Used for | Thesis |
|---|---|---|
| `summary_writer/P1_writer_one_visit.txt` | P1, writer prompt for one visit (the LLM alone) | Table 3.1, Appendix 5 |
| `summary_writer/P2_writer_two_visits.txt` | P2, writer prompt for two visits (the LLM alone) | Table 3.1, Appendix 5 |
| `summary_writer/P3_discharge_list_one_visit.txt` | P3, discharge-list prompt for one visit (added to P1) | Table 3.1, Appendix 5 |
| `summary_writer/P4_discharge_list_two_visits.txt` | P4, discharge-list prompt for two visits (added to P2) | Table 3.1, Appendix 5 |
| `summary_writer/P5_directed_prompt.txt` | P5, directed prompt (task, steps, kinds of change, rules, output form) | Section 3.6, Appendix 5 |
| `summary_writer/two_stage_prompt.txt` | two-stage prompt: copy the two discharge lists, then write the list lines | Section 4.4 |
| `prompt_optimization/P6_starting_prompt.txt` | P6, starting prompt of the prompt optimization methods | Section 3.7, Appendix 5 |
| `prompt_optimization/first_and_final/` | the starting prompt and the final prompt of each optimization method, writer and setting | Sections 3.7 and 4.5 |
| `prompt_optimization/intermediate/` | all other prompts that the optimization methods wrote | Sections 3.7 and 4.5 |
| `fine_tuning/P7_change_list.txt` | P7, change-list prompt: prompt draft and direct extractor | Section 3.9, Appendix 5 |
| `fine_tuning/P8_change_list_and_summary.txt` | P8, change list and summary in one answer | Section 3.9, Appendix 5 |
| `fine_tuning/P9_checker.txt` | P9, the checker (notes and a draft list) | Section 3.9, Appendix 5 |
| `fine_tuning/P10_summary_writer.txt` | P10, summary writer of the fine-tuning path | Section 3.9, Appendix 5 |
| `fine_tuning/prompt_choice/short_change_list_prompt.txt` | the short change-list prompt, compared with the detailed one before the main tests | Section 4.6.1 |
| `fine_tuning/prompt_choice/detailed_change_list_prompt.txt` | the detailed change-list prompt (P7 was derived from it) | Section 4.6.1 |
| `references/checklist_augmented_summary_test.md` | checklists of the test of the augmented summary | Section 3.8 |
| `references/checklist_reference_a.md` | reference A of the fine-tuning path | Section 3.9.2 |
| `references/checklist_reference_b.md` | reference B, written by a model of another family | Section 3.9.2 |
| `judges/sentence_judge_augmented_summary_test.md` | judge of the sentences and changes of the summaries | Section 3.8 |
| `judges/summary_judge_fine_tuning.md` | the two judges of the summaries of the fine-tuning path | Section 3.9.6 |
| `judges/reference_a_audit.md` | audit of reference A by two models of other families | Section 3.9.2 |
| `judges/unlisted_entry_audit.md` | audit of entries that reference A does not list | Section 3.9.6 |
| `raters/rater_instructions.md` | instructions of the two human raters | Section 3.8 |
