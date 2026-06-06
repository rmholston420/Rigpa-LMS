"""
rigpa.domains.gnosis.pipeline — multi-stage deep research pipeline.

Stages:
  1. Decompose  — LLM breaks question into sub-questions
  2. Search     — SearXNG web search per sub-question
  3. Synthesize — LLM synthesizes results
  4. Verify     — cross-check claims against memory graph
  5. Store      — save verified result to memory domain
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Callable, Dict, List, Optional

import httpx
import structlog

from rigpa.core.config import settings
from rigpa.domains.gnosis.schemas import ResearchJob, ResearchStatus

log = structlog.get_logger(__name__)

# In-process job store (replace with Redis/DB for multi-worker)
_jobs: Dict[str, ResearchJob] = {}


def get_job(job_id: str) -> Optional[ResearchJob]:
    return _jobs.get(job_id)


def _extract_json_array(raw: str) -> list[str]:
    """Extract a JSON array of strings from *raw* (a plain ``str``)."""
    try:
        start = raw.index("[")
        end = raw.rindex("]") + 1
        result = json.loads(raw[start:end])
        if isinstance(result, list):
            return [str(item) for item in result]
    except (ValueError, json.JSONDecodeError):
        pass
    return []


async def _decompose(question: str) -> List[str]:
    from rigpa.core.llm import get_llm_client
    client = get_llm_client()
    prompt = (
        f"Break the following research question into 3-5 focused sub-questions.\n"
        f"Return ONLY a JSON array of strings.\nQuestion: {question}"
    )
    raw: str = await client.generate(prompt=prompt, model=settings.ollama_default_model)
    result = _extract_json_array(raw)
    return result if result else [question]


async def _search_one(sub_q: str) -> List[Dict[str, Any]]:
    searxng_url: str = getattr(settings, "searxng_base_url", "http://127.0.0.1:8888")
    searxng_url = searxng_url.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                f"{searxng_url}/search",
                params={"q": sub_q, "format": "json", "num_results": 3},
            )
            r.raise_for_status()
            data: Any = r.json()
            return data.get("results", [])  # type: ignore[no-any-return]
    except Exception as exc:
        log.warning("gnosis_search_failed", sub_q=sub_q, error=str(exc))
        return []


async def _synthesize(question: str, search_results: List[Dict[str, Any]]) -> str:
    from rigpa.core.llm import get_llm_client
    client = get_llm_client()
    snippets = "\n".join(
        f"- {r.get('title', '')}: {r.get('content', r.get('snippet', ''))[:300]}"
        for r in search_results[:15]
    )
    prompt = (
        f"Given the following research snippets, write a comprehensive synthesis "
        f"answering: {question}\n\nSnippets:\n{snippets}"
    )
    result: str = await client.generate(prompt=prompt, model=settings.ollama_default_model)
    return result


async def _verify(synthesis: str, user_id: str) -> List[str]:
    """Return list of verified claim strings (basic keyword check vs memory)."""
    from rigpa.domains.memory.service import MemoryService
    svc = MemoryService()
    memories = await svc.query_memories(user_id=user_id, query=synthesis[:200], limit=5)
    verified = []
    for m in memories:
        if m.get("content", "") in synthesis:
            verified.append(m["content"])
    return verified


async def run_research_pipeline(
    job_id: str,
    question: str,
    user_id: str,
    store_to_memory: bool = True,
    on_update: Optional[Callable[[ResearchJob], None]] = None,
) -> None:
    job = _jobs[job_id]
    try:
        job.status = ResearchStatus.running

        # Stage 1: Decompose
        sub_questions = await _decompose(question)
        job.sub_questions = sub_questions

        # Stage 2: Search in parallel
        search_results_nested = await asyncio.gather(*[_search_one(q) for q in sub_questions])
        all_results = [r for sub in search_results_nested for r in sub]

        # Stage 3: Synthesize
        synthesis = await _synthesize(question, all_results)
        job.synthesis = synthesis

        # Stage 4: Verify
        verified = await _verify(synthesis, user_id)
        job.verified_claims = verified

        # Stage 5: Store
        if store_to_memory:
            from rigpa.domains.memory.service import MemoryService
            svc = MemoryService()
            await svc.store_memory(
                user_id=user_id,
                content=synthesis,
                metadata={"question": question, "job_id": job_id, "source": "gnosis"},
            )

        job.status = ResearchStatus.completed
        log.info("gnosis_research_complete", job_id=job_id)
    except Exception as exc:
        job.status = ResearchStatus.failed
        job.error = str(exc)
        log.error("gnosis_research_failed", job_id=job_id, error=str(exc))
    finally:
        if on_update:
            on_update(job)
