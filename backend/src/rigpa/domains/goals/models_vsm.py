"""
rigpa.domains.goals.models_vsm — VSM data models.

Ports VSMState, VSMLevel, EvidenceLedger from the legacy Forge-precursor source tree.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import IntEnum
from typing import Any, Dict, List, Optional


class VSMLevel(IntEnum):
    """Beer's Viable System Model levels 1–5."""
    OPERATIONS = 1
    COORDINATION = 2
    CONTROL = 3
    INTELLIGENCE = 4
    POLICY = 5


@dataclass
class EvidenceEntry:
    source: str
    claim: str
    confidence: float  # 0.0 – 1.0
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class EvidenceLedger:
    entries: List[EvidenceEntry] = field(default_factory=list)

    def add(self, source: str, claim: str, confidence: float, **meta: Any) -> None:
        self.entries.append(
            EvidenceEntry(source=source, claim=claim, confidence=confidence, metadata=meta)
        )

    def high_confidence(self, threshold: float = 0.8) -> List[EvidenceEntry]:
        return [e for e in self.entries if e.confidence >= threshold]


@dataclass
class VSMState:
    goal_id: str
    current_level: VSMLevel = VSMLevel.OPERATIONS
    ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    amplified: bool = False  # S4 environment signal
    policy_overrides: Dict[str, Any] = field(default_factory=dict)
    history: List[Dict[str, Any]] = field(default_factory=list)

    def transition(self, level: VSMLevel, reason: str = "") -> None:
        self.history.append(
            {
                "from": self.current_level,
                "to": level,
                "reason": reason,
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )
        self.current_level = level
