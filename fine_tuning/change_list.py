"""The change list: entries of (concept, label, quote from visit 1, quote from visit 2)."""
import json

LABELS = (
    "new_onset", "persisted", "not_mentioned", "assessed_absent", "corroborated",
    "worsening", "improving", "stable", "resolved",
    "started", "stopped", "dose_changed",
    "provisional", "confirmed", "refuted", "contradiction",
)
MEDICATION_LABELS = ("started", "stopped", "dose_changed")
FIELDS = ("concept", "label", "visit1_quote", "visit2_quote")
MAX_ENTRIES = 60
MAX_QUOTE_CHARACTERS = 200


def note_to_text(sections):
    """The text of one note: every section as 'NAME:' followed by its body, separated by a blank line."""
    return "\n\n".join(f"{name}:\n{body}" for name, body in sections.items())


def normalize(text):
    """Lower case with every run of white space replaced by one space."""
    return " ".join((text or "").lower().split())


def clean_entries(entries):
    """Keep the entries that are objects; every field becomes a string (empty when missing)."""
    cleaned = []
    for entry in entries:
        if isinstance(entry, dict):
            cleaned.append({field: entry.get(field) if isinstance(entry.get(field), str) else "" for field in FIELDS})
    return cleaned


def remove_repeats(entries):
    """Drop an entry whose concept and label repeat an earlier entry. Returns the entries and the number removed."""
    seen = set()
    kept = []
    for entry in entries:
        key = (normalize(entry.get("concept")), entry.get("label"))
        if key not in seen:
            seen.add(key)
            kept.append(entry)
    return kept, len(entries) - len(kept)


def quotes_found(entry, visit1_text, visit2_text):
    """True when each non-empty quote of the entry occurs in its note (compared after normalize)."""
    quote1 = normalize(entry.get("visit1_quote"))
    quote2 = normalize(entry.get("visit2_quote"))
    if quote1 and quote1 not in normalize(visit1_text):
        return False
    if quote2 and quote2 not in normalize(visit2_text):
        return False
    return True


def keep_found_quotes(entries, visit1_text, visit2_text):
    """The entries whose quotes occur in the notes, and the number of entries removed."""
    kept = [entry for entry in entries if quotes_found(entry, visit1_text, visit2_text)]
    return kept, len(entries) - len(kept)


def reading_order(entries, visit1_text, visit2_text):
    """Entries in the reading order of the notes.

    First the entries with a visit-1 quote, by the place of that quote in the visit-1 note; then the entries with only
    a visit-2 quote, by its place in the visit-2 note; entries whose quotes are not found keep their order at the end.
    """
    text1 = normalize(visit1_text)
    text2 = normalize(visit2_text)
    keys = []
    for position, entry in enumerate(entries):
        quote1 = normalize(entry.get("visit1_quote"))
        quote2 = normalize(entry.get("visit2_quote"))
        place1 = text1.find(quote1) if quote1 else -1
        place2 = text2.find(quote2) if quote2 else -1
        if place1 >= 0:
            keys.append((0, place1, position))
        elif place2 >= 0:
            keys.append((1, place2, position))
        else:
            keys.append((2, 0, position))
    return [entries[key[2]] for key in sorted(keys)]


def to_json(entries):
    """The answer format of the model: one entry per line, fields in a fixed order."""
    if not entries:
        return '{"changes": []}'
    lines = [json.dumps({field: entry.get(field, "") for field in FIELDS}, ensure_ascii=False, separators=(",", ":"))
             for entry in entries]
    return '{"changes": [\n' + ",\n".join(lines) + "\n]}"


def json_schema(with_summary=False):
    """The JSON schema that the decoder enforces; with_summary adds the summary of the list-and-summary prompt."""
    quote = {"type": "string", "maxLength": MAX_QUOTE_CHARACTERS}
    entry = {
        "type": "object",
        "properties": {"concept": {"type": "string"}, "label": {"type": "string", "enum": list(LABELS)},
                       "visit1_quote": quote, "visit2_quote": quote},
        "required": list(FIELDS),
        "additionalProperties": False,
    }
    properties = {"changes": {"type": "array", "maxItems": MAX_ENTRIES, "items": entry}}
    required = ["changes"]
    if with_summary:
        properties["summary"] = {"type": "string"}
        required.append("summary")
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
