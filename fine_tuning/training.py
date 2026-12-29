"""QLoRA fine-tuning of Qwen3.5-9B on change lists.

The base model is loaded in 4-bit NF4 with bf16 compute. Low-rank adapters (rank 16, alpha 32, dropout 0.05) are placed
on every linear layer of the language model. The loss is the cross-entropy of the answer tokens only; the prompt
tokens are masked. One example per step, AdamW with a constant learning rate and weight decay 0.01.
"""
import contextlib
import json
import random
import time
from pathlib import Path

MODEL_NAME = "Qwen/Qwen3.5-9B"
MAX_TOKENS = 24576
IGNORED = -100
LOSS_CHUNK = 512
NOT_ADAPTED = ("visual", "vision", "merger", "mtp", "lm_head", "embed")
ASSISTANT_START = "<|im_start|>assistant\n<think>\n\n</think>\n\n"


def load_tokenizer(model_name=MODEL_NAME):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(model_name)


def chat_prompt(tokenizer, system, user):
    """The chat prompt of Qwen3.5 with thinking switched off."""
    text = tokenizer.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                         tokenize=False, add_generation_prompt=True, enable_thinking=False)
    if not text.endswith(ASSISTANT_START):
        raise ValueError("the chat template did not switch thinking off")
    return text


def build_example(tokenizer, system, user, answer):
    """Token ids and labels of one example; the labels of the prompt tokens are masked."""
    prompt_ids = tokenizer(chat_prompt(tokenizer, system, user), add_special_tokens=False)["input_ids"]
    answer_ids = tokenizer(answer + "<|im_end|>", add_special_tokens=False)["input_ids"]
    if len(prompt_ids) + len(answer_ids) > MAX_TOKENS:
        raise ValueError(f"the example has {len(prompt_ids) + len(answer_ids)} tokens, more than {MAX_TOKENS}")
    return {"input_ids": prompt_ids + answer_ids, "labels": [IGNORED] * len(prompt_ids) + answer_ids,
            "n_answer": len(answer_ids)}


def examples_for_epochs(rows, epochs, seed):
    """The first epoch in the given order; every later epoch in a new shuffle."""
    ordered = list(rows)
    for epoch in range(1, epochs):
        shuffled = list(rows)
        random.Random(seed + 7919 * epoch).shuffle(shuffled)
        ordered += shuffled
    return ordered


def load_model(model_name=MODEL_NAME):
    """The base model in 4-bit NF4 with double quantization and bf16 compute, on the first GPU."""
    import torch
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    quantization = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
                                      bnb_4bit_compute_dtype=torch.bfloat16)
    settings = {"quantization_config": quantization, "device_map": {"": 0}, "dtype": torch.bfloat16}
    try:
        return AutoModelForCausalLM.from_pretrained(model_name, **settings)
    except ValueError:
        from transformers import AutoModelForImageTextToText
        return AutoModelForImageTextToText.from_pretrained(model_name, **settings)


def adapted_layer_names(model):
    """Every linear layer of the language model; never the vision parts, the embeddings or the output head."""
    import torch.nn as nn
    names = [name for name, module in model.named_modules()
             if isinstance(module, nn.Linear) and not any(word in name.lower() for word in NOT_ADAPTED)]
    if not names:
        raise RuntimeError("no linear layer found for the adapters")
    return names


def prepare_for_training(model, adapter_in=None):
    """Freeze the base model (it stays bf16), switch on gradient checkpointing and add new or stored adapters."""
    from peft import LoraConfig, PeftModel, get_peft_model
    for parameter in model.parameters():
        parameter.requires_grad = False
    if hasattr(model, "activation_checkpointing_enable"):
        model.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
    else:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    if adapter_in:
        return PeftModel.from_pretrained(model, str(adapter_in), is_trainable=True)
    config = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, target_modules=adapted_layer_names(model),
                        task_type="CAUSAL_LM", bias="none")
    return get_peft_model(model, config)


@contextlib.contextmanager
def bf16_forward(model):
    """Run the forward and backward passes in bf16 while the adapter weights stay fp32.

    peft would cast the input of each adapter to the fp32 weight; under autocast this cast is not needed and would
    create large fp32 copies of the activations, so it is switched off.
    """
    import torch
    from peft.helpers import disable_input_dtype_casting
    with torch.autocast(device_type="cuda", dtype=torch.bfloat16), disable_input_dtype_casting(model):
        yield


