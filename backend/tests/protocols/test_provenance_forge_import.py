"""Slice 4.J spec §4.J.verification #2 — Forge import path contract.

Phase 6 Forge (the merge-gate license detector, ADR-033) imports
``ProvenanceRecord`` and ``license_detect`` directly from
``rigpa.protocols.provenance`` — the kernel protocols layer. This test
simulates that import pattern and asserts:

1. ``from rigpa.protocols.provenance import ProvenanceRecord, license_detect``
   succeeds.
2. Neither symbol pulls ``rigpa_gnosis`` into ``sys.modules`` as a side
   effect. If a future refactor ever leaked a plugin import into the
   protocols module, Phase 6 Forge (which explicitly must not depend on
   Gnosis per ADR-007) would silently pick up the dependency; this
   assertion catches it at kernel-load time.

The test is intentionally minimal — it exercises the import graph, not
the runtime behaviour. Runtime behaviour of ``license_detect`` is
covered by ``test_provenance.py``.
"""

from __future__ import annotations

import importlib
import sys


def test_forge_import_pattern_succeeds() -> None:
    """The Forge-shaped import must succeed from a clean import state."""
    # Force a fresh import so the assertion checks the *actual* import
    # side-effects rather than whatever the pytest collector already
    # loaded. We only evict the protocols module; leaving rigpa_gnosis
    # in place (if a previous test imported it) is fine — the assertion
    # below inspects the modules touched by *this* import, not the whole
    # sys.modules snapshot.
    sys.modules.pop("rigpa.protocols.provenance", None)

    module = importlib.import_module("rigpa.protocols.provenance")
    provenance_record = module.ProvenanceRecord
    license_detect = module.license_detect

    # The symbols must be usable directly (Forge's callsite pattern).
    assert provenance_record.__name__ == "ProvenanceRecord"
    assert callable(license_detect)
    assert license_detect("https://arxiv.org/abs/1234.5678", "") == "CC BY 4.0"


def test_protocols_module_does_not_import_rigpa_gnosis() -> None:
    """Reloading ``rigpa.protocols.provenance`` must not touch ``rigpa_gnosis``.

    The module lives in the kernel-protocols layer specifically so it
    can be imported without dragging plugin code into the process. This
    is the invariant Phase 6 Forge depends on (ADR-007).
    """
    # Wipe both modules so the reload measures the true import graph.
    sys.modules.pop("rigpa.protocols.provenance", None)
    sys.modules.pop("rigpa_gnosis", None)

    # Snapshot which rigpa_gnosis-related modules exist *before* the
    # protocols import — anything already loaded by an earlier test
    # fixture is not a fault of the protocols module itself.
    pre_gnosis_modules = {name for name in sys.modules if name.startswith("rigpa_gnosis")}

    importlib.import_module("rigpa.protocols.provenance")

    post_gnosis_modules = {name for name in sys.modules if name.startswith("rigpa_gnosis")}

    leaked = post_gnosis_modules - pre_gnosis_modules
    assert leaked == set(), (
        "rigpa.protocols.provenance leaked rigpa_gnosis modules into sys.modules: "
        f"{sorted(leaked)}. The protocols layer must not depend on any plugin."
    )
