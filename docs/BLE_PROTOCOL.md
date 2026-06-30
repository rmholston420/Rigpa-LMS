# Muse BLE Protocol — IMMUTABLE (ADR-034)

These constants are frozen. Any change requires Provenance/Compliance agent
sign-off **and** a regression test in
`backend/tests/biolink/test_ble_protocol_invariants.py`.

The constants below describe the Muse S Gen1 headband's GATT surface and
the firmware-quirk handling that Phase 3 BioLink must respect.

---

## Service and Characteristic UUIDs

All Muse characteristics use a 128-bit UUID with the base form
`273e000X-4c4d-454d-96be-f03bac821358`, varying only in the third byte
group:

| UUID                                       | Role               | Notes                          |
| ------------------------------------------ | ------------------ | ------------------------------ |
| `273e0001-4c4d-454d-96be-f03bac821358`     | Control            | Write CMDs here                |
| `273e0002-4c4d-454d-96be-f03bac821358`     | Telemetry          | Battery, fuel, temperature     |
| `273e0003-4c4d-454d-96be-f03bac821358`     | Accelerometer/IMU  | 52 Hz                          |
| `273e0004-4c4d-454d-96be-f03bac821358`     | PPG (channel 0)    | 64 Hz                          |
| `273e0005-4c4d-454d-96be-f03bac821358`     | PPG (channel 1)    | 64 Hz                          |
| `273e0006-4c4d-454d-96be-f03bac821358`     | PPG (channel 2)    | 64 Hz                          |
| `273e0007-4c4d-454d-96be-f03bac821358`     | EEG TP9            | 256 Hz                         |
| `273e0008-4c4d-454d-96be-f03bac821358`     | EEG AF7            | 256 Hz                         |
| `273e0009-4c4d-454d-96be-f03bac821358`     | EEG AF8            | 256 Hz                         |
| `273e000a-4c4d-454d-96be-f03bac821358`     | EEG TP10           | 256 Hz                         |
| `273e000b-4c4d-454d-96be-f03bac821358`     | EEG aux            | optional / hardware-dependent  |
| `273e000c` – `273e0011-4c4d-454d-96be-...` | Reserved (Phase 3) | DRL, ref, future hardware revs |

The exact full enumeration of variants `0001 .. 0011` is owned by the
Phase 3 BioLink adapter. The base UUID itself MUST NOT be modified.

---

## Command protocol

- `CMD_DATA` (`d`) must be sent **twice** with a **250 ms** gap between
  writes. This is a known Muse firmware quirk; sending once is silently
  dropped on some firmware revisions.
- `CMD_KEEPALIVE` (`k`) must be sent every **30 seconds** while the link
  is up. Missing two consecutive keepalives counts as a degraded link.
- `CMD_HALT` (`h`) is sent on graceful disconnect.
- Reconnect strategy: **20 second** timeout per attempt, exponential
  backoff (1 s, 2 s, 4 s, 8 s, 16 s), **maximum 5 attempts** before
  surfacing the failure to the user. After that the session is considered
  ended and a fresh user-initiated reconnect is required.

---

## Data rates (p50 preset)

| Channel | Rate                |
| ------- | ------------------- |
| EEG     | 4 channels × 256 Hz |
| PPG     | 64 Hz               |
| IMU     | 52 Hz               |

These are the steady-state nominal rates. Headband drift is bounded at
±0.5% over a 60 minute session; the BioLink DSP layer is responsible for
resampling-on-the-fly when phase locking is required.

---

## Publish rate

The BioLink-to-app surface publishes at **4 Hz** via an
`asyncio.Queue` fanout on the SSE channel. Higher rates are available only
to in-process subscribers that opt in via the BioLink Python API. The
external HTTP / SSE surface is rate-limited to 4 Hz to keep web clients
honest.

---

## Session log

Per-frame session logs are written to **SQLite only**. No other store
(Postgres, Valkey, S3) holds per-frame EEG data. The aggregated session
summary (start, end, channel quality, marker timestamps) is the only
data the Phase 3 plugin is allowed to publish to the kernel event bus.

This guarantees:

1. Raw EEG never leaves the device-local SQLite without an explicit
   user-driven export.
2. Per-frame storage scales with disk, not Postgres write throughput.
3. The privacy boundary (raw vs. summary) is mechanical, not policy.

---

## Change procedure (immutable contract)

1. Open an ADR amendment referencing ADR-034 with the proposed change and
   firmware-revision rationale.
2. Update `tests/biolink/test_ble_protocol_invariants.py` to encode the
   new invariants alongside the old ones; new invariants land in a
   separate test class so historical regressions stay visible.
3. Provenance/Compliance agent reviews and signs the ADR amendment.
4. Only then may this document be edited; the constants table above is
   the single source of truth.

---

## References

- ADR-034 — BLE protocol freeze
- ADR-020 — BrainFlow primary BCI adapter (alternate path)
- `backend/src/rigpa/domains/neurolink/hardware/brainflow.py` — Phase 3 stub
- `docs/SECURITY.md` — privacy summary (raw EEG never leaves device)
