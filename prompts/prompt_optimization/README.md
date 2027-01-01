# Prompts of the prompt optimization path

All prompts are given word for word as the models wrote them, with one exception (see *Phrases from notes* below). A prompt is the system message of the writer. The note follows as the user message. The study is described in Sections 3.7 and 4.5 of the thesis.

| File or folder | Content |
|---|---|
| `P6_starting_prompt.txt` | P6, the starting prompt of every method (Table 3.1, Appendix 5) |
| `first_and_final/` | the starting prompt and the final prompt of each method, writer and setting (17 files) |
| `intermediate/` | every other prompt that a method wrote between the starting prompt and its last prompt (122 files) |

**Settings.** In the first setting the writer reads the whole note. In the second setting the section *brief hospital course* is removed from the input. Both settings start from the same prompt.

**Final prompt.** As Section 3.7.1 of the thesis defines it: for the previous-prompt loop the fourth revision, for the best-prompt loop the best prompt after the fifth evaluation, and for ProTeGi and GEPA the prompt that the method returns. The best-prompt loop can write prompts after its final prompt, and these are in `intermediate/`.

## first_and_final/

| File | Setting | Writer | Method | Identifier in the study |
|---|---|---|---|---|
| `starting_prompt.txt` | both | both | all | `naive_seed` |
| `first_setting_mistral_7b_previous_prompt_loop_final.txt` | first | Mistral-7B-Instruct-v0.3 | previous-prompt loop | `mistral_iteration_4` |
| `first_setting_mistral_7b_best_prompt_loop_final.txt` | first | Mistral-7B-Instruct-v0.3 | best-prompt loop | `mistral_bestparent_iteration_3` |
| `first_setting_mistral_7b_protegi_final.txt` | first | Mistral-7B-Instruct-v0.3 | ProTeGi | `mistral_protegi_iteration_8` |
| `first_setting_mistral_7b_gepa_final.txt` | first | Mistral-7B-Instruct-v0.3 | GEPA | `mistral_gepa_candidate_14` |
| `first_setting_qwen3.5_9b_previous_prompt_loop_final.txt` | first | Qwen3.5-9B | previous-prompt loop | `qwen35_iteration_4` |
| `first_setting_qwen3.5_9b_best_prompt_loop_final.txt` | first | Qwen3.5-9B | best-prompt loop | `qwen35_bestparent_iteration_3` |
| `first_setting_qwen3.5_9b_protegi_final.txt` | first | Qwen3.5-9B | ProTeGi | `qwen35_protegi_iteration_12` |
| `first_setting_qwen3.5_9b_gepa_final.txt` | first | Qwen3.5-9B | GEPA | `qwen35_gepa_candidate_15` * |
| `second_setting_mistral_7b_previous_prompt_loop_final.txt` | second | Mistral-7B-Instruct-v0.3 | previous-prompt loop | `mistral_p2_iteration_4` |
| `second_setting_mistral_7b_best_prompt_loop_final.txt` | second | Mistral-7B-Instruct-v0.3 | best-prompt loop | `mistral_p2_bestparent_iteration_3` |
| `second_setting_mistral_7b_protegi_final.txt` | second | Mistral-7B-Instruct-v0.3 | ProTeGi | `mistral_p2_protegi_iteration_2` |
| `second_setting_mistral_7b_gepa_final.txt` | second | Mistral-7B-Instruct-v0.3 | GEPA | `mistral_p2_gepa_candidate_1` |
| `second_setting_qwen3.5_9b_previous_prompt_loop_final.txt` | second | Qwen3.5-9B | previous-prompt loop | `qwen35_p2_iteration_4` * |
| `second_setting_qwen3.5_9b_best_prompt_loop_final.txt` | second | Qwen3.5-9B | best-prompt loop | `qwen35_p2_bestparent_iteration_4` |
| `second_setting_qwen3.5_9b_protegi_final.txt` | second | Qwen3.5-9B | ProTeGi | `qwen35_p2_protegi_iteration_2` |
| `second_setting_qwen3.5_9b_gepa_final.txt` | second | Qwen3.5-9B | GEPA | `qwen35_p2_gepa_candidate_2` * |

\* contains replaced phrases (see below).

## intermediate/

The files are in `intermediate/<setting>/<writer>/<method>/`. A file name starts with the position of the prompt in the order of the method (`01` is the first prompt after the starting prompt) and then gives its identifier in the study.

| Setting | Writer | Previous-prompt loop | Best-prompt loop | ProTeGi | GEPA |
|---|---|---|---|---|---|
| first | Mistral-7B-Instruct-v0.3 | 3 | 4 | 16 | 24 |
| first | Qwen3.5-9B | 3 | 4 | 19 | 19 |
| second | Mistral-7B-Instruct-v0.3 | 3 | 4 | 3 | 5 |
| second | Qwen3.5-9B | 3 | 4 | 3 | 5 |

## Phrases from notes

During the search the writer saw evidence from the development notes, the claims with the lowest support and the facts that no summary stated. In 20 of the prompts it copied short phrases of these MIMIC-III notes into its examples, for example a laboratory value or the name of a graft. MIMIC-III text may not be shared, so each such phrase is replaced by `[phrase from a note removed]`. Nothing else is changed. The affected prompts are:

`qwen35_gepa_candidate_10`, `qwen35_gepa_candidate_12`, `qwen35_gepa_candidate_13`, `qwen35_gepa_candidate_14`, `qwen35_gepa_candidate_15`, `qwen35_gepa_candidate_16`, `qwen35_gepa_candidate_17`, `qwen35_gepa_candidate_18`, `qwen35_gepa_candidate_20`, `qwen35_gepa_candidate_4`, `qwen35_gepa_candidate_5`, `qwen35_gepa_candidate_6`, `qwen35_gepa_candidate_7`, `qwen35_gepa_candidate_9`, `qwen35_p2_gepa_candidate_2`, `qwen35_p2_gepa_candidate_3`, `qwen35_p2_gepa_candidate_5`, `qwen35_p2_gepa_candidate_6`, `qwen35_p2_iteration_3`, `qwen35_p2_iteration_4`

The few-shot prompts and the loop that starts from a few-shot prompt are not given, because each example in them is a MIMIC-III note with its summary (see `tested_prompts/README.md`).
