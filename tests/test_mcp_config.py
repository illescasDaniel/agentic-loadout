import pytest

from agentic_loadout import pins
from agentic_loadout.options import Options
from agentic_loadout.runners import mcps_command, run_mcps
from tests.conftest import FakeExecutor

SERVER = {"command": "uvx", "args": ["--from", "codenav-mcp>=0.2.1,<0.3", "codenav-mcp"], "env": {"A": "1"}}


def test_mcps_command_spells_out_the_server_and_pins_the_installer(tmp_path):
    cmd = mcps_command(Options(project=tmp_path), "illescasDaniel/codenav-mcp", "codenav", SERVER, ["claude", "codex"])
    assert cmd == ["npx", "-y", pins.MCPS, "add", "illescasDaniel/codenav-mcp", "--name=codenav", "--command=uvx",
                   "--arg=--from", "--arg=codenav-mcp>=0.2.1,<0.3", "--arg=codenav-mcp", "--env=A=1",
                   "-a", "claude-code", "-a", "codex", "-y"]


def test_mcps_command_is_user_wide_only_with_global(tmp_path):
    assert "-g" not in mcps_command(Options(project=tmp_path), "o/r", "x", SERVER, ["cursor"])
    assert mcps_command(Options(project=tmp_path, global_scope=True), "o/r", "x", SERVER, ["cursor"])[-2:] == ["-y", "-g"]


def test_dry_run_prints_the_command_and_runs_nothing(tmp_path):
    executor, lines = FakeExecutor(), []
    cmd = mcps_command(Options(project=tmp_path), "o/r", "x", SERVER, ["cursor"])
    assert run_mcps(cmd, Options(project=tmp_path, dry_run=True), executor, lines.append) == []
    assert executor.calls == [] and any("would run" in line for line in lines)


def test_existing_entry_that_differs_is_kept_and_reported_not_fatal(tmp_path):
    (tmp_path / ".mcp.json").write_text('{"mcpServers": {"codenav": {"command": "mine"}}}')
    opts = Options(project=tmp_path, tools=["claude"])
    cmd = mcps_command(opts, "o/r", "codenav", SERVER, ["claude"])
    skipped = run_mcps(cmd, opts, FakeExecutor(), lambda line: None)
    assert skipped and "claude-code: skipped" in skipped[0]
    assert '"command": "mine"' in (tmp_path / ".mcp.json").read_text()


def test_any_other_failure_stops_the_install(tmp_path):
    def failing(cmd, cwd, env):
        import subprocess
        return subprocess.CompletedProcess(cmd, 1, "", "mcps: Missing launch runtime: uvx")

    opts = Options(project=tmp_path)
    with pytest.raises(SystemExit, match="Missing launch runtime"):
        run_mcps(mcps_command(opts, "o/r", "x", SERVER, ["claude"]), opts, failing, lambda line: None)
