"""The external installers agentic-loadout hands work to. Each one is a pure "build the command" function plus a thin
executor, so `--dry-run` can print exactly what would run and tests can check the command lines."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from . import pins
from .options import Options

# agentic-loadout client -> the agent name `npx skills` and `mcps` use
AGENT_NAMES = {"claude": "claude-code", "cursor": "cursor", "codex": "codex"}
Executor = Callable[[Sequence[str], Path, dict[str, str]], subprocess.CompletedProcess]


def skills_command(opts: Options, repo: str = pins.SDD_SKILL, ref: str = pins.SDD_SKILL_REF, skill: str | None = None) -> list[str]:
    cmd = ["npx", "-y", pins.SKILLS, "add", f"{repo}#{ref}"]
    if skill:  # for repos that hold several skills: install only this one
        cmd += ["-s", skill]
    for tool in opts.selected():
        cmd += ["-a", AGENT_NAMES[tool]]
    # --copy: no symlink may point outside the project. -g (user-wide) only with --global.
    return [*cmd, "-y", "--copy", *(["-g"] if opts.global_scope else [])]


def skills_remove_command(skill: str) -> list[str]:
    """Removes the skill from every agent folder of this project and from skills-lock.json (project scope only)."""
    return ["npx", "-y", pins.SKILLS, "remove", skill, "-y"]


def skills_env() -> dict[str, str]:
    return {"DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"}


def default_executor(cmd: Sequence[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(list(cmd), cwd=cwd, env={**os.environ, **env}, capture_output=True, text=True, check=False)


def run(cmd: Sequence[str], opts: Options, executor: Executor, log: Callable[[str], None], env: dict[str, str] | None = None) -> None:
    shown = " ".join(cmd)
    if opts.dry_run:
        log(f"  would run  {shown}")
        return
    log(f"  running    {shown}")
    result = executor(cmd, opts.project, env or {})
    if result.returncode != 0:
        tail = ((result.stderr or "") + (result.stdout or "")).strip()[-600:]
        raise SystemExit(f"error: `{shown}` failed (exit {result.returncode}).\n{tail}")


def mcps_command(opts: Options, repo: str, name: str, server: dict, tools: list[str]) -> list[str]:
    """`mcps add` with the server spelled out (its command, arguments and environment), so the pins in pins.py are used
    instead of whatever the repository's metadata resolves to. Project files by default; -g writes the user-wide ones."""
    cmd = ["npx", "-y", pins.MCPS, "add", repo, f"--name={name}", f"--command={server['command']}"]
    cmd += [f"--arg={arg}" for arg in server.get("args", [])]
    cmd += [f"--env={key}={value}" for key, value in server.get("env", {}).items()]
    for tool in tools:
        cmd += ["-a", AGENT_NAMES[tool]]
    return [*cmd, "-y", *(["-g"] if opts.global_scope else [])]


def run_mcps(cmd: Sequence[str], opts: Options, executor: Executor, log: Callable[[str], None]) -> list[str]:
    """Run one `mcps add`. An existing entry that differs from the shipped one is kept (mcps exits 1 for it): returns
    those skipped lines so the caller can warn. Any other failure stops the install."""
    shown = " ".join(cmd)
    if opts.dry_run:
        log(f"  would run  {shown}")
        return []
    log(f"  running    {shown}")
    result = executor(cmd, opts.project, {})
    output = ((result.stdout or "") + (result.stderr or "")).strip()
    if result.returncode == 0:
        return []
    skipped = [line.strip() for line in output.splitlines() if "skipped" in line and "Existing entry differs" in line]
    if skipped:
        return skipped
    raise SystemExit(f"error: `{shown}` failed (exit {result.returncode}).\n{output[-600:]}")
