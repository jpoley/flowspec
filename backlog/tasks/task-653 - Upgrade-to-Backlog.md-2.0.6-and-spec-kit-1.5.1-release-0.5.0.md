---
id: TASK-653
title: Upgrade to Backlog.md 2.0.6 and spec-kit 1.5.1, release 0.5.0
status: Done
assignee:
  - '@jpoley'
created_date: '2026-12-24T10:57:37Z'
updated_date: '2026-12-24T11:02:12Z'
field_updated_at:
  status: '2026-12-24T10:58:55.504Z'
  content: '2026-12-24T11:02:12.916Z'
labels:
  - release
  - upstream-sync
dependencies: []
priority: high
ordinal: 93000
workflow_history:
  - at: '2026-12-24T10:57:37Z'
    status: In Progress
  - at: '2026-12-24T10:58:55Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5], dod: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Bring the latest upstream versions into flowspec and prepare the 0.5.0 release. Plan: .claude/plans/upstream-sync-speckit-1.5-backlog-2.0.md
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 flowspec backlog install and upgrade install Backlog.md 2.0.6 from the built wheel
- [x] #2 flowspec init and upgrade-repo leave no Backlog MCP server entry
- [x] #3 Hooks and task parsing work with 2.0.6 output
- [x] #4 Applicable spec-kit 1.5.1 template changes are ported
- [x] #5 Format, lint, tests and build pass locally
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Format check passes: uv run ruff format --check .
- [x] #2 Lint passes: uv run ruff check .
- [x] #3 Tests pass: uv run pytest tests/ -x -q
- [x] #4 All acceptance criteria checked
- [x] #5 Implementation notes written in the task
- [ ] #6 PR created and CI green
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
- Backlog.md pinned to 2.0.6; its data converted with scripts/maintenance/migrate-backlog-2.sh
- Decision: remove only the generated `backlog mcp` entry, keep customized entries
- Decision: spec-kit stays a vendored content sync, because the specify-cli package also provides a `specify` command
- Tested from the built wheel: fresh install, npm plus pnpm copies, and upgrade-repo on a 0.4.008 project

Status: Pending CI verification
<!-- SECTION:NOTES:END -->
