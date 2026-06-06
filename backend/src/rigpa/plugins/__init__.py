"""Rigpa plugin infrastructure."""
from rigpa.plugins.base import RigpaPlugin
from rigpa.plugins.registry import PluginRegistry
from rigpa.plugins.loader import discover_plugins, setup_plugins, teardown_plugins

__all__ = [
    "RigpaPlugin",
    "PluginRegistry",
    "discover_plugins",
    "setup_plugins",
    "teardown_plugins",
]
