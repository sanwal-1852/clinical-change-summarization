# Prompt optimization

This folder holds the prompt optimization study of the thesis (Sections 3.7 and 4.5): a loop in which the model
revises its own summarization prompt from evidence, compared with ProTeGi and GEPA under the same budget of prompt
evaluations.

| File | What it does |
|---|---|
| `settings.py` | the fixed settings: word ceiling, scorer, thresholds, budget, starting prompt |
| `facts.py` | the sections of a note and its facts |
| `claims.py` | claims of a summary, windows of sentences, and the two form checks |
| `postprocess.py` | the word ceiling applied after generation |
| `scores.py` | entailment faithfulness F and entailment coverage C with an NLI model |
| `reflection.py` | the evidence shown to the model and the five reflection modes |
| `search.py` | the loop of this study, ProTeGi and GEPA |

## Use

```python
import search

study = search.Search(model, write_and_score, notes)
best = search.loop(study)          # or search.protegi(study), search.gepa(study)
print(study.state["prompts"][best])
```

`model` is the writer used for reflection. It offers `generate(system, user, max_new)` with greedy decoding and
`count_tokens(system, user)`. `write_and_score(prompt, unit_ids)` writes the summaries of the given notes with the
prompt, applies `postprocess.finish`, scores them with `scores.score_summary` and returns
`{unit_id: (score, summary)}`. The prompts are in `prompts/prompt_optimization/`.
