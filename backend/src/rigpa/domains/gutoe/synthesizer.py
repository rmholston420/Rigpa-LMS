"""domains/gutoe/synthesizer.py — Cross-domain synthesis logic."""
from __future__ import annotations

import logging
from typing import Any

from rigpa.core.llm import get_llm_client

logger = logging.getLogger(__name__)


class CrossDomainSynthesizer:
    """Synthesises insights across physics, biology, consciousness, and emergence."""

    STAGE_PROMPTS: dict[str, str] = {
        "physics": (
            "Analyse the following question through the lens of physics and information theory:\n"
            "{question}\n\nProvide key physical principles, constraints, and implications."
        ),
        "biology": (
            "Building on the physics analysis, examine the biological dimensions of:\n"
            "{question}\n\nPrevious analysis:\n{prev}\n\n"
            "Focus on evolutionary, thermodynamic, and systems biology perspectives."
        ),
        "consciousness": (
            "Integrate physics and biology insights to explore the consciousness dimensions of:\n"
            "{question}\n\nPrevious synthesis:\n{prev}\n\n"
            "Apply IIT, global workspace theory, and phenomenological frameworks."
        ),
        "emergence": (
            "Produce a final cross-domain synthesis addressing emergence for:\n"
            "{question}\n\nAll prior stages:\n{prev}\n\n"
            "Identify emergent properties, self-organisation principles, and unified theory implications."
        ),
    }

    async def run_stage(
        self,
        stage: str,
        question: str,
        previous_stages: dict[str, str],
    ) -> str:
        llm = get_llm_client()
        prev_text = "\n\n".join(
            f"=== {s.upper()} ===\n{v}" for s, v in previous_stages.items()
        )
        template = self.STAGE_PROMPTS.get(stage, "Analyse: {question}\n{prev}")
        prompt = template.format(question=question, prev=prev_text)
        try:
            return await llm.generate(prompt)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Synthesizer stage '%s' failed: %s", stage, exc)
            return f"[synthesis unavailable: {exc}]"

    async def synthesize_all(
        self,
        question: str,
        stages: list[str],
    ) -> dict[str, Any]:
        results: dict[str, str] = {}
        for stage in stages:
            results[stage] = await self.run_stage(stage, question, results)
        return {
            "question": question,
            "stages": results,
            "unified_synthesis": results.get("emergence", results.get(list(results.keys())[-1], "")),
        }
