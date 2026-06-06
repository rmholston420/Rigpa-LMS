"""rigpa-neurolink — EEG/BCI plugin for Rigpa-v3.

Migrated from v2 neurolink/ directory.
All hardware access is funnelled through MockAdapter in tests.
"""
from rigpa_neurolink.plugin import NeurolinkPlugin

__all__ = ["NeurolinkPlugin"]
__version__ = "0.1.0"
