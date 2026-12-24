"""Tests for Backlog.md 2.x compatibility.

CLI output samples were captured from backlog.md 1.50.1 and 2.0.6.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest

import flowspec_cli
from flowspec_cli import (
    _run_npm_global_install,
    _upgrade_backlog_md,
    detect_backlog_package_manager,
    download_and_build_from_branch,
    update_mcp_json,
    warn_if_backlog_data_migration,
)
from flowspec_cli.backlog.shim import (
    _extract_task_id_from_create_output,
    task_list,
    task_search,
)
from flowspec_cli.task_context import (
    _find_in_progress_task,
    _normalize_task_id,
    _parse_task_output,
)
from flowspec_cli.versions import BACKLOG_RECOMMENDED_VERSION

HOOK_TIMEOUT_SECONDS = 30

TASK_VIEW_V2 = """File: /p/backlog/tasks/task-2 - Second.md

# TASK-2 - Second - part two
Status: ◒ In Progress | Priority: Low | Ordinal: 2000 | Assignee: @x
Created: 2026-12-24 10:51 (UTC) | Updated: 2026-12-24 10:53 (UTC)
Labels: a, b
References: r

## Dependency Graph
Depends on (1 direct, 1 total):
└─ TASK-1.1 - Sub [To Do]

## Description
Desc line

## Sub
more `src/a.py`

## Acceptance Criteria
- [x] #1 first
- [ ] #2 second

## Definition of Done
- [ ] #1 not an acceptance criterion

## Implementation Notes
note text

## Workflow History
- 2026-12-24 10:51 (UTC): Status: To Do
"""

TASK_VIEW_V1 = """File: /p/backlog/tasks/task-1 - First-thing.md

Task TASK-1 - First thing
==================================================

Status: ✔ Done
Priority: High
Labels: a, b

Description:
--------------------------------------------------
No description provided

Acceptance Criteria:
--------------------------------------------------
- [x] #1 one

Definition of Done:
--------------------------------------------------
- [x] #1 d1
"""

LIST_IN_PROGRESS = """In Progress:
  [HIGH] TASK-2 - Second (ac: 1/2)
  TASK-3.1 - Sub task
