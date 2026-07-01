"""Tests for :mod:`rigpa_gnosis.pipeline.utils.parsing` (Slice 4.4).

The extracted helper's behaviour is asserted twice in the repo: once
here (its own home) and once — via an alias import — in
``tests/stages/test_scope.py`` where the Slice-4.3 assertions live.
Both suites must pass on the same behaviour so a future prompt-side
refactor that touches JSON extraction is caught by both callers.
"""

from __future__ import annotations

import json

import pytest

from rigpa_gnosis.pipeline.utils.parsing import extract_json_object


class TestExtractJsonObject:
    def test_pure_json(self) -> None:
        assert extract_json_object('{"a": 1}') == {"a": 1}

    def test_nested_arrays(self) -> None:
        text = 'preamble text {"a": 1, "b": [2, 3]} trailing'
        assert extract_json_object(text) == {"a": 1, "b": [2, 3]}

    def test_markdown_fence(self) -> None:
        text = "```json\n{\"a\": 1}\n```"
        assert extract_json_object(text) == {"a": 1}

    def test_no_object_raises_value_error(self) -> None:
        with pytest.raises(ValueError, match="No JSON object found"):
            extract_json_object("no braces at all here")

    def test_malformed_json_raises_decode_error(self) -> None:
        # The slab looks like a brace pair but is not valid JSON — the
        # helper propagates ``json.JSONDecodeError`` unchanged so the
        # caller can distinguish "no object" from "bad object".
        with pytest.raises(json.JSONDecodeError):
            extract_json_object("{'not json': True}")

    def test_multiline_llm_output(self) -> None:
        """Mirrors the shape LLMs emit when they wrap JSON in prose."""
        text = (
            "Sure! Here is your JSON:\n\n"
            "{\n"
            '  "effort_level": "medium",\n'
            '  "subtasks": [{"id": "task_1", "question": "why"}]\n'
            "}\n\n"
            "Let me know if you need anything else."
        )
        parsed = extract_json_object(text)
        assert parsed["effort_level"] == "medium"
        assert parsed["subtasks"][0]["id"] == "task_1"

    def test_takes_first_open_last_close(self) -> None:
        """When two objects are present we grab the enclosing slab.

        Documented behaviour — we assume exactly one top-level object
        per response (see the docstring on ``extract_json_object``).
        This test pins the current behaviour so a future stricter
        implementation change is a visible break.
        """
        text = '{"a": 1} noise {"b": 2}'
        # First ``{`` to last ``}`` \u2192 the whole enclosing slab is not
        # valid JSON, so this raises. The test asserts the current
        # (documented) behaviour.
        with pytest.raises(json.JSONDecodeError):
            extract_json_object(text)
