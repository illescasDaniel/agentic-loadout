import json
import shutil
import tomllib

import pytest
import yaml

from tests.test_install import full, run_coders


@pytest.fixture
def go_available(monkeypatch):
    """Configuration tests do not require an actual Go toolchain on the runner."""
    from agentic_loadout import install, preflight

    def check_with_go(opts, coder_keys):
        return preflight.check(opts, coder_keys, which=lambda name: "/test/go" if name == "go" else shutil.which(name))

    monkeypatch.setattr(install, "check", check_with_go)


def test_install_tiers_for_all_clients_and_preserve_customizations(repo):
    opts = dict(tools=("claude", "cursor", "codex"), with_coders=["python"],
                without=frozenset({"memory", "docs", "sdd", "worktree"}))
    code, output = full(repo, **opts)
    assert code == 0, output
    claude = (repo / ".claude/agents/coder-python-small.md").read_text()
    front = yaml.safe_load(claude.split("---", 2)[1])
    assert front["model"] == "inherit" and "effort" not in front
    assert "mcp__codenav__rename_symbol" in front["tools"]
    codex = tomllib.loads((repo / ".codex/agents/coder-python-small.toml").read_text())
    assert "model" not in codex and "model_reasoning_effort" not in codex
    reviewer = tomllib.loads((repo / ".codex/agents/code-reviewer.toml").read_text())
    assert "model" not in reviewer and reviewer["developer_instructions"].startswith("You are read-only")
    cursor = yaml.safe_load((repo / ".cursor/agents/code-reviewer.md").read_text().split("---", 2)[1])
    assert cursor["readonly"] and cursor["model"] == "inherit"
    assert "coder-python-small" in (repo / "AGENTS.md").read_text()
    assert len(json.loads((repo / ".mcp.json").read_text())["mcpServers"]) == 1
    custom = repo / ".claude/agents/coder-python.md"
    custom.write_text("custom\n")
    (repo / ".claude/agents/coder-python-small.md").unlink()
    code, output = full(repo, **opts)
    assert code == 0 and custom.read_text() == "custom\n" and "skipped" in output
    assert (repo / ".claude/agents/coder-python-small.md").exists()
    code, output = full(repo, **opts, force=True)
    assert code == 0 and custom.read_text() != "custom\n"


def test_small_coders_inherit_model_and_effort(repo):
    code, output = full(repo, tools=("claude", "codex"), with_coders=["python", "typescript", "swift"],
                        without=frozenset({"memory", "docs", "sdd", "worktree"}))
    assert code == 0, output
    for name in ("coder-small", "coder-python-small", "coder-typescript-small", "coder-swift-small"):
        claude = yaml.safe_load((repo / f".claude/agents/{name}.md").read_text().split("---", 2)[1])
        codex = tomllib.loads((repo / f".codex/agents/{name}.toml").read_text())
        assert (claude["model"], claude.get("effort")) == ("inherit", None)
        assert (codex.get("model"), codex.get("model_reasoning_effort")) == (None, None)


def test_standalone_coder_and_without_agents(repo):
    code, output = run_coders(repo, ["python"])
    assert code == 0, output
    assert (repo / ".claude/agents/coder-python-small.md").exists()
    assert (repo / ".claude/agents/code-reviewer.md").exists()
    assert not (repo / ".claude/agents/coder-small.md").exists()
    assert "delegation-tiers.md" in (repo / "AGENTS.md").read_text()
    code, output = full(repo, with_coders=["python"], without=frozenset({"agents", "sdd", "memory", "docs", "worktree"}))
    assert code == 0, output
    assert not (repo / ".claude/agents/coder-small.md").exists()


def test_dry_run_does_not_install_tiers(repo):
    code, output = full(repo, with_coders=["python"], dry_run=True,
                        without=frozenset({"sdd", "memory", "docs", "worktree"}))
    assert code == 0 and "coder-python-small" in output
    assert not (repo / ".claude").exists()