def cross_entropy_sum(logits, targets):
    """Summed cross-entropy in chunks of LOSS_CHUNK positions; each chunk is recomputed in the backward pass."""
    import torch
    import torch.nn.functional as F
    from torch.utils.checkpoint import checkpoint

    def chunk_loss(chunk_logits, chunk_targets):
        return F.cross_entropy(chunk_logits.float(), chunk_targets, reduction="sum", ignore_index=IGNORED)

    total = 0.0
    for start in range(0, targets.shape[0], LOSS_CHUNK):
        chunk_logits = logits[start:start + LOSS_CHUNK]
        chunk_targets = targets[start:start + LOSS_CHUNK]
        if torch.is_grad_enabled() and chunk_logits.requires_grad:
            total = total + checkpoint(chunk_loss, chunk_logits, chunk_targets, use_reentrant=False)
        else:
            total = total + chunk_loss(chunk_logits, chunk_targets)
    return total


def answer_loss(model, example):
    """Mean cross-entropy over the answer tokens. Only the logits of the answer positions are computed."""
    import torch
    n_answer = example["n_answer"]
    input_ids = torch.tensor([example["input_ids"]], device="cuda")
    output = model(input_ids=input_ids, use_cache=False, logits_to_keep=n_answer + 1)
    logits = output.logits[0, -(n_answer + 1):-1]
    targets = torch.tensor(example["input_ids"][-n_answer:], device="cuda")
    return cross_entropy_sum(logits, targets) / n_answer


def held_out_loss(model, examples):
    """Mean answer loss per token over held-out examples."""
    import torch
    model.eval()
    total, tokens = 0.0, 0
    with torch.no_grad():
        for example in examples:
            with bf16_forward(model):
                loss = answer_loss(model, example)
            total += float(loss) * example["n_answer"]
            tokens += example["n_answer"]
    return total / tokens


def train(rows, adapter_out, adapter_in=None, learning_rate=1e-4, gradient_accumulation=1, epochs=1, seed=0,
          held_out_rows=(), log_path=None, model_name=MODEL_NAME):
    """Train adapters on rows of {"pid", "system", "user", "answer"} and save them in adapter_out.

    Returns the training losses and, when held_out_rows are given, the held-out loss after training.
    """
    import torch
    tokenizer = load_tokenizer(model_name)
    examples = [dict(build_example(tokenizer, r["system"], r["user"], r["answer"]), pid=r["pid"])
                for r in examples_for_epochs(rows, epochs, seed)]
    held_out = [dict(build_example(tokenizer, r["system"], r["user"], r["answer"]), pid=r["pid"]) for r in held_out_rows]
    model = prepare_for_training(load_model(model_name), adapter_in)
    model.train()
    parameters = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(parameters, lr=learning_rate, weight_decay=0.01)
    optimizer.zero_grad()
    losses = []
    started = time.time()
    for step, example in enumerate(examples, start=1):
        with bf16_forward(model):
            loss = answer_loss(model, example)
            (loss / gradient_accumulation).backward()
        if step % gradient_accumulation == 0 or step == len(examples):
            optimizer.step()
            optimizer.zero_grad()
        losses.append(float(loss))
        if log_path:
            with open(log_path, "a") as log:
                log.write(json.dumps({"step": step, "pid": example["pid"], "loss": float(loss),
                                      "seconds": round(time.time() - started, 1)}) + "\n")
    Path(adapter_out).mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(adapter_out))
    result = {"train_losses": losses, "n_examples": len(examples), "learning_rate": learning_rate}
    if held_out:
        result["held_out_loss"] = held_out_loss(model, held_out)
    return result


def main():
    import argparse
    from steps import read_rows
    parser = argparse.ArgumentParser(description="Train adapters on a JSONL file of examples.")
    parser.add_argument("--examples", required=True)
    parser.add_argument("--adapter-out", required=True)
    parser.add_argument("--adapter-in")
    parser.add_argument("--held-out")
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--log")
    parser.add_argument("--result", required=True)
    args = parser.parse_args()
    held_out = read_rows(args.held_out) if args.held_out else []
    result = train(read_rows(args.examples), args.adapter_out, args.adapter_in, args.learning_rate, seed=args.seed,
                   held_out_rows=held_out, log_path=args.log)
    Path(args.result).write_text(json.dumps(result))


if __name__ == "__main__":
    main()
