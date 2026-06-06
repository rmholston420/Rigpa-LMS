"""GUTOE Axiom sets — migrated from v2 gutoe_axioms.py.

Axioms are named constraint/rule sets applied before pipeline processing.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# Registry of axiom sets: name -> list of rule callables
_AXIOM_REGISTRY: dict[str, list] = {
    "default": [],
    "strict": [],
    "permissive": [],
}


def register_axiom_set(name: str, rules: list) -> None:
    """Register a named axiom set. Rules are callables accepting data dict."""
    _AXIOM_REGISTRY[name] = rules
    logger.debug("Registered axiom set: %s (%d rules)", name, len(rules))


async def apply_axiom_set(
    name: str, data: dict[str, Any]
) -> dict[str, Any]:
    """Apply the named axiom set to *data*, returning transformed data."""
    rules = _AXIOM_REGISTRY.get(name)
    if rules is None:
        raise ValueError(f"Unknown axiom set: '{name}'. Registered: {list(_AXIOM_REGISTRY)}")

    result = dict(data)
    for rule in rules:
        if callable(rule):
            import asyncio
            if asyncio.iscoroutinefunction(rule):
                result = await rule(result)
            else:
                result = rule(result)
    logger.debug("Applied axiom set '%s' to data (%d keys)", name, len(result))
    return result


def list_axiom_sets() -> list[str]:
    """Return names of all registered axiom sets."""
    return list(_AXIOM_REGISTRY.keys())
