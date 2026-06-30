"""
rigpa_lms.core.events.types — Application-wide event type constants.

All event type strings are collected here so that publishers and
subscribers share a single source of truth. Import constants directly:

    from rigpa_lms.core.events.types import GOAL_STARTED, EEG_STATE_CHANGED
"""

from __future__ import annotations

# ── Application lifecycle ───────────────────────────────────────────────────
APP_STARTED = "app.started"
APP_STOPPING = "app.stopping"

# ── Authentication ──────────────────────────────────────────────────────────
USER_REGISTERED = "auth.user_registered"
USER_LOGGED_IN = "auth.user_logged_in"
USER_LOGGED_OUT = "auth.user_logged_out"
USER_PASSWORD_CHANGED = "auth.user_password_changed"

# ── Goals domain ────────────────────────────────────────────────────────────
GOAL_CREATED = "goals.created"
GOAL_STARTED = "goals.started"
GOAL_COMPLETED = "goals.completed"
GOAL_ABANDONED = "goals.abandoned"
GOAL_PROGRESS_UPDATED = "goals.progress_updated"

# ── Practice domain ─────────────────────────────────────────────────────────
PRACTICE_SESSION_STARTED = "practice.session_started"
PRACTICE_SESSION_ENDED = "practice.session_ended"
PRACTICE_SESSION_PAUSED = "practice.session_paused"
PRACTICE_SESSION_RESUMED = "practice.session_resumed"
PRACTICE_NOTE_CREATED = "practice.note_created"

# ── Memory domain ────────────────────────────────────────────────────────────
MEMORY_STORED = "memory.stored"
MEMORY_RETRIEVED = "memory.retrieved"
MEMORY_FORGOTTEN = "memory.forgotten"

# ── Gnosis (insight) domain ──────────────────────────────────────────────────
GNOSIS_INSIGHT_GENERATED = "gnosis.insight_generated"
GNOSIS_PATTERN_DETECTED = "gnosis.pattern_detected"

# ── Agent domain ─────────────────────────────────────────────────────────────
AGENT_RUN_STARTED = "agent.run_started"
AGENT_RUN_COMPLETED = "agent.run_completed"
AGENT_RUN_FAILED = "agent.run_failed"
AGENT_TOOL_CALLED = "agent.tool_called"
AGENT_TOOL_RESULT = "agent.tool_result"

# ── MAGI deliberation ────────────────────────────────────────────────────────
MAGI_DELIBERATION_STARTED = "magi.deliberation_started"
MAGI_DELIBERATION_COMPLETED = "magi.deliberation_completed"
MAGI_CONSENSUS_REACHED = "magi.consensus_reached"
MAGI_DISSENT_RECORDED = "magi.dissent_recorded"

# ── EEG / Neurolink ──────────────────────────────────────────────────────────
EEG_STREAM_STARTED = "eeg.stream_started"
EEG_STREAM_STOPPED = "eeg.stream_stopped"
EEG_STATE_CHANGED = "eeg.state_changed"
EEG_BAND_POWER_UPDATE = "eeg.band_power_update"
EEG_ARTIFACT_DETECTED = "eeg.artifact_detected"
EEG_HEADBAND_CONNECTED = "eeg.headband_connected"
EEG_HEADBAND_DISCONNECTED = "eeg.headband_disconnected"

# ── Integrations ─────────────────────────────────────────────────────────────
INTEGRATION_SYNC_STARTED = "integrations.sync_started"
INTEGRATION_SYNC_COMPLETED = "integrations.sync_completed"
INTEGRATION_SYNC_FAILED = "integrations.sync_failed"

# ── Governance ───────────────────────────────────────────────────────────────
GOVERNANCE_POLICY_UPDATED = "governance.policy_updated"
GOVERNANCE_OVERRIDE_APPLIED = "governance.override_applied"
