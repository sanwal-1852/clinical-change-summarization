# Tested prompts

These are the prompts that were tried during the work but are not prompts of the final methods. The prompts of the
final methods are in `../prompts/`. Each file gives the prompts word for word, as they stand in the original code. A
word in braces, for example `{what}`, is a value that the program put in at run time. Each file starts with one
paragraph that names the model and says how the prompt was used.

| File | What was tested | Model | Where in the thesis | Why it was not kept |
|---|---|---|---|---|
| `01_earlier_flan_t5_summary.txt` | summary of one note from its sections and a block of extracted facts | Flan-T5-large | Appendix 1, line 2 | no reference summaries to score it, and no use for two visits |
| `02_earlier_deepseek_summary_three_formats.txt` | summary from a list of facts in three formats (discharge summary, SOAP note, bullet list) | DeepSeek-R1-Distill-Llama-8B | Appendix 1, line 2 | same reason as file 01 |
| `03_earlier_llama_relation_extractor.txt` | relation between two entities, a check of the relation, and a new relation term | Llama 3 (instruction-tuned) | Appendix 1, line 4 | the extractor returned an empty answer for 26 of 26 prompts, and rules replaced it |
| `04_single_visit_prompt_versions.txt` | three versions of the summary of one visit, with and without the assertions of the rule-based system as a checklist | Qwen 7B | not reported (version 2 became prompt T1, Appendix 5) | the checklist route was replaced by the augmented summary |
| `05_llm_alone_phrases_and_changes.txt` | the LLM alone finds the clinical phrases and labels the changes between two visits, in five passes | Qwen2.5-7B-Instruct | Section 4.4, corpora B to D | level with the rule-based system on corpus B, and it reports changes for values that did not change |
| `06_llm_with_rule_based_rows.txt` | the LLM gets the rows of the rule-based system as a checklist (four variants) | Qwen2.5-7B-Instruct | Section 4.4, corpus C | the model mostly repeated the labels of the system |
| `07_choice_between_two_readers.txt` | where the LLM and the system disagree, the LLM chooses one label | Qwen2.5-7B-Instruct | development of Section 4.4, corpus D | 0.722 against 0.717 for the join by fixed rules, below the registered bar of 0.01 |
| `08_summary_from_assertions_and_rewording.txt` | a summary written only from the assertions, and a rewording of the fixed change lines | an LLM of the early runs | not reported | the thesis uses the fixed sentences without rewording |
| `09_medication_extractor.txt` | the change-list prompt P7 with the task sentence and step 1 changed, for a model fine-tuned on the medication changes alone | Qwen3.5-9B, fine-tuned | not reported | an exploratory test after the main results, not kept in the thesis |

The prompt optimization path also tried few-shot prompts (the starting prompt with one to three examples, Appendix 4).
They are not given here, because each example is a MIMIC-III note with its summary.
