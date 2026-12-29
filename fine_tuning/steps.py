"""Training and decoding as separate processes, so that the GPU memory of one step is free for the next."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_python(script, arguments):
    subprocess.run([sys.executable, str(HERE / script)] + [str(a) for a in arguments], check=True)


def write_rows(rows, path):
    with open(path, "w") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def read_rows(path):
    with open(path) as file:
        return [json.loads(line) for line in file if line.strip()]


def train_step(rows, adapter_out, adapter_in, learning_rate, seed, held_out_rows):
    work = Path(tempfile.mkdtemp())
    write_rows(rows, work / "examples.jsonl")
    write_rows(held_out_rows, work / "held_out.jsonl")
    arguments = ["--examples", work / "examples.jsonl", "--held-out", work / "held_out.jsonl",
                 "--adapter-out", adapter_out, "--learning-rate", learning_rate, "--seed", seed,
                 "--result", work / "result.json", "--log", Path(adapter_out).parent / "train_log.jsonl"]
    if adapter_in:
        arguments += ["--adapter-in", adapter_in]
    run_python("training.py", arguments)
    return json.loads((work / "result.json").read_text())


def decode_step(rows, adapter=None, with_summary=False):
    work = Path(tempfile.mkdtemp())
    write_rows(rows, work / "inputs.jsonl")
    arguments = ["lists", "--inputs", work / "inputs.jsonl", "--out", work / "outputs.jsonl"]
    if adapter:
        arguments += ["--adapter", adapter]
    if with_summary:
        arguments += ["--with-summary"]
    run_python("decoding.py", arguments)
    return read_rows(work / "outputs.jsonl")
