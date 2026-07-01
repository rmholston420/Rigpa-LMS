"""Mock implementations of external Knowsys service protocols (test-only).

These live under ``tests/`` (not ``src/``) so they never ship in the
wheel and are excluded from the ADR-036 contract test that walks
``plugins/knowsys/src/`` looking for banned embedding imports.
"""
