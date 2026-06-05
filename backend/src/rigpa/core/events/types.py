"""rigpa.core.events.types — all event type string constants."""

# Auth
USER_REGISTERED = "user.registered"
USER_LOGIN = "user.login"
USER_LOGOUT = "user.logout"
USER_PASSWORD_CHANGED = "user.password_changed"

# Practice
PRACTICE_SESSION_STARTED = "practice.session.started"
PRACTICE_SESSION_COMPLETED = "practice.session.completed"
PRACTICE_SESSION_ABORTED = "practice.session.aborted"
PRACTICE_ARC_COMPLETED = "practice.arc.completed"

# Goals
GOAL_CREATED = "goal.created"
GOAL_STARTED = "goal.started"
GOAL_STEP_COMPLETED = "goal.step.completed"
GOAL_STEP_FAILED = "goal.step.failed"
GOAL_COMPLETED = "goal.completed"
GOAL_FAILED = "goal.failed"
GOAL_PAUSED = "goal.paused"
GOAL_RESUMED = "goal.resumed"
GOAL_CANCELLED = "goal.cancelled"

# Memory
MEMORY_STORED = "memory.stored"
MEMORY_LINKED = "memory.linked"
MEMORY_DELETED = "memory.deleted"

# Gnosis
GNOSIS_RESEARCH_STARTED = "gnosis.research.started"
GNOSIS_RESEARCH_COMPLETED = "gnosis.research.completed"
GNOSIS_RESEARCH_FAILED = "gnosis.research.failed"

# Agents
AGENT_RUN_STARTED = "agent.run.started"
AGENT_RUN_COMPLETED = "agent.run.completed"
AGENT_RUN_FAILED = "agent.run.failed"

# MAGI
MAGI_DELIBERATION_STARTED = "magi.deliberation.started"
MAGI_DELIBERATION_COMPLETED = "magi.deliberation.completed"

# EEG / Neurolink
EEG_STREAM_CONNECTED = "eeg.stream.connected"
EEG_STREAM_DISCONNECTED = "eeg.stream.disconnected"
EEG_STATE_CHANGED = "eeg.state.changed"
EEG_FOCUS_HIGH = "eeg.focus.high"
EEG_FOCUS_LOW = "eeg.focus.low"

# System
PLUGIN_LOADED = "system.plugin.loaded"
PLUGIN_UNLOADED = "system.plugin.unloaded"
SYSTEM_STARTUP = "system.startup"
SYSTEM_SHUTDOWN = "system.shutdown"
