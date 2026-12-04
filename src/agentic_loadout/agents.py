"""The subagents: generic ones from the shipped assets, the code-grader from the installed sdd skill, and the shared
workflow file. Agents are authored in Claude Code's format and converted for Cursor and Codex."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

from . import pins
from .files import Ctx, write_bytes
from .vendors import VENDORS, _split, agent_filename, convert_agent, workflow_path

ASSETS = Path(__file__).parent / "assets"
SKILL_DIRS = (".claude/skills", ".agents/skills", ".cursor/skills", ".codex/skills")


def write_agent(ctx: Ctx, tools: list[str], name: str, claude_format: bytes) -> None:
    for tool in tools:
        dest = ctx.project / VENDORS[tool].agents_dir / agent_filename(tool, name)
        try:
            data = convert_agent(tool, claude_format)
            if tool == "codex":
                fields = tomllib.loads(data.decode("utf-8"))
                if not all(isinstance(fields.get(k), str) and fields[k].strip()
                           for k in ("name", "description", "developer_instructions")):
                    raise ValueError("agent needs a name, description and developer_instructions")
        except (ValueError, yaml.YAMLError) as exc:
            raise SystemExit(f"error: cannot generate agent {dest}: {exc}") from exc
        write_bytes(ctx, dest, data)


def without_memory(source: str) -> str:
    """Drop the sentences that point a subagent at `memory/` (used with --without memory)."""
    source = re.sub(r"(?m)^- If the project has `memory/MEMORY\.md`.*\n(?:  .*\n)*", "", source)
    return re.sub(r"If the project has `memory/notes/`.*?before editing\. ", "", source, flags=re.DOTALL)


def installed_grader_body(project: Path, global_scope: bool = False) -> str | None:
    """Body of the code-grader that ships inside the installed sdd skill, so the two can't drift. With --global the skill
    lives in the user's skill folders, so those are searched too (after the project's)."""
    roots = [project] + ([Path.home()] if global_scope else [])
    for root in roots:
        for folder in SKILL_DIRS:
            path = root / folder / pins.SDD_SKILL_NAME / "agents" / "code-grader.md"
            if path.is_file():
                text = path.read_text(encoding="utf-8")
                return _split(text)[1] if text.startswith("---\n") else text
    return None


def grader_bytes(ctx: Ctx, memory: bool, global_scope: bool = False) -> bytes | None:
    body = installed_grader_body(ctx.project, global_scope)
    if body is None:
        if ctx.dry_run:
            ctx.log("would use", "code-grader", f"body from the installed {pins.SDD_SKILL_NAME} skill")
            return None
        raise SystemExit(f"error: the {pins.SDD_SKILL_NAME} skill (agents/code-grader.md) was not found; "
                         "re-run, or use --without sdd")
    body = body.replace("[qa-tester.md](qa-tester.md)", "the sdd-html-feature skill’s agents/qa-tester.md")
    body = body.replace("as in qa-tester.md", "as in the sdd-html-feature QA tester instructions")
    head = (ASSETS / "agents" / "code-grader.head.md").read_text(encoding="utf-8")
    head = head if memory else without_memory(head)
    return (head + body).encode("utf-8")


def install_agents(ctx: Ctx, tools: list[str], sdd: bool, memory: bool, global_scope: bool = False) -> None:
    for agent in sorted((ASSETS / "agents").glob("*.md")):
        if agent.name.endswith(".head.md"):
            continue
        text = agent.read_text(encoding="utf-8")
        write_agent(ctx, tools, agent.stem, (text if memory else without_memory(text)).encode("utf-8"))
    if sdd:
        grader = grader_bytes(ctx, memory, global_scope)
        if grader is not None:
            write_agent(ctx, tools, "code-grader", grader)
    workflow = (ASSETS / "development-workflow.md").read_text(encoding="utf-8")
    write_bytes(ctx, ctx.project / workflow_path(tools), workflow.encode("utf-8"))


def install_tier_agents(ctx: Ctx, tools: list[str], memory: bool, generic: bool, reviewer: bool) -> None:
    """Install shared tier guidance and the agents required by installed coders."""
    if generic:
        fields, body = _split((ASSETS / "agents" / "coder.md").read_text(encoding="utf-8"))
        fields.update(name="coder-small", description="Bounded-work implementation engineer for well-specified work.")
        supplement = (ASSETS / "agents" / "tiers" / "coder-small.supplement.md").read_text(encoding="utf-8")
        source = "---\n" + yaml.safe_dump(fields, sort_keys=False, allow_unicode=True) + "---\n" + body + "\n" + supplement
        write_agent(ctx, tools, "coder-small", (source if memory else without_memory(source)).encode())
    if reviewer:
        source = (ASSETS / "agents" / "tiers" / "code-reviewer.md").read_text(encoding="utf-8")
        write_agent(ctx, tools, "code-reviewer", (source if memory else without_memory(source)).encode())
        write_bytes(ctx, ctx.project / ".agents/delegation-tiers.md",
                    (ASSETS / "templates" / "small-delegation.md").read_bytes())
        ctx.note("Small coders and an independent reviewer are available; model access varies by client and account. "
                 "Cursor may fall back to a different model; verify the model used.")
