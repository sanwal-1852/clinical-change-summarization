"""The two scores of a summary, entailment faithfulness F and entailment coverage C.

The support of a statement in a text is the highest entailment probability over the windows of three sentences of
the text. F is the mean support of the claims of the summary in the note; C is the mean support of the core facts of
the note in the summary.
"""
import settings
from claims import atomise, duplicate_lines, verbatim_overlap, windows


def load_nli(model_id=settings.SCORER):
    """The NLI model in fp32 on the GPU, and the column of its entailment label."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id, torch_dtype=torch.float32).cuda().eval()
    labels = {str(name).lower(): column for name, column in model.config.label2id.items()}
    column = next((c for name, c in labels.items() if name.startswith("entail") or name.startswith("support")), None)
    if column is None and model.config.num_labels == 2:
        column = 1
    if column is None:
        raise ValueError(f"no entailment label in {model.config.label2id}")
    return tokenizer, model, column


def best_entailment(nli, premises, hypothesis):
    """The highest entailment probability of the hypothesis over the premises, and the index of that premise."""
    import torch
    tokenizer, model, column = nli
    best, best_index = 0.0, -1
    for start in range(0, len(premises), settings.NLI_BATCH):
        batch = premises[start:start + settings.NLI_BATCH]
        encoded = tokenizer(batch, [hypothesis] * len(batch), return_tensors="pt", padding=True, truncation=True,
                            max_length=settings.NLI_MAX_LENGTH).to("cuda")
        with torch.no_grad():
            probabilities = model(**encoded).logits.softmax(-1)[:, column]
        top = int(probabilities.argmax())
        if float(probabilities[top]) > best:
            best, best_index = float(probabilities[top]), start + top
    return best, best_index


def mean(values):
    return round(sum(values) / len(values), 4) if values else None


def score_summary(nli, summary, note_text, note_facts, core_sections=settings.CORE_SECTIONS):
    """F, C and the details that the reflection reads, for one summary of one note."""
    note_windows = windows(note_text, settings.NLI_WINDOW, settings.NLI_STRIDE)
    claims = atomise(summary)
    supports = [best_entailment(nli, note_windows, claim) for claim in claims]
    summary_windows = windows(summary, settings.NLI_WINDOW, settings.NLI_STRIDE) or [summary or ""]
    facts = [{"section": section, "fact": fact} for section, items in note_facts.items() for fact in items]
    fact_scores = [best_entailment(nli, summary_windows, fact["fact"])[0] for fact in facts]
    core = [score for fact, score in zip(facts, fact_scores) if fact["section"] in core_sections]
    return {
        "F": mean([support for support, _ in supports]),
        "coverage_core": mean(core),
        "recall_core": mean([1.0 if score >= settings.COVERED_THRESHOLD else 0.0 for score in core]),
        "claims": claims,
        "per_claim": [round(support, 4) for support, _ in supports],
        "per_claim_window": [index for _, index in supports],
        "per_fact": [dict(fact, score=round(score, 4)) for fact, score in zip(facts, fact_scores)],
        "verbatim_overlap": round(verbatim_overlap(summary, note_text), 4),
        "duplicate_lines": round(duplicate_lines(summary), 4),
    }
