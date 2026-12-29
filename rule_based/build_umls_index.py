"""A small UMLS index for identity across names: the concepts of each name, and the trade-name links.

The index is restricted to the names that the rule-based system found, so it stays small. It needs MRCONSO.RRF and
MRREL.RRF of a UMLS release, which require a UMLS license.

Usage: python build_umls_index.py MRCONSO.RRF MRREL.RRF NAMES.txt OUT.json   (NAMES.txt: one name per line)
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from identity import normalize


def build_index(mrconso, mrrel, names):
    vocabulary = {normalize(name) for name in names if normalize(name) and len(normalize(name)) < 60}
    concepts_of_string = defaultdict(set)
    with open(mrconso, encoding="utf-8", errors="replace") as file:
        for line in file:
            fields = line.split("|")
            if len(fields) < 15 or fields[1] != "ENG":
                continue
            text = normalize(fields[14])
            if text in vocabulary:
                concepts_of_string[text].add(fields[0])
    concepts = {concept for found in concepts_of_string.values() for concept in found}
    links = defaultdict(set)
    with open(mrrel, encoding="utf-8", errors="replace") as file:
        for line in file:
            if "tradename" not in line:
                continue
            fields = line.split("|")
            if len(fields) < 8 or fields[7] not in ("has_tradename", "tradename_of"):
                continue
            first, second = fields[0], fields[4]
            if first in concepts or second in concepts:
                links[first].add(second)
                links[second].add(first)
    return {"str2cui": {k: sorted(v) for k, v in concepts_of_string.items()},
            "bridge": {k: sorted(v) for k, v in links.items()}}


if __name__ == "__main__":
    mrconso, mrrel, names_file, out = sys.argv[1:5]
    names = Path(names_file).read_text().splitlines()
    Path(out).write_text(json.dumps(build_index(mrconso, mrrel, names)))
