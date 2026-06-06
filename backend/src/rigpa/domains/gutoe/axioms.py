"""domains/gutoe/axioms.py — Foundational, immutable GUTOE axiom set."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Axiom:
    id: str
    statement: str
    domain: str
    is_immutable: bool = True


AXIOMS: list[Axiom] = [
    Axiom("A1",  "Information is the fundamental substrate of reality.", "physics"),
    Axiom("A2",  "Entropy drives irreversible processes in closed systems.", "physics"),
    Axiom("A3",  "Causality is preserved across all observational frames.", "physics"),
    Axiom("A4",  "Life emerges from recursive self-replicating information patterns.", "biology"),
    Axiom("A5",  "Evolution operates through variation, selection, and inheritance.", "biology"),
    Axiom("A6",  "Consciousness requires integrated information processing (IIT basis).", "consciousness"),
    Axiom("A7",  "Subjective experience cannot be fully reduced to objective description.", "consciousness"),
    Axiom("A8",  "Complex systems exhibit emergent properties irreducible to constituents.", "emergence"),
    Axiom("A9",  "Self-organisation arises at critical points far from thermodynamic equilibrium.", "emergence"),
    Axiom("A10", "All domains are unified through information-theoretic constraints.", "meta"),
]

AXIOM_MAP: dict[str, Axiom] = {a.id: a for a in AXIOMS}


def get_axioms_for_domain(domain: str) -> list[Axiom]:
    return [a for a in AXIOMS if a.domain == domain or a.domain == "meta"]
