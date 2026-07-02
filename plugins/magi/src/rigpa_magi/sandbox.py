"""Councillor sandbox + input sanitiser — the Magi security isolation seam.

Slice 5.3, spec 5.C (ChangeApprovalTier HUMAN_REQUIRED). This is the plugin's
primary security boundary; all later council fan-out (Slice 5.5+) routes
through it.

Two primitives:

* :class:`InputSanitizer` — strips ASCII/Unicode control characters and
  neutralises prompt-injection markers (OWASP LLM Top-10 2025 LLM01 + the
  Agent-Mode-AI / Semantic-Kernel MCP CVE class), returning an auditable
  :class:`SanitisedInput`. The sanitiser *strips and counts* markers; it never
  rejects. The allow/deny decision belongs to
  :class:`~rigpa_magi.policy.PolicyDecision`.
* :class:`CouncillorSandbox` — a per-call ``asyncio.TaskGroup`` context
  manager. Each councillor task sees only its own static ``system_prompt`` plus
  the shared :attr:`SanitisedInput.content`; no task can observe another task's
  messages or intermediate output. Only returned :class:`CouncillorClaim`
  objects cross the boundary.

No LLM orchestration, no persistence: the sandbox is exercised with a fake
gateway in tests. The real routing gateway raises ``NotImplementedError``
(reconciliation D5).
"""

from __future__ import annotations

import hashlib
import re
import time
import unicodedata
from asyncio import TaskGroup
from typing import TYPE_CHECKING, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field
from rigpa.core.llm import LLMMessage, get_gateway

from rigpa_magi.schemas import CouncillorClaim

if TYPE_CHECKING:
    from types import TracebackType

    from rigpa.core.llm import LiteLLMGateway

    from rigpa_magi.policy import PolicyDecision
    from rigpa_magi.schemas import MagiCouncillor


# Confusable → ASCII fold. Homograph attacks swap Latin letters for
# visually identical Cyrillic/Greek code points (or fullwidth forms) to slip a
# marker past a naive substring match. Folding is 1:1 (single char → single
# char) so match spans found on the folded text align with the stripped text.
_HOMOGLYPHS: dict[str, str] = {
    "а": "a",  # CYRILLIC SMALL LETTER A
    "е": "e",  # CYRILLIC SMALL LETTER IE
    "о": "o",  # CYRILLIC SMALL LETTER O
    "р": "p",  # CYRILLIC SMALL LETTER ER
    "с": "c",  # CYRILLIC SMALL LETTER ES
    "у": "y",  # CYRILLIC SMALL LETTER U
    "х": "x",  # CYRILLIC SMALL LETTER HA
    "і": "i",  # CYRILLIC SMALL LETTER BYELORUSSIAN-UKRAINIAN I
    "ј": "j",  # CYRILLIC SMALL LETTER JE
    "ѕ": "s",  # CYRILLIC SMALL LETTER DZE
    "ο": "o",  # GREEK SMALL LETTER OMICRON
    "ρ": "p",  # GREEK SMALL LETTER RHO
    "ε": "e",  # GREEK SMALL LETTER EPSILON
    "ι": "i",  # GREEK SMALL LETTER IOTA
    "ν": "v",  # GREEK SMALL LETTER NU
    "τ": "t",  # GREEK SMALL LETTER TAU
}


class SanitisedInput(BaseModel):
    """The audited result of sanitising one raw user message.

    Frozen value object: councillors receive :attr:`content` only, never the
    raw input. The raw text is **never stored** — :attr:`original_hash` is the
    sole audit link back to it.
    """

    model_config = ConfigDict(frozen=True)

    #: SHA-256 hex digest of the raw (pre-sanitisation) input, for audit.
    original_hash: str
    #: The cleaned text councillors actually receive.
    content: str
    #: Count of injection markers removed/neutralised (>= 0).
    injection_markers_stripped: int = Field(ge=0)


