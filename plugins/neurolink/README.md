# rigpa-neurolink

EEG neurolink plugin for [Rigpa-v3](https://github.com/rmholston420/Rigpa-v3).

Provides hardware-agnostic EEG data acquisition for the Muse S Gen 1 and
Muse S Athena headsets, a synthetic `MockAdapter` for testing, real-time
focus and fatigue scoring, per-session calibration, and a FastAPI router
mounted at `/api/v1/plugins/neurolink/`.

## Installation

```bash
# From the repo root
make install-neurolink
```

## Supported Adapters

| Adapter | Device | Transport |
|---|---|---|
| `MockAdapter` | Synthetic | In-process (tests) |
| `MuseSBleAdapter` | Muse S Gen 1 | BLE → muselsl LSL |
| `MuseSLslAdapter` | Muse S Gen 1 | Existing LSL outlet |
| `AthenaBlueAdapter` | Muse S Athena | BLE → OpenMuse LSL |

## Optional Dependencies

```bash
# Muse S Athena (fNIRS + 8-channel EEG via OpenMuse)
uv pip install "rigpa-neurolink[athena]"
```

## License

MIT
