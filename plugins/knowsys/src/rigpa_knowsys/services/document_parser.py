"""MIME-dispatched document parsing (Phase 2 Slice 2.4).

Extracts UTF-8 text from an uploaded document's raw bytes. Slice 2.4 ships
the text-only fast paths (``text/plain``, ``text/markdown``, ``text/html``,
``text/x-org``); binary formats (``application/pdf``, ``application/epub+zip``)
raise :class:`ParserNotImplementedError` so the ingest service can transition
the job to ``FAILED`` with a clean error message. Real PDF/EPUB parsing
lands in a later slice with PyMuPDF and ebooklib.

The parser deliberately never touches the filesystem — it only sees the
raw bytes and the declared MIME type. This keeps the surface area for
path-traversal findings zero (bandit acceptance per Slice 2.4 §7).
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

# ---------------------------------------------------------------------------
# Public MIME allow-list — matches Slice 2.4 spec line 308.
# ---------------------------------------------------------------------------

ALLOWED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "text/plain",
        "text/markdown",
        "application/pdf",
        "application/epub+zip",
        "text/html",
        "text/x-org",
    }
)

# MIME types the parser can extract text from *today*. The remainder are
# accepted at the gate but fail in the parser with a clear message so the
# ingest job records ``state='FAILED'`` and ``error_detail='parser_not_implemented'``.
_TEXT_LIKE_MIMES: frozenset[str] = frozenset(
    {
        "text/plain",
        "text/markdown",
        "text/x-org",
    }
)
_HTML_MIMES: frozenset[str] = frozenset({"text/html"})
_DEFERRED_MIMES: frozenset[str] = frozenset({"application/pdf", "application/epub+zip"})


class ParserError(Exception):
    """Base class for parser failures."""


class ParserNotImplementedError(ParserError):
    """Raised for MIME types accepted at the gate but not yet parseable.

    Distinct from :class:`NotImplementedError` so callers can catch this
    specifically and translate to ``FAILED`` state without swallowing
    genuine Python bugs.
    """


class UnsupportedMimeError(ParserError):
    """Raised for MIME types outside :data:`ALLOWED_MIME_TYPES`.

    This should be unreachable if the router gate is correctly wired,
    but kept as a defensive check so the parser is safe to call directly.
    """


# ---------------------------------------------------------------------------
# HTML → plain text (stdlib only — no bs4 dependency for a stub)
# ---------------------------------------------------------------------------


class _HTMLTextExtractor(HTMLParser):
    """Collect visible text nodes, drop ``<script>`` / ``<style>`` content.

    Block-level tags (``<p>``, ``<h1>``–``<h6>``, ``<div>``, ``<li>``, ``<br>``,
    etc.) introduce a newline between text chunks so titles derived from the
    first heading do not run into the following paragraph.
    """

    _SKIP_TAGS: frozenset[str] = frozenset({"script", "style"})
    # Any tag that should force a newline between its text and adjacent text.
    _BLOCK_TAGS: frozenset[str] = frozenset(
        {
            "address",
            "article",
            "aside",
            "blockquote",
            "br",
            "div",
            "dd",
            "dl",
            "dt",
            "figcaption",
            "figure",
            "footer",
            "form",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "header",
            "hr",
            "li",
            "main",
            "nav",
            "ol",
            "p",
            "pre",
            "section",
            "table",
            "tr",
            "td",
            "th",
            "tbody",
            "thead",
            "tfoot",
            "ul",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0

    def _emit_boundary(self, tag: str) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        self._emit_boundary(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        self._emit_boundary(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # Void tags like <br/> and <hr/>.
        if tag.lower() not in self._SKIP_TAGS:
            self._emit_boundary(tag)

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(data)

    def text(self) -> str:
        return "".join(self._chunks)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# Title extraction: first non-empty line of markdown body, stripped of
# leading ``#`` sequences. Bounded to avoid runaway titles from pathological
# input; the notes.title column is Text but we still want a sane default.
_MAX_TITLE_LEN = 200
_MD_HEADING = re.compile(r"^#+\s*")


def _derive_title(text: str, fallback: str) -> str:
    """Pick a sensible title from the extracted text, falling back to the filename."""
    for raw in text.splitlines():
        line = _MD_HEADING.sub("", raw).strip()
        if line:
            return line[:_MAX_TITLE_LEN]
    return fallback[:_MAX_TITLE_LEN]


def parse_document(
    *,
    file_bytes: bytes,
    mime_type: str,
    original_filename: str,
) -> tuple[str, str]:
    """Return ``(title, body_text)`` for the uploaded document.

    Args:
        file_bytes: Raw uploaded bytes.
        mime_type: MIME type declared by the upload (already validated by
            the router gate against :data:`ALLOWED_MIME_TYPES`).
        original_filename: Uploader-supplied filename, used only as a
            title fallback when the body has no clear leading line.

    Raises:
        UnsupportedMimeError: ``mime_type`` is not in the allow-list.
            Router gate should have rejected before we get here.
        ParserNotImplementedError: ``mime_type`` is in the allow-list but
            not yet parseable this slice (PDF / EPUB).
        UnicodeDecodeError: Body bytes are not valid UTF-8. Surface as
            ``FAILED`` with the raw error message in ``error_detail``.
    """
    if mime_type not in ALLOWED_MIME_TYPES:
        raise UnsupportedMimeError(f"MIME type not allowed: {mime_type!r}")

    if mime_type in _DEFERRED_MIMES:
        raise ParserNotImplementedError(
            f"Parsing {mime_type!r} is deferred to a later slice "
            "(PyMuPDF / ebooklib not wired yet)."
        )

    # UTF-8 is the only encoding we accept. Most modern uploads are UTF-8;
    # for legacy Latin-1 files the uploader should convert first.
    text = file_bytes.decode("utf-8")

    if mime_type in _HTML_MIMES:
        extractor = _HTMLTextExtractor()
        extractor.feed(text)
        body = extractor.text().strip()
    elif mime_type in _TEXT_LIKE_MIMES:
        body = text
    else:  # pragma: no cover — defensive; MIME set covers every branch above.
        raise UnsupportedMimeError(f"Unhandled MIME branch: {mime_type!r}")

    title = _derive_title(body, fallback=original_filename)
    return title, body


__all__ = [
    "ALLOWED_MIME_TYPES",
    "ParserError",
    "ParserNotImplementedError",
    "UnsupportedMimeError",
    "parse_document",
]
