"""Greedy decoding with vLLM: change lists under the JSON schema, and free-text summaries.

The base model is quantized to 4-bit NF4 while it is loaded (vLLM bitsandbytes), as in training, and an adapter can be
applied on top of it.
"""
import json
import re

from change_list import clean_entries, json_schema, remove_repeats
from training import MAX_TOKENS, MODEL_NAME, chat_prompt, load_tokenizer

MAX_NEW_TOKENS = 8192
MAX_SUMMARY_TOKENS = 1024


def parse_list(text):
    """The entries of a list text and how they were read: "json", "recovered" or "failed".

    When the whole text is not valid JSON, complete entries are read one by one after the start of the list, up to the
    first entry that is broken.
    """
    try:
        data = json.loads(text)
        if isinstance(data, dict) and isinstance(data.get("changes"), list):
            return [entry for entry in data["changes"] if isinstance(entry, dict)], "json"
    except (ValueError, TypeError):
        pass
    start = re.search(r'\{\s*"changes"\s*:\s*\[', text or "")
    if not start:
        return [], "failed"
    decoder = json.JSONDecoder()
    position, entries = start.end(), []
    while position < len(text):
        while position < len(text) and text[position] in " \t\r\n,":
            position += 1
        if position >= len(text) or text[position] != "{":
            break
        try:
            entry, end = decoder.raw_decode(text, position)
        except ValueError:
            next_line = text.find("\n{", position + 1)
            if next_line < 0:
                break
            position = next_line + 1
            continue
        if isinstance(entry, dict):
            entries.append(entry)
        position = end
    return (entries, "recovered") if entries else ([], "failed")


def output_row(pid, text, n_tokens, finish_reason, with_summary):
    """One decoded list: the raw text, the entries without exact repeats and counts."""
    entries, parse_mode = parse_list(text)
    cleaned = clean_entries(entries)
    kept, n_repeats = remove_repeats(cleaned)
    row = {"pid": pid, "text": text, "parsed": kept, "n_items_raw": len(cleaned), "n_repeats_removed": n_repeats,
           "n_tokens": n_tokens, "hit_limit": finish_reason == "length", "parse_mode": parse_mode}
    if with_summary:
        try:
            row["summary"] = json.loads(text).get("summary", "")
        except (ValueError, AttributeError):
            row["summary"] = ""
    return row


def make_engine(model_name=MODEL_NAME, gpu_memory=0.92):
    from vllm import LLM
    return LLM(model=model_name, dtype="bfloat16", enable_lora=True, max_lora_rank=16,
               max_model_len=MAX_TOKENS + 1024, gpu_memory_utilization=gpu_memory, quantization="bitsandbytes")


def adapter_request(adapter):
    from vllm.lora.request import LoRARequest
    return LoRARequest("adapter", 1, str(adapter)) if adapter else None


def decode_lists(rows, adapter=None, with_summary=False, engine=None, model_name=MODEL_NAME):
    """Change lists for rows of {"pid", "system", "user"}; greedy, the output held to the schema."""
    from vllm import SamplingParams
    from vllm.sampling_params import StructuredOutputsParams
    tokenizer = load_tokenizer(model_name)
    prompts = [chat_prompt(tokenizer, row["system"], row["user"]) for row in rows]
    engine = engine or make_engine(model_name)
    sampling = SamplingParams(temperature=0, max_tokens=MAX_NEW_TOKENS,
                              structured_outputs=StructuredOutputsParams(json=json_schema(with_summary)))
    outputs = engine.generate(prompts, sampling, lora_request=adapter_request(adapter))
    return [output_row(row["pid"], out.outputs[0].text, len(out.outputs[0].token_ids), out.outputs[0].finish_reason,
                       with_summary)
            for row, out in zip(rows, outputs)]


def decode_summaries(rows, adapter=None, temperature=0.0, samples=1, seed=None, engine=None, model_name=MODEL_NAME):
    """Free-text summaries for rows of {"pid", "system", "user"}; one row for each sample."""
    from vllm import SamplingParams
    tokenizer = load_tokenizer(model_name)
    prompts = [chat_prompt(tokenizer, row["system"], row["user"]) for row in rows]
    engine = engine or make_engine(model_name)
    settings = {"temperature": float(temperature), "n": int(samples), "max_tokens": MAX_SUMMARY_TOKENS}
    if seed is not None:
        settings["seed"] = int(seed)
    outputs = engine.generate(prompts, SamplingParams(**settings), lora_request=adapter_request(adapter))
    summaries = []
    for row, out in zip(rows, outputs):
        for number, sample in enumerate(out.outputs):
            summaries.append({"pid": row["pid"], "sample": number, "summary": sample.text.strip(),
                              "n_tokens": len(sample.token_ids), "hit_limit": sample.finish_reason == "length"})
    return summaries


def main():
    import argparse
    from steps import read_rows, write_rows
    parser = argparse.ArgumentParser(description="Decode change lists or summaries for a JSONL file of inputs.")
    parser.add_argument("what", choices=("lists", "summaries"))
    parser.add_argument("--inputs", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--adapter")
    parser.add_argument("--with-summary", action="store_true")
    args = parser.parse_args()
    rows = read_rows(args.inputs)
    if args.what == "lists":
        outputs = decode_lists(rows, args.adapter, args.with_summary)
    else:
        outputs = decode_summaries(rows, args.adapter)
    write_rows(outputs, args.out)


if __name__ == "__main__":
    main()
