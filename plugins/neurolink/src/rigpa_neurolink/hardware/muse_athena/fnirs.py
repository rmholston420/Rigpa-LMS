"""fNIRS decoder for the Muse S Athena — §5.6.

OpenMuse exposes fNIRS data as a flat LSL stream where samples are
interleaved oxy/deoxy pairs:

    [oxy_ch1, deoxy_ch1, oxy_ch2, deoxy_ch2, ...]

The :class:`FNIRSDecoder` averages across all oxy channels and all
deoxy channels to produce the scalar ``oxy`` and ``deoxy`` values
stored in :class:`~rigpa_neurolink.hardware.base.EEGSample`.
"""
from __future__ import annotations


class FNIRSDecoder:
    """Decode a raw OpenMuse fNIRS LSL sample into oxy/deoxy hemoglobin.

    The OpenMuse fNIRS stream interleaves oxygenated and deoxygenated
    hemoglobin values channel-by-channel:

        index 0, 2, 4 … → oxy channels
        index 1, 3, 5 … → deoxy channels

    This class averages across all oxy channels and all deoxy channels
    to produce a single scalar for each.
    """

    def decode(self, raw_sample: list[float]) -> dict[str, float]:
        """Average interleaved oxy/deoxy pairs from an OpenMuse fNIRS sample.

        Parameters
        ----------
        raw_sample:
            Flat list of floats from the fNIRS LSL outlet.
            Expected pattern: ``[oxy_ch1, deoxy_ch1, oxy_ch2, deoxy_ch2, ...]``.

        Returns
        -------
        dict
            ``{"oxy": float, "deoxy": float}``.
        """
        oxy_values = raw_sample[0::2]    # indices 0, 2, 4 …
        deoxy_values = raw_sample[1::2]  # indices 1, 3, 5 …

        return {
            "oxy":   sum(oxy_values)   / max(1, len(oxy_values)),
            "deoxy": sum(deoxy_values) / max(1, len(deoxy_values)),
        }
