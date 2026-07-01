"""Event subscribers owned by the Gnosis plugin.

Slice 4.4 introduces the ``knowsys.note.created`` subscriber (phase-04
§4.D acceptance criterion #3). Additional subscribers land as Phase 4
progresses (Slice 4.5+ will consume ``apex.intention.updated``).
"""

from __future__ import annotations

from rigpa_gnosis.subscribers.knowsys import (
    handle_note_created,
    subscribe_note_created,
)

__all__ = ["handle_note_created", "subscribe_note_created"]
