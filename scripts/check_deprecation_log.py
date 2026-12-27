"""Fail when a test log reports a deprecation in this integration.

Home Assistant announces most deprecations as log lines, not warnings, so the
prerelease job runs pytest with live logging and hands the output to this.
A line counts when it names this integration and says "deprecat" or "stop
working". The integration's own deprecation code and tests are named after the
word, so those names are ignored when looking for it.

Matching lines are printed, and added to $GITHUB_STEP_SUMMARY when set.
Standard library only.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import sys
from typing import Final

OURS: Final = re.compile(
    r"custom_components[/.]storzandbickel_ble|'storzandbickel_ble'"
)
# Names, not reports: pytest node IDs, snake_case identifiers such as
# deprecated_sensor_used, and the deprecation module as a file or logger. Also
# what migration.py says about the integration's own upgrade path.
NAMES: Final = re.compile(
    r"\S+::\S+"
    r"|\b\w*(?:_deprecat|deprecat[a-z]*_)\w*"
    r"|\bdeprecation\.py\b|\.deprecation\b|\bdeprecation(?=:)"
    r"|This upgrade path is deprecated",
    re.IGNORECASE,
)
# pytest's own result lines. A parametrized ID can hold any text, spaces too,
# and a log record never shares a line with one.
RESULT: Final = re.compile(r"\s*(?:[A-Z]+ )?tests/\S+\.py::")
REPORT: Final = re.compile(r"deprecat|stop working", re.IGNORECASE)


def matches(log: str) -> list[str]:
    """Return the lines that report a deprecation in the integration, once each."""
    return list(
        dict.fromkeys(
            line.strip()
            for line in log.splitlines()
            if not RESULT.match(line)
            and OURS.search(line)
            and REPORT.search(NAMES.sub("", line))
        )
    )


def main(path: str) -> int:
    """Check the log at ``path``; 1 when it has a report."""
    found = matches(Path(path).read_text(encoding="utf-8", errors="replace"))
    if not found:
        sys.stdout.write("No deprecation reports about the integration.\n")
        return 0
    report = "\n".join(found)
    sys.stdout.write(f"Deprecation reports about the integration:\n{report}\n")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as handle:
            handle.write(f"### Deprecation reports\n\n```text\n{report}\n```\n")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
