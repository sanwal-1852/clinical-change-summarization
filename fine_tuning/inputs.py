"""Patient files and the model inputs built from the prompts."""
import json
from pathlib import Path

from change_list import MAX_ENTRIES, note_to_text, reading_order, remove_repeats, to_json
from reference import read_note

PROMPTS = Path(__file__).resolve().parent.parent / "prompts" / "fine_tuning"
TESTED_PROMPTS = Path(__file__).resolve().parent.parent / "tested_prompts"


def read_prompt(name):
    """The system message and the user template of prompts/fine_tuning/<name>.txt (or tested_prompts/<name>.txt)."""
    path = PROMPTS / f"{name}.txt"
    if not path.exists():
        path = TESTED_PROMPTS / f"{name}.txt"
    text = path.read_text()
    system = text.split("=====SYSTEM=====", 1)[1].split("=====USER=====", 1)[0].strip()
    user = text.split("=====USER=====", 1)[1].strip("\n")
    return system, user


def patient_record(pid, service, note_path, draft=None, draft_from_model=True):
    """The record that every step reads: both note texts and, for a checker, a draft list.

    A draft loses its exact repeats. A draft that a model wrote also keeps only its first MAX_ENTRIES entries, the
    entries that the decoding limit allows; the list of the rule-based system is not cut.
    """
    note = read_note(note_path)
    record = {"pid": pid, "service": service, "v1_text": note_to_text(note["V1"]), "v2_text": note_to_text(note["V2"])}
    if draft is not None:
        entries = list(draft)[:MAX_ENTRIES] if draft_from_model else list(draft)
        record["draft"] = remove_repeats(entries)[0]
    return record


def load_records(folder):
    return {path.stem: json.loads(path.read_text()) for path in sorted(Path(folder).glob("*.json"))}


def fill(template, visit1, visit2, draft=None):
    """The user message: the notes (and the draft) put in place of {visit1}, {visit2} and {draft}."""
    message = template.replace("{visit1}", visit1).replace("{visit2}", visit2)
    if draft is not None:
        message = message.replace("{draft}", to_json(draft))
    return message


def notes_input(record, prompt_name="P7_change_list"):
    """Input of a system that reads the notes only (list-only prompt, direct or medication extractor)."""
    system, template = read_prompt(prompt_name)
    return {"pid": record["pid"], "system": system, "user": fill(template, record["v1_text"], record["v2_text"])}


def checker_input(record):
    """Input of the checker: the notes and the draft, the draft in the reading order of the notes."""
    system, template = read_prompt("P9_checker")
    draft = reading_order(record["draft"], record["v1_text"], record["v2_text"])
    return {"pid": record["pid"], "system": system,
            "user": fill(template, record["v1_text"], record["v2_text"], draft)}
