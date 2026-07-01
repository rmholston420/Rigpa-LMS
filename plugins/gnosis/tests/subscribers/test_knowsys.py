"""Tests for the ``knowsys.note.created`` subscriber (Slice 4.4).

Verifies acceptance criterion #3 of phase-04 §4.D:
> ``knowsys.note.created`` subscriber upserts an embedding into mock
> Qdrant.

Slice 4.4 ships the wired handler (logger-only) — the actual embed +
upsert requires the Knowsys MCP ``get_note`` endpoint (Slice 4.M+).
These tests therefore assert:

1. The handler is registered on plugin startup.
2. A published :data:`NOTE_CREATED_TOPIC` envelope reaches the handler
   with the expected fields.
3. The handler is defensive against malformed payloads (no crash, no
   log-blank).
4. Shutdown removes the subscription so a restart does not double-wire.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import asdict

import pytest
from fastapi import FastAPI

from rigpa.core.events import get_event_bus
from rigpa_gnosis.plugin import GnosisPlugin
from rigpa_gnosis.subscribers.knowsys import (
    NOTE_CREATED_TOPIC,
    handle_note_created,
    subscribe_note_created,
)


@pytest.fixture(autouse=True)
def _reset_event_bus():
    bus = get_event_bus()
    bus.clear()
    yield
    bus.clear()


@pytest.fixture
def app() -> FastAPI:
    return FastAPI()


# ---------------------------------------------------------------------------
# Direct handler tests
# ---------------------------------------------------------------------------


class TestHandleNoteCreated:
    async def test_dict_payload_logs_receipt(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO)
        payload = {
            "note_id": str(uuid.uuid4()),
            "note_type": "insight",
            "para_folder": "00-inbox",
            "source_topic": "apex.intention.updated",
            "external_ref": "intention-xyz",
        }
        await handle_note_created(NOTE_CREATED_TOPIC, payload)
        # Structured log emitted (message key = gnosis_note_created_received).
        assert any(
            "gnosis_note_created_received" in rec.getMessage()
            for rec in caplog.records
        )

    async def test_missing_note_id_logs_warning(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.WARNING)
        await handle_note_created(NOTE_CREATED_TOPIC, {"note_type": "insight"})
        assert any(
            "gnosis_note_created_missing_note_id" in rec.getMessage()
            for rec in caplog.records
        )

    async def test_dataclass_shaped_payload_works(self) -> None:
        """Accepts the raw ``NoteCreatedPayload`` shape too (attr access path)."""
        from dataclasses import dataclass

        @dataclass
        class Shim:
            note_id: str
            note_type: str = "insight"
            para_folder: str = "00-inbox"
            source_topic: str = "apex.intention.updated"
            external_ref: str | None = None

        # No exception → the attr-access branch is exercised.
        await handle_note_created(NOTE_CREATED_TOPIC, Shim(note_id="abc-123"))


# ---------------------------------------------------------------------------
# Bus wiring
# ---------------------------------------------------------------------------


class TestSubscribeNoteCreated:
    async def test_subscribe_registers_handler(self) -> None:
        subscribe_note_created()
        bus = get_event_bus()
        assert handle_note_created in bus._handlers[NOTE_CREATED_TOPIC]  # noqa: SLF001

    async def test_bus_delivery_end_to_end(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO)
        subscribe_note_created()
        payload = {
            "note_id": str(uuid.uuid4()),
            "note_type": "insight",
            "para_folder": "00-inbox",
            "source_topic": "apex.intention.updated",
            "external_ref": None,
        }
        await get_event_bus().publish(NOTE_CREATED_TOPIC, payload)
        assert any(
            "gnosis_note_created_received" in rec.getMessage()
            for rec in caplog.records
        )


# ---------------------------------------------------------------------------
# Plugin lifecycle
# ---------------------------------------------------------------------------


class TestPluginLifecycleWiresSubscriber:
    async def test_startup_subscribes(self, app: FastAPI) -> None:
        plugin = GnosisPlugin()
        await plugin.startup(app)
        try:
            bus = get_event_bus()
            assert handle_note_created in bus._handlers[NOTE_CREATED_TOPIC]  # noqa: SLF001
        finally:
            await plugin.shutdown()

    async def test_shutdown_unsubscribes(self, app: FastAPI) -> None:
        plugin = GnosisPlugin()
        await plugin.startup(app)
        await plugin.shutdown()
        bus = get_event_bus()
        # ``defaultdict[list]`` may still contain the topic key with an
        # empty list; the invariant we care about is: handler removed.
        assert (
            handle_note_created not in bus._handlers.get(NOTE_CREATED_TOPIC, [])
        )

    async def test_end_to_end_publish_after_startup(
        self, app: FastAPI, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The Slice-4.4 acceptance flow: publish → handler runs."""
        caplog.set_level(logging.INFO)
        plugin = GnosisPlugin()
        await plugin.startup(app)
        try:
            payload = {
                "note_id": str(uuid.uuid4()),
                "note_type": "insight",
                "para_folder": "00-inbox",
                "source_topic": "apex.intention.updated",
                "external_ref": None,
            }
            await get_event_bus().publish(NOTE_CREATED_TOPIC, payload)
        finally:
            await plugin.shutdown()
        assert any(
            "gnosis_note_created_received" in rec.getMessage()
            for rec in caplog.records
        )
