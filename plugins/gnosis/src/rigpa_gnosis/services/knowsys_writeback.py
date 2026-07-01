"""Knowsys MCP write-back client (Slice 4.10).

Posts a formatted research note to the Knowsys MCP ``/notes`` endpoint
after DELIVER assembles a :class:`~rigpa_gnosis.pipeline.schemas.\
ResearchReport`. Per spec ``phase-04-gnosis-plugin.md`` \u00a74.H "risk"
note, the write-back is **non-fatal**: any transport failure, timeout,
or 5xx response must be logged as ``knowsys_writeback_failed=True`` and
the client returns ``None`` so the pipeline continues with
``knowsys_note_id=None``.

The 4xx cases are treated the same way in Slice 4.10 (return ``None``,
log the failure) rather than raising — the spec is explicit that
DELIVER must not surface Knowsys errors to the HTTP caller. A future
slice may distinguish 4xx (client-side contract bug, worth escalating)
from 5xx (transient), but the Slice 4.10 acceptance criteria only
require the 200/503 branches.

Design notes:

* **Owned :class:`httpx.AsyncClient`** — the writeback client
  constructs and closes its own client per call rather than sharing
  a pooled kernel client. DELIVER runs once per research thread, so
  the amortised cost of a TCP handshake is negligible relative to
  the LLM cost that already ran upstream. Owning the client means
  the writeback path has no external shutdown dependency, which
  matches the "non-fatal, isolated" spec constraint.
* **Body shape** \u2014 the endpoint contract is `POST
  http://localhost:8011/notes` with a JSON body carrying the report
  title, the executive summary, an inline-cited markdown body
  (``[Source](url)`` per spec \u00a74.H), and the ``thread_id``. The
  Knowsys plugin owns the response schema (a ``{"note_id": <uuid>}``
  envelope); Slice 4.10 accepts either ``note_id`` or ``id`` as the
  key for forward-compatibility with the eventual Knowsys router.
* **MCP token minting** \u2014 the spec references "same token-minting
  pattern as SEARCH". SEARCH does not yet mint tokens either (Slice
  4.M / Phase 1 MCP core), so Slice 4.10 skips authorisation
  headers. When the governance token issuer lands, this client will
  gain an ``Authorization: Bearer <token>`` header without any other
  code change.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:  # pragma: no cover \u2014 type hints only
    from rigpa_gnosis.pipeline.schemas import ResearchReport

__all__ = [
    "KnowsysWritebackClient",
    "format_note_body",
]

log = logging.getLogger(__name__)


def format_note_body(report: "ResearchReport") -> str:
    """Render the report body as markdown with inline `[Source](url)` citations.

    Spec \u00a74.H mandates ``[Source](url)`` inline citations. Slice 4.10
    produces a minimal but valid rendering: title heading,
    ``## Executive Summary`` block, one ``## <heading>`` block per
    section with the section prose followed by a per-claim citation
    list. The rendering is deterministic so tests can assert on
    substrings without race conditions.
    """
    lines: list[str] = [f"# {report.title}", ""]

    if report.executive_summary:
        lines.append("## Executive Summary")
        lines.append("")
        lines.append(report.executive_summary)
        lines.append("")

    for section in report.sections:
        lines.append(f"## {section.heading}")
        lines.append("")
        if section.prose:
            lines.append(section.prose)
            lines.append("")
        for claim in section.claims:
            url = getattr(claim.provenance, "source_url", None)
            if url is None:
                continue
            lines.append(f"- {claim.text} [Source]({url})")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


class KnowsysWritebackClient:
    """Non-fatal Knowsys MCP note write-back client.

    Slice 4.10 constructs one client per DELIVER invocation. The client
    owns its :class:`httpx.AsyncClient` so callers do not need to
    manage lifecycle. Use as an async context manager for explicit
    close, or call :meth:`post_note` directly \u2014 the method creates
    and tears down its client per call.
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        timeout_seconds: float,
    ) -> None:
        self._endpoint_url = endpoint_url
        self._timeout_seconds = timeout_seconds

    async def post_note(
        self,
        *,
        report: "ResearchReport",
    ) -> str | None:
        """Post the report to Knowsys; return ``note_id`` or ``None``.

        Non-fatal: any :class:`httpx.HTTPError` subclass, non-2xx
        response, or malformed response body is logged and returns
        ``None``. Callers set ``ResearchReport.knowsys_note_id`` to
        the returned value directly.
        """
        body = {
            "thread_id": report.thread_id,
            "title": report.title,
            "content": format_note_body(report),
            "summary": report.executive_summary,
        }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds,
            ) as client:
                response = await client.post(self._endpoint_url, json=body)
        except httpx.HTTPError as exc:
            log.warning(
                "gnosis.deliver.knowsys_writeback_failed",
                extra={
                    "thread_id": report.thread_id,
                    "endpoint_url": self._endpoint_url,
                    "error_class": type(exc).__name__,
                    "knowsys_writeback_failed": True,
                },
            )
            return None

        if response.status_code >= 500:
            log.warning(
                "gnosis.deliver.knowsys_writeback_failed",
                extra={
                    "thread_id": report.thread_id,
                    "endpoint_url": self._endpoint_url,
                    "status_code": response.status_code,
                    "knowsys_writeback_failed": True,
                },
            )
            return None

        if response.status_code >= 400:
            # 4xx is also non-fatal in Slice 4.10 per spec \u00a74.H "risk"
            # note; log at warning level with the client-error tag so
            # ops can distinguish transient (5xx) from contract-bug
            # (4xx) failures at the log-aggregator layer.
            log.warning(
                "gnosis.deliver.knowsys_writeback_client_error",
                extra={
                    "thread_id": report.thread_id,
                    "endpoint_url": self._endpoint_url,
                    "status_code": response.status_code,
                    "knowsys_writeback_failed": True,
                },
            )
            return None

        try:
            payload = response.json()
        except ValueError:
            log.warning(
                "gnosis.deliver.knowsys_writeback_bad_json",
                extra={
                    "thread_id": report.thread_id,
                    "endpoint_url": self._endpoint_url,
                    "knowsys_writeback_failed": True,
                },
            )
            return None

        # Accept either ``note_id`` (Knowsys spec) or ``id`` (common
        # REST default) for forward-compatibility with the Knowsys
        # router that Phase 2 has not yet published.
        note_id = payload.get("note_id") or payload.get("id")
        if not isinstance(note_id, str) or not note_id:
            log.warning(
                "gnosis.deliver.knowsys_writeback_missing_note_id",
                extra={
                    "thread_id": report.thread_id,
                    "endpoint_url": self._endpoint_url,
                    "response_keys": list(payload.keys()) if isinstance(payload, dict) else None,
                    "knowsys_writeback_failed": True,
                },
            )
            return None

        log.info(
            "gnosis.deliver.knowsys_writeback_ok",
            extra={
                "thread_id": report.thread_id,
                "note_id": note_id,
            },
        )
        return note_id
