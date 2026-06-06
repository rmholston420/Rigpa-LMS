"""GUTOE Synthesizer — migrated from v2 gutoe_synthesizer.py.

Produces final structured output from pipeline intermediate data.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


async def synthesize(ctx: Any) -> dict[str, Any]:
    """Synthesize final output from *ctx.intermediate*.

    Override this function by replacing the module-level `_synthesizer`
    or subclassing GutoeEngine._synthesize.
    """
    return await _default_synthesizer(ctx)


async def _default_synthesizer(ctx: Any) -> dict[str, Any]:
    """Passthrough synthesizer — wraps intermediate in output envelope."""
    return {
        "run_id": str(ctx.run_id),
        "axiom_set": ctx.axiom_set,
        "result": ctx.intermediate,
        "synthesizer": "default",
    }