def test_existing_agent_outputs_match_baseline(repo):
    import hashlib
    from pathlib import Path

    code, output = full(repo, tools=("claude", "cursor", "codex"), with_coders=["python"],
                        without=frozenset({"memory", "docs", "sdd", "worktree"}))
    assert code == 0, output
    baseline = json.loads((Path(__file__).parent / "baseline-agent-hashes.json").read_text())
    for path, digest in baseline.items():
        assert hashlib.sha256((repo / path).read_bytes()).hexdigest() == digest, path


def test_go_coder_installs_both_tiers_and_navigation_for_all_clients(repo, go_available):
    from agentic_loadout import pins

    code, output = run_coders(repo, ["go"], tools=("claude", "cursor", "codex"))
    assert code == 0, output
    claude = yaml.safe_load((repo / ".claude/agents/coder-go-small.md").read_text().split("---", 2)[1])
    assert claude["model"] == "inherit" and "mcp__codenav-go__rename_symbol" in claude["tools"]
    assert (repo / ".claude/agents/coder-go.md").exists()
    codex = tomllib.loads((repo / ".codex/agents/coder-go-small.toml").read_text())
    assert "model" not in codex and "model_reasoning_effort" not in codex
    assert (repo / ".codex/agents/coder-go.toml").exists()
    server = tomllib.loads((repo / ".codex/config.toml").read_text())["mcp_servers"]["codenav-go"]
    assert server["args"] == ["run", pins.CODENAV_GO_SPEC] and server["startup_timeout_sec"] == 60
    assert json.loads((repo / ".mcp.json").read_text())["mcpServers"]["codenav-go"]["command"] == "go"
    cursor = json.loads((repo / ".cursor/mcp.json").read_text())["mcpServers"]["codenav-go"]
    assert cursor["env"]["CODENAV_GO_MCP_WORKSPACE"] == "${workspaceFolder}"
    assert "coder-go-small" in (repo / "AGENTS.md").read_text()
    assert "downloads the public MCP" in output


def test_go_rerun_migrates_only_the_wip_launcher_and_preserves_environment(repo, go_available):
    from agentic_loadout import pins
    from agentic_loadout.mcp_config import LEGACY_GO_BINARY

    (repo / ".codex").mkdir()
    (repo / ".codex/config.toml").write_text(
        f'[mcp_servers.codenav-go]\ncommand = "{LEGACY_GO_BINARY}"\n'
        'env = { CODENAV_GO_MCP_BUILD_FLAGS = "-tags=gtk3" }\n')
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"codenav-go": {
        "command": LEGACY_GO_BINARY, "env": {"CODENAV_GO_MCP_BUILD_FLAGS": "-tags=gtk3"}}}}))
    before = (repo / ".codex/config.toml").read_bytes()
    code, output = run_coders(repo, ["go"], tools=("claude", "codex"), dry_run=True)
    assert code == 0, output
    assert (repo / ".codex/config.toml").read_bytes() == before
    code, output = run_coders(repo, ["go"], tools=("claude", "codex"))
    assert code == 0, output
    codex = tomllib.loads((repo / ".codex/config.toml").read_text())["mcp_servers"]["codenav-go"]
    claude = json.loads((repo / ".mcp.json").read_text())["mcpServers"]["codenav-go"]
    for config in (codex, claude):
        assert config["command"] == "go" and config["args"] == ["run", pins.CODENAV_GO_SPEC]
        assert config["env"]["CODENAV_GO_MCP_BUILD_FLAGS"] == "-tags=gtk3"
    assert codex["startup_timeout_sec"] == 60
    code, output = run_coders(repo, ["go"], tools=("claude", "codex"))
    assert code == 0 and "migrated WIP" not in output


def test_go_rerun_preserves_custom_mcp_launcher(repo, go_available):
    (repo / ".mcp.json").write_text(json.dumps({"mcpServers": {"codenav-go": {"command": "/custom/go-server"}}}))
    code, output = run_coders(repo, ["go"])
    assert code == 0, output
    assert json.loads((repo / ".mcp.json").read_text())["mcpServers"]["codenav-go"] == {"command": "/custom/go-server"}


