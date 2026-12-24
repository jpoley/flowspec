# Plan: Upstream sync to spec-kit 1.5.1 + Backlog.md 2.0.6, release PR

**Date:** 2026-12-24
**Status:** APPROVED 2026-12-24 (full plan, version 0.5.0)
**Baseline (main @ 60d98af):** format, lint and `uv build` pass; 3538 passed, 41 skipped.
**Follows:** `upstream-sync-speckit-backlog.md` (spec-kit 1.0.1, Backlog.md 1.50.1)

All findings below come from throwaway clones. No repo or host tool was changed.

## 1. Upstream versions

| Tool | In flowspec now | Latest | Released |
|---|---|---|---|
| spec-kit | 1.0.1 content (vendored) | 1.5.1 | 2026-12-15 |
| Backlog.md | 1.50.1 pin (runtime CLI) | 2.0.6 | 2026-12-23 |

## 2. Backlog.md 2.0.6 findings

1. **This repo's data blocks the upgrade.** `backlog task list` exits 1: 44 duplicate task ID
   groups, 91 files. `backlog doctor --fix --yes` is itself blocked because the archived
   `task-118` file has `id: task-089` in its frontmatter. No other record has ID 118.
2. **The repair works once that ID is corrected.** In a scratch clone:
   - Repair: 47 files changed (46 renamed). No file in `backlog/tasks/` is renamed.
   - Migration: 314 files move from `archive/tasks/` to `completed/`; config gains
     `backlog_data_version`.
   - Active tasks: 126 before, 126 after. `doctor` is then clean.
   - 52 text reference lines to ambiguous IDs are reported, not rewritten.
3. **The MCP server is removed.** `backlog mcp start` exits 1. flowspec writes that entry into
   user projects in `generate_mcp_json()`, `REQUIRED_MCP_SERVERS` and the bundled `.mcp.json`.
4. **The stop-quality-gate hook does not find tasks.** The CLI prints `TASK-123`; the hook
   matches only `task-` and fails open. 1.50.1 prints the same, so this predates 2.0.
5. **`task list` pages at 50 rows.** Callers that need everything must handle paging.
6. **One test fails on migrated data:** `test_journey_6_mcp_backlog_integration_architecture`
   expects task-578 in `tasks/` or `archive/tasks/`; it moves to `completed/`. All others pass.
7. **One-way for users.** The first 2.x project command migrates that project's files
   without asking.

1.57.4 (last 1.x) is not an easier route: its `task list` also exits 1 on the duplicates.

## 3. spec-kit 1.5.1 findings

- Only `plan-template.md` changed among the document templates (spec link; `Input` line removed).
- Nine command prompts changed, by 6 to 36 lines each. `taskstoissues` was removed upstream.
- The `specify-cli` package provides a `specify` executable, which collides with flowspec's own
  `specify` alias. It stays a vendored content sync, not an installed dependency.

## 4. Changes

Work happens in a new worktree on `release/vX.Y.Z` (the name `release.yml` requires).

1. **Backlog data** (own commit): a script corrects the task-118 ID, runs `doctor --fix`, then
   migrates. The ID correction is a direct task-file edit, which the repo rules forbid without
   approval; the CLI cannot do it.
2. **Pin:** recommended version to 2.0.6. Decide the minimum version from testing, since 1.x and
   2.x differ on MCP and output.
3. **MCP removal:** drop the backlog entry from the generators and both `.mcp.json` files; have
   `upgrade-repo` remove the dead entry from existing projects, leaving customised entries;
   drop `mcp__backlog__*` from the agent templates and their copies (all six have `Bash`).
4. **Installer:** test `flowspec backlog install/upgrade`, including a host with both npm and pnpm
   copies of `backlog`; warn about the 2.0 data migration before upgrading from 1.x.
5. **Output handling:** fix the hook (all copies) for uppercase IDs; check other `--plain` parsers
   and paging; check the documented `-s Done` commands against the 2.0 completion rules.
6. **spec-kit:** port the plan-template change and the command changes that have a `/flow:*`
   counterpart, without `__SPECKIT_*__` tokens.
7. **Tests:** update assertions that expect the backlog MCP entry and the task-578 location. Add
   tests for each change above. No test is deleted.
8. **Release:** bump `pyproject.toml`, `__init__.py`, `uv.lock`; changelog with migration notes.

## 5. Verification

- Format, lint, full pytest, `uv build`, bandit.
- Install the built wheel with isolated HOME and tool directories, then run `init`,
  `backlog install`, `backlog upgrade`, `doctor`, and `upgrade-repo` on a 0.4.008 project.
- Open the PR, then watch CI to completion. CI only runs on PRs to `main`, so it cannot be
  checked earlier. GitHub jobs failed on an account billing lock on 2026-12-19; later runs passed.

## 6. Not included

- Merging. Merging the release PR publishes the release.
- Upgrading the global `backlog` on this host. The Claude and Codex configs here still use its
  MCP server, and 2.x would migrate any project it is run in.
- spec-kit extensions, presets, bundles and workflow engine (Tier 3 in the previous plan).
