"""Rigpa Neurolink plugin — EEG/BCI integration.

Entry point declared in pyproject.toml:
    [project.entry-points.'rigpa.plugins']
    neurolink = 'rigpa_neurolink:plugin'
"""
from rigpa_neurolink.plugin import NeurolinkPlugin as plugin  # noqa: F401