def test_go_migration_preserves_windows_line_endings(repo, go_available):
    from agentic_loadout.mcp_config import LEGACY_GO_BINARY

    (repo / ".codex").mkdir()
    path = repo / ".codex/config.toml"
    path.write_bytes((f'[mcp_servers.codenav-go]\r\ncommand = "{LEGACY_GO_BINARY}"\r\n'
                      'env = { CODENAV_GO_MCP_BUILD_FLAGS = "-tags=gtk3" }\r\n').encode())
    code, output = run_coders(repo, ["go"], tools=("codex",))
    assert code == 0, output
    data = path.read_bytes()
    assert b'command = "go"\r\nargs = [' in data
    assert b"\n" not in data.replace(b"\r\n", b"")
    server = tomllib.loads(data.decode())["mcp_servers"]["codenav-go"]
    assert server["env"]["CODENAV_GO_MCP_BUILD_FLAGS"] == "-tags=gtk3"


@pytest.mark.parametrize("timeout", ["startup_timeout_sec = 90", "startup_timeout_ms = 90000"])
def test_go_migration_preserves_custom_codex_startup_timeout(repo, timeout, go_available):
    from agentic_loadout.mcp_config import LEGACY_GO_BINARY

    (repo / ".codex").mkdir()
    (repo / ".codex/config.toml").write_text(f'[mcp_servers.codenav-go]\ncommand = "{LEGACY_GO_BINARY}"\n{timeout}\n')
    code, output = run_coders(repo, ["go"], tools=("codex",))
    assert code == 0, output
    server = tomllib.loads((repo / ".codex/config.toml").read_text())["mcp_servers"]["codenav-go"]
    assert server["command"] == "go" and server[timeout.split(" = ")[0]] == int(timeout.split(" = ")[1])
    assert not ("startup_timeout_ms" in server and "startup_timeout_sec" in server)


def test_only_architect_pins_a_model_and_other_subagents_inherit(repo):
    code, output = full(repo, tools=("claude", "cursor", "codex"), with_coders=["python"],
                        without=frozenset({"memory", "docs", "sdd", "worktree"}))
    assert code == 0, output
    pinned = {}
    for tool, folder, suffix in (("claude", ".claude/agents", ".md"), ("cursor", ".cursor/agents", ".md"),
                                 ("codex", ".codex/agents", ".toml")):
        for path in (repo / folder).glob(f"*{suffix}"):
            if suffix == ".toml":
                data = tomllib.loads(path.read_text())
            else:
                data = yaml.safe_load(path.read_text().split("---", 2)[1])
            if data.get("model") not in (None, "inherit"):
                pinned.setdefault(path.stem, {})[tool] = data["model"]
    assert pinned == {"architect": {"claude": "opus", "cursor": "gpt-6.1-sol", "codex": "gpt-6.1-sol"}}


def test_code_grader_gets_opus_equivalent_on_each_client():
    from agentic_loadout.vendors import convert_agent

    source = b"---\nname: code-grader\ndescription: Grader.\nmodel: opus\neffort: high\n---\nBody\n"
    assert yaml.safe_load(convert_agent("cursor", source).decode().split("---", 2)[1])["model"] == "gpt-6.1-sol"
    assert tomllib.loads(convert_agent("codex", source).decode())["model"] == "gpt-6.1-sol"


def test_architect_and_utility_use_medium_effort(repo):
    code, output = full(repo, tools=("claude", "codex"), without=frozenset({"memory", "docs", "sdd", "worktree"}))
    assert code == 0, output
    for name in ("architect", "utility"):
        claude = yaml.safe_load((repo / f".claude/agents/{name}.md").read_text().split("---", 2)[1])
        assert claude["effort"] == "medium"
        codex = tomllib.loads((repo / f".codex/agents/{name}.toml").read_text())
        assert codex["model_reasoning_effort"] == "medium"
