"""OCR stub (Phase 2 Slice 2.4).

Real OCR (Tesseract / Docling / PaddleOCR) is deferred to a later slice.
For now the stub returns the already-parsed text unchanged so the ingest
job's state machine still transitions through ``OCR`` on every run,
keeping the ``test_ingest_completed_event_published`` test honest.

If a future slice needs OCR:
* Add the OCR engine as an optional dependency.
* Replace :func:`run_ocr` with a call that inspects the MIME type and
  invokes the engine only for image-bearing formats.
* Preserve the return signature so callers do not change.
"""

from __future__ import annotations

import structlog

log = structlog.get_logger(__name__)


def run_ocr(*, extracted_text: str, mime_type: str) -> str:
    """Return the extracted text unchanged, logging the pass-through.

    Args:
        extracted_text: Text already produced by the parser.
        mime_type: MIME type of the original upload; used only for
            structured logging so operators can grep for OCR-relevant
            uploads later.

    Returns:
        The input ``extracted_text`` byte-for-byte.
    """
    log.debug(
        "knowsys_ocr_stub_pass_through",
        mime_type=mime_type,
        text_length=len(extracted_text),
    )
    return extracted_text


__all__ = ["run_ocr"]