"""


def get_project_root() -> Path:
    """Get the project root directory reliably."""
    return Path(__file__).resolve().parent.parent


HOOK_DIRS = (
    ".claude/hooks",
    "templates/hooks",
    "src/flowspec_cli/templates/hooks",
)


def load_module(path: Path) -> ModuleType:
    """Import a standalone hook script."""
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    assert spec is not None and spec.loader is not None, f"Cannot load {path}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_fake_backlog(directory: Path, body: str) -> dict[str, str]:
    """Create a fake `backlog` command and return an environment that finds it."""
    directory.mkdir(parents=True, exist_ok=True)
    script = directory / "backlog"
    script.write_text(f"#!/usr/bin/env bash\n{body}", encoding="utf-8")
    script.chmod(0o755)
    return {**os.environ, "PATH": f"{directory}{os.pathsep}{os.environ['PATH']}"}


class TestTaskViewParsing:
    def test_parses_v2_layout(self) -> None:
        context = _parse_task_output(TASK_VIEW_V2, "task-2")

        assert context.title == "Second - part two"
        assert context.status == "In Progress"
        assert context.priority == "Low"
        assert context.labels == ["a", "b"]
        assert [(ac.index, ac.checked) for ac in context.acceptance_criteria] == [
            (1, True),
            (2, False),
        ]
        assert "more `src/a.py`" in context.description
        assert context.implementation_notes == "note text"

    def test_parses_v1_layout(self) -> None:
        context = _parse_task_output(TASK_VIEW_V1, "task-1")

        assert context.title == "First thing"
        assert context.status == "Done"
        assert context.priority == "High"
        assert len(context.acceptance_criteria) == 1

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [("TASK-88", "task-88"), ("task-3.1", "task-3.1"), ("3.1", "task-3.1")],
    )
    def test_normalizes_ids(self, raw: str, expected: str) -> None:
        assert _normalize_task_id(raw) == expected

    def test_finds_uppercase_in_progress_task(self) -> None:
        with patch("flowspec_cli.task_context.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(stdout="In Progress:\n  TASK-3.1 - Sub\n")
            assert _find_in_progress_task() == "task-3.1"

    def test_created_task_id_is_lowercase(self) -> None:
        assert _extract_task_id_from_create_output("Created task TASK-1.1") == (
            "task-1.1"
        )


class TestShimCommands:
    def test_search_uses_existing_subcommand(self) -> None:
        with patch("flowspec_cli.backlog.shim._run_backlog_command") as mock_run:
            mock_run.return_value = (0, "", "")
            task_search("auth", status="Done")

        args = mock_run.call_args.args[0]
        assert args[:2] == ["search", "auth"]
        assert "--plain" in args

    def test_list_is_not_capped_at_default_page(self) -> None:
        with patch("flowspec_cli.backlog.shim._run_backlog_command") as mock_run:
            mock_run.return_value = (0, "", "")
            task_list(status="Done")

        assert "--limit" in mock_run.call_args.args[0]


class TestHooks:
    @pytest.mark.parametrize("hook_dir", HOOK_DIRS)
    def test_stop_quality_gate_reads_uppercase_ids(self, hook_dir: str) -> None:
        hook = load_module(get_project_root() / hook_dir / "stop-quality-gate.py")
        with patch.object(hook.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=LIST_IN_PROGRESS)
            tasks = hook.check_in_progress_tasks()

        assert tasks == [
            {"id": "task-2", "title": "Second"},
            {"id": "task-3.1", "title": "Sub task"},
        ]

    @pytest.mark.parametrize("hook_dir", HOOK_DIRS)
    def test_session_start_reports_active_tasks(
        self, hook_dir: str, tmp_path: Path
    ) -> None:
        project = tmp_path / "project"
        memory = project / "backlog" / "memory"
        memory.mkdir(parents=True)
        (memory / "task-2.md").write_text("context", encoding="utf-8")
        env = write_fake_backlog(
            tmp_path / "bin",
            f'if [[ "$1" == --version ]]; then echo 2.0.6; else cat <<"X"\n'
            f"{LIST_IN_PROGRESS}X\nfi\n",
        )
        env["CLAUDE_PROJECT_DIR"] = str(project)

        result = subprocess.run(
            ["bash", str(get_project_root() / hook_dir / "session-start.sh")],
            input="{}",
            capture_output=True,
            text=True,
            env=env,
            cwd=project,
            timeout=HOOK_TIMEOUT_SECONDS,
        )

        assert "Active tasks: 2 in progress" in result.stdout, result.stdout
        assert "task-2: Second" in result.stdout
        assert "Task memory available" in result.stdout

    @pytest.mark.parametrize("view", [TASK_VIEW_V2, TASK_VIEW_V1])
    def test_lifecycle_hook_reads_title_and_status(self, view: str) -> None:
        hook = load_module(
            get_project_root() / ".claude/hooks/post-tool-use-task-memory-lifecycle.py"
        )
        with patch.object(hook.subprocess, "run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout=view)
            title = hook.get_task_title("task-2")
            status = hook.get_task_current_status("task-2")

        assert title in ("Second - part two", "First thing")
        assert status in ("◒ In Progress", "In Progress", "Done")

    def test_lifecycle_hook_accepts_uppercase_command(self) -> None:
        hook = load_module(
            get_project_root() / ".claude/hooks/post-tool-use-task-memory-lifecycle.py"
        )
        for command_id, expected in (
            ("TASK-370", "task-370"),
            ("579.11", "task-579.11"),
            ("42", "task-42"),
        ):
            parsed = hook.parse_backlog_command(
                f'backlog task edit {command_id} -s "Done"'
            )
            assert parsed == {"task_id": expected, "new_status": "Done"}


class TestFlushScript:
    def test_archives_uppercase_and_subtask_ids(self, tmp_path: Path) -> None:
        root = tmp_path / "project"
        scripts = root / "scripts" / "bash"
        scripts.mkdir(parents=True)
        (root / "backlog" / "completed").mkdir(parents=True)
        (root / "backlog" / "archive" / "tasks").mkdir(parents=True)
        source = get_project_root() / "scripts" / "bash" / "flush-backlog.sh"
        script = scripts / "flush-backlog.sh"
        script.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        log = tmp_path / "calls"
        env = write_fake_backlog(
            tmp_path / "bin",
            f'echo "$*" >> "{log}"\n'
            'case "$2" in\n'
            '  list) printf "Done:\\n  [HIGH] TASK-1 - See TASK-9 (ac: 1/1)\\n'
            '  TASK-2.1 - Sub\\n" ;;\n'
            '  archive) echo "Archived task TASK-$3 (backlog/completed/)" ;;\n'
            "esac\n",
        )

        subprocess.run(
            ["bash", str(script), "--no-summary"],
            capture_output=True,
            text=True,
            env=env,
            cwd=root,
            timeout=HOOK_TIMEOUT_SECONDS,
        )

        calls = log.read_text(encoding="utf-8").splitlines()
        assert [c for c in calls if "archive" in c] == [
            "task archive 1",
            "task archive 2.1",
        ]
        assert any("--limit" in c for c in calls), "listing is capped at 50 rows"


class TestRemovedMcpServer:
    @pytest.mark.parametrize("args", [["mcp"], ["mcp", "start"]])
    def test_upgrade_removes_generated_entry(
        self, tmp_path: Path, args: list[str]
    ) -> None:
        mcp_json = tmp_path / ".mcp.json"
        mcp_json.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "backlog": {"command": "backlog", "args": args},
                        "custom": {"command": "mine"},
                    },
                    "_notes": "keep",
                }
            ),
            encoding="utf-8",
        )

        modified, changes = update_mcp_json(tmp_path)

        config = json.loads(mcp_json.read_text(encoding="utf-8"))
        assert modified is True
        assert changes["removed"] == ["backlog"]
        assert "backlog" not in config["mcpServers"]
        assert config["mcpServers"]["custom"] == {"command": "mine"}
        assert config["_notes"] == "keep", "other top-level keys must survive"

    def test_shipped_files_have_no_backlog_server(self) -> None:
        root = get_project_root()
        for path in (
            ".mcp.json",
            "templates/.mcp.json",
            "src/flowspec_cli/templates/.mcp.json",
        ):
            config = json.loads((root / path).read_text(encoding="utf-8"))
            assert "backlog" not in config["mcpServers"], path
        agents = [
            *(root / ".github/agents").glob("*.md"),
            *(root / "templates/.github/agents").glob("*.md"),
            *(root / "src/flowspec_cli/templates/.github/agents").glob("*.md"),
        ]
        assert agents, "No agent files found"
        for agent in agents:
            content = agent.read_text(encoding="utf-8")
            assert "mcp__backlog__" not in content, str(agent)
        for name, content in flowspec_cli.COPILOT_AGENT_TEMPLATES.items():
            assert "mcp__backlog__" not in content, name


class TestInstaller:
    @pytest.mark.parametrize("owner", ["npm", "pnpm"])
    def test_prefers_manager_that_owns_active_command(
        self, tmp_path: Path, owner: str
    ) -> None:
        if owner == "pnpm":
            active = tmp_path / "pnpm" / "backlog"
            active.parent.mkdir()
            active.touch()
        else:
            target = tmp_path / "lib" / "node_modules" / "backlog.md" / "cli.js"
            target.parent.mkdir(parents=True)
            target.touch()
            active = tmp_path / "backlog"
            active.symlink_to(target)

        with (
            patch("flowspec_cli.shutil.which", return_value=str(active)),
            patch(
                "flowspec_cli.get_available_package_managers",
                return_value=["pnpm", "npm"],
            ),
        ):
            assert detect_backlog_package_manager() == owner

    def test_defaults_when_not_installed(self) -> None:
        with (
            patch("flowspec_cli.shutil.which", return_value=None),
            patch("flowspec_cli.detect_package_manager", return_value="pnpm"),
        ):
            assert detect_backlog_package_manager() == "pnpm"

    def test_preferred_manager_runs_first(self) -> None:
        with (
            patch(
                "flowspec_cli.get_available_package_managers",
                return_value=["pnpm", "npm"],
            ),
            patch("flowspec_cli.subprocess.run") as mock_run,
        ):
            result = _run_npm_global_install("backlog.md", "2.0.6", preferred="npm")

        assert result[2] == "npm"
        assert mock_run.call_args.args[0][0] == "npm"

    def test_upgrade_reports_shadowed_copy_as_failure(self) -> None:
        with (
            patch(
                "flowspec_cli.check_backlog_installed_version", return_value="1.55.3"
            ),
            patch("flowspec_cli.get_npm_latest_version", return_value="2.0.6"),
            patch(
                "flowspec_cli._run_npm_global_install",
                return_value=(True, "ok", "pnpm"),
            ),
        ):
            success, message = _upgrade_backlog_md()

        assert success is False
        assert "1.55.3" in message

    @pytest.mark.parametrize(
        ("current", "target", "warns"),
        [
            ("1.55.3", "2.0.6", True),
            ("2.0.2", "2.0.6", False),
            ("1.50.1", "1.55.3", False),
            (None, "2.0.6", False),
        ],
    )
    def test_data_migration_warning(
        self,
        capsys: pytest.CaptureFixture[str],
        current: str | None,
        target: str,
        warns: bool,
    ) -> None:
        warn_if_backlog_data_migration(current, target)
        assert ("Warning" in capsys.readouterr().out) is warns

    def test_ci_pins_recommended_version(self) -> None:
        workflow = get_project_root() / ".github/workflows/backlog-flush.yml"
        pins = re.findall(r"backlog\.md@(\S+)", workflow.read_text(encoding="utf-8"))
        assert pins == [BACKLOG_RECOMMENDED_VERSION]


class TestBranchInstall:
    def test_builds_from_branch_name_with_slash(self, tmp_path: Path) -> None:
        # The stand-in applies the same version check as the real build script
        script = (
            "#!/usr/bin/env bash\n"
            "[[ $1 =~ ^v[0-9]+\\.[0-9]+\\.[0-9]+$ ]] || exit 1\n"
            "mkdir -p .genreleases\n"
            'echo ok > ".genreleases/flowspec-template-claude-sh-$1.zip"\n'
        )
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr(
                "repo-abc/.github/workflows/scripts/create-release-packages.sh", script
            )
        client = MagicMock()
        client.get.return_value = MagicMock(status_code=200, content=archive.getvalue())

        zip_path, _ = download_and_build_from_branch(
            "release/v1.0.0",
            "claude",
            script_type="sh",
            download_dir=tmp_path,
            verbose=False,
            client=client,
        )

        assert zip_path.exists(), f"Not built: {zip_path}"


class TestSpecKitSync:
    @pytest.mark.parametrize("base", ["templates", "src/flowspec_cli/templates"])
    def test_ported_content_ships_in_both_template_trees(self, base: str) -> None:
        root = get_project_root() / base
        plan = (root / "plan-template.md").read_text(encoding="utf-8")
        tasks = (root / "tasks-template.md").read_text(encoding="utf-8")
        assert "**Spec**: [spec.md](./spec.md)" in plan
        assert "`Entity.field`" in tasks
        assert "__SPECKIT_" not in plan + tasks
