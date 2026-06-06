"""GUTOE Pipeline — migrated from v2 gutoe_pipeline.py.

A pipeline is an ordered sequence of async stages applied to a GutoeContext.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Coroutine, List

logger = logging.getLogger(__name__)

PipelineStage = Callable[[Any], Coroutine[Any, Any, dict[str, Any]]]

_STAGES: List[PipelineStage] = []


def register_stage(stage: PipelineStage) -> PipelineStage:
    """Decorator / function to register a pipeline stage."""
    _STAGES.append(stage)
    logger.debug("Registered pipeline stage: %s", getattr(stage, '__name__', repr(stage)))
    return stage


async def run_pipeline(ctx: Any) -> dict[str, Any]:
    """Execute all registered pipeline stages sequentially.

    Each stage receives the context and returns updated intermediate data.
    """
    data = dict(ctx.intermediate)
    for stage in _STAGES:
        logger.debug("Running stage: %s", getattr(stage, '__name__', repr(stage)))
        data = await stage(ctx)
    return data


def get_stages() -> list[str]:
    """Return names of all registered stages (for introspection)."""
    return [getattr(s, '__name__', repr(s)) for s in _STAGES]
