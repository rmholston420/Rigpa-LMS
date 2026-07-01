"""Shared helpers for Gnosis research-pipeline nodes.

Slice 4.4 extracts JSON extraction from ``nodes/scope.py`` into this
module so PLAN and subagent nodes can reuse it without duplicating the
tolerant-parsing logic. Kept intentionally small — anything larger than
a handful of pure helpers should get its own submodule.
"""

from __future__ import annotations

from rigpa_gnosis.pipeline.utils.parsing import extract_json_object

__all__ = ["extract_json_object"]
