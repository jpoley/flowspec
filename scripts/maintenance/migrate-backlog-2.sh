#!/usr/bin/env bash
# migrate-backlog-2.sh - Repair duplicate task IDs and migrate this repo to Backlog.md 2.x
#
# Usage:
#   ./scripts/maintenance/migrate-backlog-2.sh             # Repair and migrate
#   ./scripts/maintenance/migrate-backlog-2.sh --dry-run   # Report only
#
# Specific to this repository, so it lives outside scripts/bash, which ships to users.
# Requires backlog.md 2.0.2 or later on PATH. Safe to run again: a migrated
# project is only verified.
#
# Exit codes: 0 success, 1 failure, 2 usage error
set -euo pipefail

DRY_RUN=false
case "${1:-}" in
    "") ;;
    --dry-run) DRY_RUN=true ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "ERROR: unknown option: $1" >&2; exit 2 ;;
esac

cd "$(git rev-parse --show-toplevel)"

version=$(backlog --version)
if [[ "$(printf '%s\n' 2.0.2 "$version" | sort -V | head -1)" != "2.0.2" ]]; then
    echo "ERROR: backlog.md 2.0.2+ required, found ${version}" >&2
    exit 1
fi

count_active() { find backlog/tasks -maxdepth 1 -name '*.md' | wc -l; }
count_all() { find backlog/tasks backlog/completed backlog/archive/tasks -name '*.md' | wc -l; }

# This archived file is named task-118 but declares task-089, which makes
# `backlog doctor --fix` refuse the whole repair. The CLI cannot edit a record
# whose filename and ID disagree, so the ID line is corrected here.
MISMATCHED="backlog/archive/tasks/task-118 - Create-default-jpspec_workflow.yml-configuration.md"
if [[ -f "$MISMATCHED" ]] && grep -q '^id: task-089$' "$MISMATCHED"; then
    echo "Correcting ID in: $MISMATCHED"
    [[ "$DRY_RUN" == true ]] || sed -i 's/^id: task-089$/id: task-118/' "$MISMATCHED"
fi

if [[ "$DRY_RUN" == true ]]; then
    backlog doctor </dev/null || true
    exit 0
fi

active_before=$(count_active)
all_before=$(count_all)

backlog doctor --fix --yes </dev/null
backlog task list --plain </dev/null >/dev/null   # First project command migrates the data
backlog doctor </dev/null

active_after=$(count_active)
all_after=$(count_all)
echo "Active tasks: ${active_before} -> ${active_after}; all records: ${all_before} -> ${all_after}"
if [[ "$active_before" != "$active_after" || "$all_before" != "$all_after" ]]; then
    echo "ERROR: record count changed; review with git status before committing" >&2
    exit 1
fi
