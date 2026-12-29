"""The longitudinal knowledge graph of one patient: assertions, visit states and changes as nodes and edges."""
from __future__ import annotations

import collections
from dataclasses import dataclass, field, asdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from clinical_extractor import Assertion
from visit_state import VisitState, concept_key

PATIENT = "patient"
VISIT = "visit"
CONCEPT = "concept"
VALUE = "value"

ASSERTED_IN = "asserted_in"
OF_PATIENT = "of_patient"
SAME_AS = "same_as"
CO_SENTENCE = "co_sentence"

BASIS_RULE = "rule"
BASIS_STATED = "stated"
BASIS_INFERRED = "inferred"


@dataclass
class Node:
    id: str
    kind: str
    label: str
    attrs: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Edge:
    src: str
    dst: str
    kind: str
    basis: str
    attrs: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PatientGraph:
    patient_id: str
    nodes: Dict[str, Node] = field(default_factory=dict)
    edges: List[Edge] = field(default_factory=list)

    def add_node(self, node: Node) -> str:
        self.nodes.setdefault(node.id, node)
        return node.id

    def add_edge(self, edge: Edge) -> None:
        self.edges.append(edge)

    def to_dict(self) -> dict:
        return {"patient_id": self.patient_id,
                "nodes": [n.to_dict() for n in self.nodes.values()],
                "edges": [e.to_dict() for e in self.edges]}


def _ident(key: Tuple[str, str]) -> str:
    """The concept-identity half of a node id, from `visit_state.concept_key`."""
    return f"{key[0]}|{key[1]}"


def concept_id(pid: str, vid: str, key: Tuple[str, str]) -> str:
    return f"{pid}:{vid}:concept:{_ident(key)}"


def _value_id(cid: str, qualifier: str) -> str:
    return f"{cid}:value:{qualifier}"


