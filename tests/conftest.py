import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from agentic_loadout import pins, runners
from agentic_loadout.brew import System
from agentic_loadout.options import Options
from agentic_loadout.ui import Prompter


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "AGENTS.md").write_bytes(b"# mine\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "-c", "user.email=a@b", "-c", "user.name=x", "commit", "-qm", "init"], check=True)
    return tmp_path


def make_system(system="Linux", binaries=(), brew_prefix="/opt/homebrew", brew_ok=True, entire_version="0.13.2"):
    calls = []

    def run(cmd):
        calls.append(list(cmd))
        if list(cmd) == ["brew", "--prefix"]:
            return subprocess.CompletedProcess(cmd, 0, brew_prefix + "\n", "")
        if list(cmd) == ["entire", "--version"]:
            return subprocess.CompletedProcess(cmd, 0, f"Entire CLI {entire_version}\nGo version: go1.27.3\nOS/Arch: linux/amd64\n", "")
        return subprocess.CompletedProcess(cmd, 0 if brew_ok else 1, "", "boom")

    return System(system=lambda: system, which=lambda name: f"/usr/bin/{name}" if name in binaries else None, run=run), calls


def prompter(*answers, **kw):
    given = list(answers)
    asked = []

    def fake_input(question):
        asked.append(question)
        return given.pop(0) if given else ""

    p = Prompter(input_fn=fake_input, **kw)
    p.asked = asked
    return p


def _mcps_flag(cmd, prefix):
    return next(part[len(prefix):] for part in cmd if part.startswith(prefix))


def _fake_mcps_add(cmd, cwd):
    """Stands in for `npx @danielxir96/mcps add`: writes the server for each `-a` agent the way mcps does (project files,
    or the user-wide ones under $HOME with -g) and keeps an existing entry that differs, exiting 1 as mcps does."""
    name, command = _mcps_flag(cmd, "--name="), _mcps_flag(cmd, "--command=")
    args = [part[len("--arg="):] for part in cmd if part.startswith("--arg=")]
    env = dict(part[len("--env="):].split("=", 1) for part in cmd if part.startswith("--env="))
    spec = {"command": command, "args": args, **({"env": env} if env else {})}
    home = Path(os.environ["HOME"]) if "-g" in cmd else None
    lines, skipped = [], False
    for agent in [cmd[i + 1] for i, part in enumerate(cmd) if part == "-a"]:
        if agent == "codex":
            path = (home or cwd) / ".codex/config.toml"
            text = path.read_text() if path.exists() else ""
            existing = tomllib.loads(text).get("mcp_servers", {}).get(name)
            if existing is None:
                table = f"[mcp_servers.{name}]\ncommand = {json.dumps(command)}\nargs = {json.dumps(args)}\n"
                if env:
                    table += f"[mcp_servers.{name}.env]\n" + "".join(f"{k} = {json.dumps(v)}\n" for k, v in env.items())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text((text.rstrip("\n") + "\n\n" if text.strip() else "") + table)
                status = "written"
            else:
                status = "unchanged" if existing.get("command") == command and existing.get("args") == args else "skipped"
        else:
            path = (home / ".claude.json" if home and agent == "claude-code" else
                    (home or cwd) / (".cursor/mcp.json" if agent == "cursor" else ".mcp.json"))
            try:
                data = json.loads(path.read_text()) if path.exists() else {}
            except ValueError as exc:
                return subprocess.CompletedProcess(cmd, 1, "", f"error: {path} is not valid JSON ({exc})")
            servers = data.setdefault("mcpServers", {})
            if name not in servers:
                servers[name] = spec
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data, indent=2) + "\n")
                status = "written"
            else:
                status = "unchanged" if servers[name] == spec else "skipped"
        skipped = skipped or status == "skipped"
        lines.append(f"{agent}: {status}" + (" (Existing entry differs)" if status == "skipped" else ""))
    return subprocess.CompletedProcess(cmd, 1 if skipped else 0, "\n".join(lines), "")


class FakeExecutor:
    """Stands in for npx (skills and mcps): records the command and writes the files the real CLIs would. With -g the
    user-wide folders under $HOME are used, never the real home."""

    def __init__(self):
        self.calls = []

    def __call__(self, cmd, cwd, env):
        self.calls.append((list(cmd), env))
        if pins.MCPS in cmd:
            return _fake_mcps_add(cmd, cwd)
        root = Path(os.environ["HOME"]) if "-g" in cmd else cwd
        if "remove" in cmd:
            for folder in (".claude/skills", ".agents/skills"):
                shutil.rmtree(cwd / folder / cmd[cmd.index("remove") + 1], ignore_errors=True)
        elif "add" in cmd:
            source = next(part for part in cmd if "#" in part)
            name = cmd[cmd.index("-s") + 1] if "-s" in cmd else (
                pins.WORKTREE_SKILL_NAME if source.startswith(pins.WORKTREE_SKILL) else pins.SDD_SKILL_NAME)
            for folder in (".claude/skills", ".agents/skills"):
                skill = root / folder / name
                skill.mkdir(parents=True, exist_ok=True)
                (skill / "SKILL.md").write_text("x")
            if name == pins.SDD_SKILL_NAME:
                (root / ".claude/skills" / name / "agents").mkdir(exist_ok=True)
                (root / ".claude/skills" / name / "agents/code-grader.md").write_bytes(
                    "# Grader body\n".encode())
            if "-g" not in cmd:
                (cwd / "skills-lock.json").write_text("{}")
        return subprocess.CompletedProcess(cmd, 0, "", "")


@pytest.fixture(autouse=True)
def fake_npx(monkeypatch, tmp_path: Path):
    """No test runs the real npx or mcps: unless a test passes its own executor, this one stands in. $HOME is an empty
    temporary folder for every test, so user-wide config is never read from or written to the real home."""
    fake_home = str(tmp_path / "home")
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", fake_home)
    monkeypatch.setenv("USERPROFILE", fake_home)  # Path.home() reads this on Windows
    fake = FakeExecutor()
    monkeypatch.setattr(runners, "default_executor", fake)
    return fake


@pytest.fixture
def home(fake_npx) -> Path:
    """The test's $HOME (empty to start), where --global writes land."""
    return Path(os.environ["HOME"])


@pytest.fixture
def opts(repo):
    return Options(project=repo, tools=["claude"], no_input=True, yes=True)
