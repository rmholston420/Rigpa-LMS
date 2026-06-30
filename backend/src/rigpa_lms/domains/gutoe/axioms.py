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
    is_immutable: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Public registry — canonical name
# ---------------------------------------------------------------------------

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
    "information": Axiom(
        id="information",
        name="Principle of Information",
        statement="Information is the fundamental substrate of reality.",
        domain="physics",
        weight=0.75,
    ),
}

# Flat list alias — tests reference AXIOMS directly
AXIOMS: list[Axiom] = list(AXIOM_REGISTRY.values())

# Private alias for legacy internal inspection
_AXIOM_REGISTRY = AXIOM_REGISTRY


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------

def get_axiom(axiom_id: str) -> Axiom:
    """Return the axiom registered under *axiom_id*.

    Raises:
        KeyError: If *axiom_id* is not in the registry.
    """
    if axiom_id not in AXIOM_REGISTRY:
        raise KeyError(f"Unknown axiom: {axiom_id!r}")
    return AXIOM_REGISTRY[axiom_id]


def list_axioms() -> list[Axiom]:
    """Return all registered axioms as a list."""
    return list(AXIOM_REGISTRY.values())


def get_axioms_for_domain(domain: str) -> list[Axiom]:
    """Return all axioms matching *domain* plus all universal/meta axioms."""
    return [
        a for a in AXIOM_REGISTRY.values()
        if a.domain in (domain, "meta", "universal")
    ]


def register_axiom_set(
    axioms: dict[str, Axiom],
    *,
    overwrite: bool = False,
) -> None:
    """Register a set of axioms into the global registry."""
    conflicts = set(axioms) & set(AXIOM_REGISTRY)
    if conflicts and not overwrite:
        raise ValueError(
            f"Axiom IDs already registered (use overwrite=True to replace): "
            f"{sorted(conflicts)}"
        )
    AXIOM_REGISTRY.update(axioms)
    # Keep flat list in sync
    AXIOMS.clear()
    AXIOMS.extend(AXIOM_REGISTRY.values())


def unregister_axiom(axiom_id: str) -> Axiom:
    """Remove and return an axiom from the registry."""
    if axiom_id not in AXIOM_REGISTRY:
        raise KeyError(f"Cannot unregister unknown axiom: {axiom_id!r}")
    axiom = AXIOM_REGISTRY.pop(axiom_id)
    AXIOMS.clear()
    AXIOMS.extend(AXIOM_REGISTRY.values())
    return axiom


__all__ = [
    "Axiom",
    "AXIOMS",
    "AXIOM_REGISTRY",
    "_AXIOM_REGISTRY",
    "get_axiom",
    "get_axioms_for_domain",
    "list_axioms",
    "register_axiom_set",
    "unregister_axiom",
]
