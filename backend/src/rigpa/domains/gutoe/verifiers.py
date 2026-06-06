"""GUTOE Verifiers — migrated from v2 gutoe_verifier.py.

Verifiers validate the synthesized output before it is committed.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Coroutine, List

logger = logging.getLogger(__name__)

VerifierFn = Callable[[Any], Coroutine[Any, Any, bool]]

_VERIFIERS: List[VerifierFn] = []


def register_verifier(fn: VerifierFn) -> VerifierFn:
    """Decorator to add a verifier to the chain."""
    _VERIFIERS.append(fn)
    logger.debug("Registered verifier: %s", fn.__qualname__)
    return fn


async def verify(ctx: Any) -> bool:
    """Run all registered verifiers. Returns True only if all pass."""
    if not _VERIFIERS:
        logger.debug("No verifiers registered — output accepted by default.")
        return True

    for verifier in _VERIFIERS:
        passed = await verifier(ctx)
        if not passed:
            logger.warning("Verifier %s rejected output for run %s", verifier.__qualname__, ctx.run_id)
            return False
    return True
