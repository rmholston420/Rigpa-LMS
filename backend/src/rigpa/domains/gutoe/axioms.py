"""GUTOE axioms — migrated from v2 gutoe_axioms.py.

Defines the foundational axioms used by the GUTOE engine and verifiers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Axiom:
    id: str
    name: str
    statement: str
    domain: str = "universal"
    weight: float = 1.0
    metadata: dict[str, Any] = field(default_factory=dict)


# Built-in axiom registry
AXIOM_REGISTRY: dict[str, Axiom] = {
    "coherence": Axiom(
        id="coherence",
        name="Principle of Coherence",
        statement="All propositions within a domain must be mutually consistent.",
        domain="logic",
        weight=1.0,
    ),
    "parsimony": Axiom(
        id="parsimony",
        name="Principle of Parsimony",
        statement="Among competing hypotheses, prefer the one with fewest assumptions.",
        domain="epistemology",
        weight=0.9,
    ),
    "emergence": Axiom(
        id="emergence",
        name="Principle of Emergence",
        statement="Complex behaviour arises from simple rules applied recursively.",
        domain="systems",
        weight=0.85,
    ),
    "reflexivity": Axiom(
        id="reflexivity",
        name="Principle of Reflexivity",
        statement="Any complete theory must account for its own genesis.",
        domain="meta",
        weight=0.8,
    ),
}


def get_axiom(axiom_id: str) -> Axiom:
    if axiom_id not in AXIOM_REGISTRY:
        raise KeyError(f"Unknown axiom: {axiom_id!r}")
    return AXIOM_REGISTRY[axiom_id]


def list_axioms() -> list[Axiom]:
    return list(AXIOM_REGISTRY.values())
