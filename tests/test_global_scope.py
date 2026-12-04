"""--global: `npx skills` skills and MCP servers go user-wide; everything agentic-loadout writes stays in the project."""

import json
import shutil
import tomllib

import pytest

from agentic_loadout import install
from agentic_loadout.options import Options
from tests.conftest import make_system, prompter


def run(repo, **kw):
    lines = []
    opts = Options(project=repo, tools=["claude", "cursor", "codex"], yes=True, no_input=True, with_coders=["python"],
                   without=frozenset({"entire", "memory", "docs"}), **kw)
    code = install.run_install(opts, prompter(yes=True, no_input=True), make_system()[0], out=lines.append)
    return code, "\n".join(lines)


def npx_calls(fake):
    return [cmd for cmd, _env in fake.calls if "skills@1.7.4" in cmd or any(p.startswith("@danielxir96/mcps") for p in cmd)]


def test_default_install_is_project_scoped_and_never_touches_home(repo, home, fake_npx):
    code, out = run(repo)
    assert code == 0, out
    calls = npx_calls(fake_npx)
    assert calls and all("-g" not in cmd for cmd in calls)
    assert (repo / ".claude/skills/sdd-html-feature/SKILL.md").exists() or any("skills@1.7.4" in c for c in calls)
    assert (repo / ".mcp.json").exists() and not (home / ".claude.json").exists()
    assert list(home.iterdir()) == []


def test_global_puts_skills_and_mcp_servers_user_wide_and_the_rest_in_the_project(repo, home, fake_npx):
    code, out = run(repo, global_scope=True)
    assert code == 0, out
    calls = npx_calls(fake_npx)
    assert calls and all("-g" in cmd for cmd in calls), calls
    assert (home / ".claude/skills/sdd-html-feature/SKILL.md").is_file()
    assert (home / ".claude/skills/worktree/SKILL.md").is_file()
    assert not (repo / ".claude/skills/sdd-html-feature").exists()
    assert json.loads((home / ".claude.json").read_text())["mcpServers"]["codenav"]["command"] == "uvx"
    assert "codenav" in json.loads((home / ".cursor/mcp.json").read_text())["mcpServers"]
    assert "codenav" in tomllib.loads((home / ".codex/config.toml").read_text())["mcp_servers"]
    assert not (repo / ".mcp.json").exists() and not (repo / ".cursor/mcp.json").exists() and not (repo / ".codex/config.toml").exists()
    assert (repo / ".claude/agents/coder-python.md").is_file() and (repo / "AGENTS.md").is_file()
    assert "user-wide" in out


def test_global_grader_is_read_from_the_user_wide_sdd_skill(repo, home, fake_npx):
    code, out = run(repo, global_scope=True)
    assert code == 0, out
    assert "Grader body" in (repo / ".claude/agents/code-grader.md").read_text()


def test_global_dry_run_shows_the_user_wide_commands_and_writes_nothing(repo, home, fake_npx):
    code, out = run(repo, global_scope=True, dry_run=True)
    assert code == 0, out
    assert "would run" in out and " -g" in out
    assert list(home.iterdir()) == [] and fake_npx.calls == []


GO = pytest.mark.skipif(shutil.which("go") is None, reason="Go is not installed (the codex startup check runs `go` via preflight)")


def run_go(repo, **kw):
    lines = []
    opts = Options(project=repo, tools=["claude", "cursor", "codex"], yes=True, no_input=True, with_coders=["go"],
                   without=frozenset({"entire", "memory", "docs", "sdd", "worktree"}), **kw)
    code = install.run_install(opts, prompter(yes=True, no_input=True), make_system()[0], out=lines.append)
    return code, "\n".join(lines)


@GO
def test_codex_go_server_gets_the_startup_timeout_in_the_project(repo, home):
    code, out = run_go(repo)
    assert code == 0, out
    server = tomllib.loads((repo / ".codex/config.toml").read_text())["mcp_servers"]["codenav-go"]
    assert server["command"] == "go" and server["startup_timeout_sec"] == 60
    assert not (home / ".codex/config.toml").exists()


@GO
def test_codex_go_server_gets_the_startup_timeout_user_wide_with_global(repo, home):
    code, out = run_go(repo, global_scope=True)
    assert code == 0, out
    server = tomllib.loads((home / ".codex/config.toml").read_text())["mcp_servers"]["codenav-go"]
    assert server["startup_timeout_sec"] == 60
    assert not (repo / ".codex/config.toml").exists()


@GO
def test_a_codex_go_entry_the_user_changed_keeps_its_settings(repo, home):
    (repo / ".codex").mkdir()
    (repo / ".codex/config.toml").write_text('[mcp_servers.codenav-go]\ncommand = "/custom/go"\nargs = ["x"]\n')
    code, out = run_go(repo)
    assert code == 0, out
    server = tomllib.loads((repo / ".codex/config.toml").read_text())["mcp_servers"]["codenav-go"]
    assert server == {"command": "/custom/go", "args": ["x"]}


def test_global_install_does_not_add_a_server_that_is_already_in_the_project(repo, home):
    code, out = run(repo)
    assert code == 0, out
    code, out = run(repo, global_scope=True)
    assert code == 0, out
    assert "already registered for claude" in out and "not registered twice" in out
    assert not (home / ".claude.json").exists() or "codenav" not in json.loads((home / ".claude.json").read_text()).get("mcpServers", {})


def test_project_install_does_not_add_a_server_that_is_already_user_wide(repo, home):
    code, out = run(repo, global_scope=True)
    assert code == 0, out
    code, out = run(repo)
    assert code == 0, out
    assert "already registered for cursor" in out
    assert not (repo / ".cursor/mcp.json").exists() or "codenav" not in json.loads((repo / ".cursor/mcp.json").read_text()).get("mcpServers", {})


def test_a_server_registered_user_wide_counts_as_installed(repo, home):
    from agentic_loadout import coders
    from agentic_loadout.files import Ctx

    code, out = run(repo, global_scope=True)
    assert code == 0, out
    ctx = Ctx(repo)
    assert coders.status(ctx, coders.CODERS["python"], ["claude", "cursor", "codex"]) == "installed"
