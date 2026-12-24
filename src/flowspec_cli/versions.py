"""Pinned versions of the external tools flowspec depends on.

Kept in a dedicated module so both the CLI and ``flowspec doctor`` can import
them without a circular import through ``flowspec_cli/__init__.py``.
"""

from __future__ import annotations

# Recommended backlog-md version installed by `flowspec backlog install`.
# Bump when upstream ships features flowspec relies on.
# 2.0 removed the Backlog MCP server; agents use the `backlog` CLI instead.
BACKLOG_RECOMMENDED_VERSION = "2.0.6"

# Minimum backlog-md version flowspec supports.
# 1.34.0 is the first release with native Definition of Done support
# (`--dod`, `--check-dod`, `--no-dod-defaults`), which flowspec's DoD workflow uses.
BACKLOG_MIN_VERSION = "1.34.0"

# First backlog-md version that converts a project's files on first use.
BACKLOG_DATA_MIGRATION_VERSION = "2.0.0"
