"""Test/dev-only mock producers for the Magi plugin.

Nothing here is wired into production startup — these helpers exist so tests
and local experiments can drive the Magi subscribers off the shared
in-process EventBus without standing up the real producer plugins.
"""
