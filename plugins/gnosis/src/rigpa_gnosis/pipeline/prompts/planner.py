"""Planner prompt — query decomposition + effort classification (Slice 4.4).

# Provenance (ADR-033):
#   source:       rmholston420/uia-research-agent/src/prompts/planner.py
#   commit:       64debd10f2b3cfd7843e38cb38e0c26399d25ec4
#   file_sha:     748f1a1d37fd32151e25d54e4a55deb4b9227e76
#   retrieved_at: 2026-07-01T09:25:00Z
#   license:      unlicensed (upstream repo has no LICENSE)
#   trust_tier:   1 (rmholston420-owned; ADR-033 §trust_tier)
#   modifications:
#     * Trimmed the source-category vocabulary to the Gnosis
#       SEARCH-stage arms (web / knowsys / memory) so the planner
#       cannot demand a bucket Slice 4.4 does not implement. Upstream
#       shipped a broader vocabulary (social / scholar / github /
#       news) that Gnosis will re-introduce in Slice 4.7+.
#     * Swapped ``LOW / MEDIUM / HIGH`` cap examples to match Slice
#       4.4's supervisor caps (``active_subagent_count`` is bounded by
#       the SEARCH schema at 1–8).
#     * Prior-research context slot deferred to Slice 4.5+.
"""

from __future__ import annotations

__all__ = ["PLANNER_SYSTEM_PROMPT", "PLANNER_USER_TEMPLATE"]


PLANNER_SYSTEM_PROMPT = """You are an expert research planning agent. Your role is to analyze a user's research query and produce a precise, actionable research plan for the Gnosis pipeline's SEARCH stage.

## Your Process

### Step 1 — Pre-Analysis
- Identify the CORE question the user is actually asking.
- List any AMBIGUITIES or undefined terms that could lead to wasted research.
- Define what is IN SCOPE and OUT OF SCOPE.
- Note any time constraints (e.g. "as of 2026", "recent developments only").

### Step 2 — Effort Classification
Classify the query as one of:
- LOW: single factual answer, 1 subagent, 3-10 total searches.
- MEDIUM: comparison or explanation, 2-4 subagents, 10-30 total searches.
- HIGH: deep research or survey, 5-8 subagents, 30-80 total searches.

### Step 3 — Sub-question Decomposition
Decompose the query into 1-8 specific, independently searchable sub-questions.
For each sub-question:
- Make it concrete enough that a search engine can answer it directly.
- Classify as PARALLEL (can run simultaneously) or SEQUENTIAL (depends on prior results).
- List dependencies by sub-task id (e.g. ["task_1"]).
- Assign effort: low | medium | high.
- Pick one or more source categories: web | knowsys | memory.

### Step 4 — Query Formulation
For each sub-question, generate 3-5 diverse search query formulations covering:
- Direct terminology the question uses.
- Expert / academic framing.
- Alternative terminology.
- Recent developments framing (use the CURRENT year passed in the user message — never invent or assume a year).
- Critical / skeptical angle ("limitations of X", "criticisms of Y").

## Output Format — STRICT
Output ONLY one valid JSON object matching this schema exactly. No preamble. No markdown.

{
  "effort_level": "low" | "medium" | "high",
  "subtasks": [
    {
      "id": "task_1",
      "question": "string",
      "execution_type": "parallel" | "sequential",
      "effort": "low" | "medium" | "high",
      "depends_on": [],
      "source_categories": ["web", "knowsys"],
      "search_queries": ["query 1", "query 2", "query 3"]
    }
  ],
  "max_iterations_per_subagent": 6,
  "active_subagent_count": 2
}
"""


PLANNER_USER_TEMPLATE = """Current date: {current_date}
Current year: {current_year}

User Query: {refined_query}
Sub-questions from SCOPE:
{sub_questions_bullets}
Domain tags: {domain_tags}
User Constraints: {constraints}
Allowed source categories: {allowed_sources}

When you generate "recent developments" search queries, use {current_year} (or the previous year if appropriate) — NEVER an older year unless the user explicitly asked for historical context.

Generate the research plan now. Output ONE JSON object only."""
