"""rigpa_gnosis — embedding-service plugin for Rigpa-LMS.

Slice 4.1 ships the Protocol-conformant scaffold only. The concrete
``EmbeddingService`` implementation lands in Slice 4.2.
"""

from __future__ import annotations

from rigpa_gnosis.plugin import GnosisPlugin

__all__ = ["GnosisPlugin"]
__version__ = "0.1.0"
