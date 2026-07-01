#!/usr/bin/env python3
"""Pre-commit hook: enforce plugin-prefixed Alembic revision filenames (ADR-022).

Plugin-owned migrations must live at ``plugins/<plugin>/migrations/versions/`` and
match the pattern ``<plugin>_<rev>_<slug>.py`` where ``<rev>`` is 6-12 hex chars
and ``<slug>`` is lowercase snake_case. Kernel migrations
(``backend/src/rigpa/db/migrations/versions/``) are NOT checked here — only files
matched by the pre-commit ``files`` regex are passed in.
"""

from __future__ import annotations

import re
import sys

PLUGIN_NAMES = "scaffold|knowsys|gnosis|magi|forge|biolink|healthlink|vlife|neurolink|apex"
PATTERN = re.compile(rf"^({PLUGIN_NAMES})_[a-f0-9]{{6,12}}_[a-z0-9_]+\.py$")


def main() -> int:
    errors: list[str] = []
    for path in sys.argv[1:]:
        filename = path.rsplit("/", 1)[-1]
        if not PATTERN.match(filename):
            errors.append(
                f"  FAIL: {path}\n"
                f"    Expected: <plugin>_<rev>_<slug>.py "
                f"where plugin in ({PLUGIN_NAMES.replace('|', ', ')})"
            )

    if errors:
        sys.stderr.write("alembic-naming: revision filename(s) violate ADR-022:\n")
        sys.stderr.write("\n".join(errors) + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