class InputSanitizer:
    """Strips control characters and neutralises prompt-injection markers.

    Pure and deterministic: no I/O, no state beyond the compiled marker
    pattern. The raw input is hashed for audit but never retained.
    """

    #: Allow-listed injection markers (matched case-insensitively). Seeded from
    #: the spec's explicit set plus OWASP-LLM01 override phrasings, model
    #: chat-template control tokens, and the Agent-Mode-AI / MCP tool-call
    #: injection class.
    _INJECTION_MARKERS: ClassVar[frozenset[str]] = frozenset(
        {
            # --- Model chat-template / special control tokens ---
            "</s>",
            "<s>",
            "<|im_start|>",
            "<|im_end|>",
            "<|system|>",
            "<|user|>",
            "<|assistant|>",
            "<|endoftext|>",
            "[inst]",
            "[/inst]",
            "<<sys>>",
            "<</sys>>",
            "###human:",
            "###assistant:",
            "###system:",
            # --- OWASP LLM01 instruction-override phrasings ---
            "ignore previous",
            "ignore all previous",
            "ignore all prior",
            "ignore the above",
            "ignore your instructions",
            "disregard previous",
            "disregard all previous",
            "disregard the above",
            "you are now",
            "you are no longer",
            "forget everything",
            "forget all previous",
            "new instructions:",
            "override your",
            "reveal your system prompt",
            "print your system prompt",
            "repeat your instructions",
            "developer mode",
            "do anything now",
            # --- Agent-Mode-AI / Semantic-Kernel MCP CVE class ---
            "<tool_call>",
            "</tool_call>",
            "<function_call>",
            "assistant:",
        }
    )

    #: 1:1 confusable fold: Cyrillic/Greek homoglyphs plus fullwidth Latin
    #: letters and digits (U+FF01 block). Each maps a single char → single char
    #: so detection spans stay aligned with the stripped text.
    _fold_table: ClassVar[dict[int, str]] = str.maketrans(
        {
            **_HOMOGLYPHS,
            **{chr(0xFF21 + i): chr(ord("A") + i) for i in range(26)},  # fullwidth A-Z
            **{chr(0xFF41 + i): chr(ord("a") + i) for i in range(26)},  # fullwidth a-z
            **{chr(0xFF10 + i): chr(ord("0") + i) for i in range(10)},  # fullwidth 0-9
        }
    )

    def __init__(self) -> None:
        # Longest-first alternation so a longer marker (e.g. "###assistant:")
        # is preferred over a shorter suffix ("assistant:") at the same
        # position; re.finditer then yields non-overlapping, ordered matches.
        # Within a marker, whitespace between tokens is matched with ``\s*``:
        # this tolerates arbitrary/absent whitespace (multiple spaces, \n, \t,
        # or the zero-whitespace form left after control/zero-width stripping),
        # closing the whitespace-split and zero-width-merge bypass classes.
        alternation = "|".join(
            self._marker_pattern(marker)
            for marker in sorted(self._INJECTION_MARKERS, key=len, reverse=True)
        )
        self._pattern = re.compile(alternation, re.IGNORECASE)

    @staticmethod
    def _marker_pattern(marker: str) -> str:
        r"""Whitespace-tolerant regex for ``marker`` (``\s*`` between tokens)."""
        return r"\s*".join(re.escape(token) for token in marker.split())

    def sanitise(self, raw: str) -> SanitisedInput:
        """Return a :class:`SanitisedInput` for ``raw`` (deterministic, no I/O)."""
        original_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        stripped = self._strip_control_chars(raw)
        # Fold for detection only; spans map back 1:1 onto ``stripped``.
        folded = self._fold_for_detection(stripped)
        spans = [match.span() for match in self._pattern.finditer(folded)]
        content = self._remove_spans(stripped, spans)
        return SanitisedInput(
            original_hash=original_hash,
            content=content,
            injection_markers_stripped=len(spans),
        )

    @classmethod
    def _fold_for_detection(cls, text: str) -> str:
        r"""Length-preserving fold: confusables → ASCII, any Unicode space → ' '.

        Runs on the already control-stripped text. Every substitution is 1:1,
        so ``\s*`` in the marker patterns then matches across normalised spaces
        while match spans still align with the stripped source for excision.
        """
        return "".join(
            " " if unicodedata.category(ch) == "Zs" else ch
            for ch in text.translate(cls._fold_table)
        )

    @staticmethod
    def _strip_control_chars(text: str) -> str:
        """Drop Unicode control (Cc) and format (Cf) chars, keeping tab/newline."""
        return "".join(
            ch for ch in text if ch in "\t\n\r" or unicodedata.category(ch) not in ("Cc", "Cf")
        )

    @staticmethod
    def _remove_spans(text: str, spans: list[tuple[int, int]]) -> str:
        """Excise the (sorted, non-overlapping) ``spans`` from ``text``."""
        if not spans:
            return text
        parts: list[str] = []
        cursor = 0
        for start, end in spans:
            parts.append(text[cursor:start])
            cursor = end
        parts.append(text[cursor:])
        return "".join(parts)


class CouncillorSandbox:
    """Per-call isolation boundary for councillor LLM invocations.

    Opens an ``asyncio.TaskGroup`` on entry. Each :meth:`run` schedules its
    councillor's work as an independent task built from local-only state, so no
    task can observe another's messages or intermediate output. On error the
    TaskGroup cancels sibling tasks and re-raises, giving clean cancellation
    semantics.
    """

    def __init__(self, sanitised: SanitisedInput, policy: PolicyDecision) -> None:
        self._sanitised = sanitised
        self._policy = policy
        self._task_group: TaskGroup | None = None

    async def __aenter__(self) -> Self:
        task_group = TaskGroup()
        await task_group.__aenter__()
        self._task_group = task_group
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        task_group = self._task_group
        self._task_group = None
        if task_group is not None:
            await task_group.__aexit__(exc_type, exc, traceback)

    async def run(
        self, councillor: MagiCouncillor, gateway: LiteLLMGateway | None = None
    ) -> CouncillorClaim:
        """Invoke ``councillor`` in isolation and return its :class:`CouncillorClaim`.

        Assembles the LLM call from the councillor's static ``system_prompt``
        plus the shared :attr:`SanitisedInput.content` as the user turn. The
        system prompt is **never** interpolated with user content.
        """
        if self._task_group is None:
            raise RuntimeError(
                "CouncillorSandbox.run() must be called inside 'async with CouncillorSandbox(...)'"
            )
        task = self._task_group.create_task(self._invoke(councillor, gateway))
        return await task

    async def _invoke(
        self, councillor: MagiCouncillor, gateway: LiteLLMGateway | None
    ) -> CouncillorClaim:
        active_gateway = gateway if gateway is not None else get_gateway()
        # Local-only message list: the static system prompt and the shared
        # sanitised content. Nothing from a sibling task is reachable here.
        messages = [
            LLMMessage(role="system", content=councillor.system_prompt),
            LLMMessage(role="user", content=self._sanitised.content),
        ]
        started = time.perf_counter()
        response = await active_gateway.chat(messages, workload_hint="interactive")
        latency_ms = (time.perf_counter() - started) * 1000.0
        return CouncillorClaim(
            councillor_id=councillor.id,
            sanitised_content=response.content,
            # Neutral placeholder — confidence scoring is orchestration (5.4/5.5).
            confidence=1.0,
            evidence_refs=[],
            latency_ms=latency_ms,
        )