def build_patient_graph(
    patient_id: str,
    visits: Sequence[Tuple[str, str, Dict[Tuple[str, str], VisitState],
                           Sequence[Assertion]]],
    transitions: Optional[Sequence] = None,
    co_sentence: bool = True,
) -> PatientGraph:
    """`visits` is an ordered sequence of (visit_id, visit_date, states, assertions), where `states` is what `visit_state.build_visit_state` returned and `assertions` is the same visit's assertion list.  `transitions` is what `transitions.diff_visits` returned, or None."""
    g = PatientGraph(patient_id)
    g.add_node(Node(id=f"{patient_id}:patient", kind=PATIENT, label="Patient",
                    attrs={"patient_id": patient_id}))

    by_visit_key: Dict[str, Dict[Tuple[str, str], str]] = {}

    for vid, vdate, states, assertions in visits:
        vnode = f"{patient_id}:{vid}"
        g.add_node(Node(id=vnode, kind=VISIT, label=f"{vid} ({vdate})",
                        attrs={"visit_id": vid, "visit_date": vdate}))
        g.add_edge(Edge(vnode, f"{patient_id}:patient", OF_PATIENT, BASIS_RULE))

        key_of_cid: Dict[Tuple[str, str], str] = {}
        for key, st in states.items():
            cid = concept_id(patient_id, vid, key)
            key_of_cid[key] = cid
            g.add_node(Node(
                id=cid, kind=CONCEPT, label=st.concept,
                attrs={
                    "cui": st.cui, "join_basis": st.join_basis,
                    "object_type": st.object_type, "experiencer": st.experiencer,
                    "polarity": st.polarity, "temporality": st.temporality,
                    "course": st.course, "state_basis": st.state_basis,
                    "conflicted": st.conflicted, "sections": list(st.sections),
                    "surface_forms": list(st.surface_forms),
                    "n_assertions": len(st.assertion_ids),
                    "visit_id": vid,
                },
            ))
            g.add_edge(Edge(cid, vnode, ASSERTED_IN, BASIS_STATED,
                            {"state_basis": st.state_basis,
                             "sentence": st.sentence,
                             "sections": list(st.sections)}))

            for qual, val in (st.qualifiers or {}).items():
                if val in (None, ""):
                    continue
                vidn = _value_id(cid, qual)
                g.add_node(Node(id=vidn, kind=VALUE, label=str(val),
                                attrs={"qualifier": qual, "value": str(val)}))
                g.add_edge(Edge(cid, vidn, f"has_{qual}", BASIS_STATED,
                                {"visit_id": vid}))

        by_visit_key[vid] = key_of_cid

        for a in assertions:
            key = concept_key(a)
            cid = key_of_cid.get(key)
            if cid is None:
                continue
            g.add_edge(Edge(f"{patient_id}:patient", cid, a.relation, BASIS_STATED,
                            {"assertion_id": a.assertion_id, "doc_id": a.doc_id,
                             "section": a.section, "char_start": a.char_start,
                             "char_end": a.char_end, "sentence": a.sentence,
                             "surface_form": a.surface_form, "source": a.source,
                             "polarity": a.polarity, "experiencer": a.experiencer,
                             "temporality": a.temporality, "visit_id": vid}))

        if co_sentence:
            per_sentence: Dict[str, set] = collections.defaultdict(set)
            for a in assertions:
                key = concept_key(a)
                if a.sentence and key in key_of_cid:
                    per_sentence[a.sentence].add(key_of_cid[key])
            for sent, cids in per_sentence.items():
                ordered = sorted(cids)
                for i, x in enumerate(ordered):
                    for y in ordered[i + 1:]:
                        g.add_edge(Edge(x, y, CO_SENTENCE, BASIS_STATED,
                                        {"sentence": sent, "visit_id": vid}))

    vids = [v[0] for v in visits]
    for prev_vid, curr_vid in zip(vids, vids[1:]):
        prev_keys, curr_keys = by_visit_key[prev_vid], by_visit_key[curr_vid]
        for key in sorted(set(prev_keys) & set(curr_keys)):
            g.add_edge(Edge(prev_keys[key], curr_keys[key], SAME_AS, BASIS_RULE,
                            {"rule": "concept_key", "from_visit": prev_vid,
                             "to_visit": curr_vid}))

    for t in (transitions or []):
        key = _key_from_transition_id(t.transition_id)
        src = by_visit_key.get(t.from_visit, {}).get(key)
        dst = by_visit_key.get(t.to_visit, {}).get(key)
        if src is None and dst is None:
            continue
        g.add_edge(Edge(src or dst, dst or src, t.label, t.basis,
                        {"transition_id": t.transition_id,
                         "evidence_span": t.evidence_span,
                         "from_visit": t.from_visit, "to_visit": t.to_visit,
                         "interval_days": t.interval_days,
                         "copied_forward": t.copied_forward,
                         "conflicted": t.conflicted,
                         "join_basis": t.join_basis,
                         "one_sided": src is None or dst is None}))
    return g


def _key_from_transition_id(transition_id: str) -> Tuple[str, str]:
    """`diff_visits` builds `pid:V1->V2:experiencer:identity`.  maxsplit=3 keeps an identity that itself contains ':' intact."""
    parts = transition_id.split(":", 3)
    return (parts[2], parts[3]) if len(parts) == 4 else ("", "")


def summarise(g: PatientGraph) -> dict:
    kinds = collections.Counter(n.kind for n in g.nodes.values())
    ekinds = collections.Counter(e.kind for e in g.edges)
    concepts = [n for n in g.nodes.values() if n.kind == CONCEPT]
    with_value = {e.src for e in g.edges if e.kind.startswith("has_")}
    linked = {e.src for e in g.edges if e.kind == SAME_AS} | \
             {e.dst for e in g.edges if e.kind == SAME_AS}
    return {
        "nodes": len(g.nodes), "edges": len(g.edges),
        "by_node_kind": dict(kinds), "by_edge_kind": dict(ekinds),
        "concepts_without_qualifier_edge":
            sum(1 for c in concepts if c.id not in with_value),
        "concepts_without_same_as":
            sum(1 for c in concepts if c.id not in linked),
        "string_only_concepts":
            sum(1 for c in concepts if c.attrs.get("join_basis") == "string_only"),
    }
