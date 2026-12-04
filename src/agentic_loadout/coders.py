"""Language coders. A coder is one unit: the `coder-<lang>` subagent, the language's code-navigation MCP server and a
routing rule in the instruction file. They are always installed together, because without the subagent and its
instructions the agent doesn't use the MCP's tools.

This table is the only place to add a language.
"""

from __future__ import annotations

import json
import re
import textwrap
from dataclasses import dataclass
from pathlib import Path

import yaml

from . import pins, runners
from .agents import ASSETS, without_memory, write_agent
from .brew import SWIFT_BINARY, BrewPlan, System, plan_swift, run_plan, swift_binary_path
from .detect import detect_languages
from .files import Ctx
from .instructions import Section
from .mcp_config import ensure_codex_startup_timeout, mcp_file, migrate_legacy_go_server, servers_at, servers_in
from .options import Options
from .runners import AGENT_NAMES, Executor, mcps_command, run_mcps

CODEX_STARTUP_TIMEOUT_SEC = 60  # the first `go run` may download and compile the module
from .ui import Prompter
from .vendors import VENDORS, _split, agent_filename


@dataclass(frozen=True)
class Coder:
    key: str  # language: what the user types and detection returns
    agent: str  # file name under .claude/agents/
    label: str
    repo: str  # owner/repo the server comes from (for `mcps add`)
    extensions: str
    description: str
    server_key: str  # key in the MCP config; tool names are mcp__<server_key>__<tool>
    server: dict
    tools: tuple[str, ...]
    prerequisite: str
    fragment: str  # file under assets/templates/coders/

    @property
    def section(self) -> Section:
        paragraph = (
            f"Any task that adds, changes, renames, moves or deletes {self.extensions} code goes to "
            f"`{self.agent}` or `{self.agent}-small`, using the project's `{self.server_key}` MCP for navigation. "
            "Choose the tier for the task and developer preference. Split work spanning languages. "
            "Read `.agents/delegation-tiers.md` for selection, briefing and independent review."
        )
        return Section(self.agent, f"## {self.label} code goes to `{self.agent}` or `{self.agent}-small`\n\n"
                       + textwrap.fill(paragraph, width=120, break_on_hyphens=False))



PYTHON_TOOLS = (
    "symbol_info", "outline", "callers", "implementations", "search_symbol", "workspace", "hover", "definition",
    "references", "diagnostics", "edit", "edit_symbol", "rename_symbol", "change_signature", "move", "quick_fix",
    "verify_changes", "apply_edit", "undo_edit",
)
SWIFT_TOOLS = (
    "symbol_info", "references", "callers", "implementations", "type_at", "outline", "search_symbol", "hover",
    "definition", "diagnostics", "workspace", "verify", "affected_tests", "rename_symbol", "change_signature",
    "edit_symbol", "insert_member", "delete_symbol", "move_symbol", "add_conformance", "fix_diagnostics", "refactor",
    "apply_edit", "check_edit", "undo_edit",
)
TYPESCRIPT_TOOLS = (
    "symbol_info", "outline", "callers", "implementations", "search_symbol", "workspace", "hover", "definition",
    "references", "diagnostics", "css_var", "selector", "edit", "edit_symbol", "rename_symbol", "move", "quick_fix",
    "verify_changes", "apply_edit", "undo_edit",
)
GO_TOOLS = (
    "symbol_info", "outline", "callers", "implementations", "search_symbol", "workspace", "hover", "definition",
    "references", "diagnostics", "edit", "edit_symbol", "rename_symbol", "change_signature", "move", "quick_fix",
    "verify_changes", "apply_edit", "undo_edit",
)

CODERS = {
    c.key: c
    for c in (
        Coder(
            key="python",
            agent="coder-python",
            label="Python",
            repo="illescasDaniel/codenav-mcp",
            extensions="`.py`/`.pyi`",
            description=(
                "Implementation engineer for Python code, backed by the codenav MCP (type-checked navigation and "
                "refactoring). Use INSTEAD of `coder` for any task that adds, changes, renames, moves or deletes Python "
                "code (.py/.pyi): an architect plan step, SDD Phase 3 tests or Phase 4 implementation step, grader "
                "fixes, a bug with a known cause. Same contract as `coder`."
            ),
            server_key="codenav",
            server={"type": "stdio", "command": "uvx", "args": ["--from", pins.CODENAV_SPEC, "codenav-mcp"]},
            tools=PYTHON_TOOLS,
            prerequisite="needs uv and Python 3.11+ (codenav-mcp runs through uvx).",
            fragment="python.md",
        ),
        Coder(
            key="go",
            agent="coder-go",
            label="Go",
            repo="illescasDaniel/codenav-go-mcp",
            extensions="Go (`.go`)",
            description=(
                "Implementation engineer for Go code, backed by the codenav-go MCP (gopls navigation and "
                "type-checked refactoring). Use INSTEAD of `coder` for tasks that add, change, rename, move or "
                "delete Go code: an architect plan step, SDD Phase 3 tests or Phase 4 implementation, grader "
                "fixes, or a bug with a known cause. Same contract as `coder`."
            ),
            server_key="codenav-go",
            server={"type": "stdio", "command": "go", "args": ["run", pins.CODENAV_GO_SPEC]},
            tools=GO_TOOLS,
            prerequisite="needs Go and gopls; `go run` downloads the public MCP on first use.",
            fragment="go.md",
        ),
        Coder(
            key="swift",
            agent="coder-swift",
            label="Swift",
            repo="illescasDaniel/codenav-swift-mcp",
            extensions="Swift/Objective-C/C/C++ (`.swift`, `.m`, `.mm`, `.h`, `.c`, `.cpp`)",
            description=(
                "Implementation engineer for Swift code (also Objective-C, C and C++), backed by the codenav-swift MCP "
                "(compiler-aware navigation and refactoring). Use INSTEAD of `coder` for any task that adds, changes, "
                "renames, moves or deletes Swift or Objective-C code: an architect plan step, SDD Phase 3 tests or "
                "Phase 4 implementation step, grader fixes, a bug with a known cause. Same contract as `coder`."
            ),
            server_key="codenav-swift",
            server={"type": "stdio", "command": "codenav-swift-mcp", "env": {"CODENAV_SWIFT_WRITE": "1"}},
            tools=SWIFT_TOOLS,
            prerequisite="needs macOS 13+, a Swift toolchain and the codenav-swift-mcp binary (Homebrew).",
            fragment="swift.md",
        ),
        Coder(
            key="typescript",
            agent="coder-typescript",
            label="TypeScript",
            repo="illescasDaniel/webnav-ts-mcp",
            extensions="JavaScript/TypeScript/HTML/CSS (`.ts`, `.tsx`, `.js`, `.jsx`, `.html`, `.css`)",
            description=(
                "Implementation engineer for JavaScript, TypeScript, HTML and CSS code, backed by the webnav MCP "
                "(type-checked navigation and refactoring). Use INSTEAD of `coder` for any task that adds, changes, "
                "renames, moves or deletes such code: an architect plan step, SDD Phase 3 tests or Phase 4 "
                "implementation step, grader fixes, a bug with a known cause. Same contract as `coder`."
            ),
            server_key="webnav",
            server={"type": "stdio", "command": "npx", "args": [pins.WEBNAV_SPEC]},
            tools=TYPESCRIPT_TOOLS,
            prerequisite="needs Node.js 20+ (webnav-ts-mcp runs through npx).",
            fragment="typescript.md",
        ),
    )
}


def parse_languages(values: list[str]) -> list[str]:
    """`all`, or language names (a comma-separated list is fine). Unknown names are an error."""
    names = [n.strip().lower() for v in values for n in v.split(",") if n.strip()]
    if "all" in names:
        return list(CODERS)
    unknown = [n for n in names if n not in CODERS]
    if unknown:
        raise SystemExit(f"error: unknown language {', '.join(unknown)}; choose from {', '.join(CODERS)} or all")
    return [k for k in CODERS if k in names]


def agent_bytes(coder: Coder, memory: bool, small: bool = False) -> bytes:
    """The coder's agent file (Claude format): generic `coder.md` + the language's navigation section + MCP tools."""
    fields, body = _split((ASSETS / "agents" / "coder.md").read_text(encoding="utf-8"))
    body = body if memory else without_memory(body)
    builtin = ("Read", "Edit", "Write", "Glob", "Grep", "Bash")
    tools = ", ".join((*builtin, *(f"mcp__{coder.server_key}__{t}" for t in coder.tools)))
    fields = {k: v for k, v in fields.items() if k not in ("name", "description", "disallowedTools")}
    fields["tools"] = tools
    name = coder.agent + ("-small" if small else "")
    description = coder.description if not small else f"Bounded-work {coder.label} coder; uses the {coder.server_key} navigation MCP and requires independent review."
    head = f"name: {name}\ndescription: {json.dumps(description, ensure_ascii=False)}\n"
    head += yaml.safe_dump(fields, sort_keys=False, allow_unicode=True, width=120)
    section = (ASSETS / "templates" / "coders" / coder.fragment).read_text(encoding="utf-8").strip()
    body, count = re.subn(r"\n## Rules", f"\n{section}\n\n## Rules", body, count=1)
    if count != 1:
        raise SystemExit("error: assets/agents/coder.md has no '## Rules' heading to put the navigation section before")
    if small:
        body += "\n" + (ASSETS / "agents" / "tiers" / "coder-small.supplement.md").read_text(encoding="utf-8")
    return ("---\n" + head + "---\n" + body).encode("utf-8")


def server_for(coder: Coder, tool: str, project: Path, system: System) -> dict:
    server = json.loads(json.dumps(coder.server))
    if coder.key == "python" and (project / "src").is_dir():
        server["env"] = {"CODENAV_MCP_SOURCE_ROOT": "src"}
    if coder.key == "swift" and tool == "cursor":
        server["command"] = swift_binary_path(system)
    if coder.key == "go" and tool == "cursor":
        server["env"] = {"CODENAV_GO_MCP_WORKSPACE": "${workspaceFolder}"}
    return server


def status(ctx: Ctx, coder: Coder, tools: list[str]) -> str:
    """installed (agent + server for every selected tool), partial, or absent. The server counts when it is registered
    in the project or user-wide, so a later run never adds a second copy."""
    agents = [ctx.exists(ctx.project / VENDORS[t].agents_dir / agent_filename(t, coder.agent)) for t in tools]
    servers = [coder.server_key in servers_in(ctx, t) or coder.server_key in servers_at(ctx, mcp_file(ctx.project, t, True), t)
               for t in tools]
    found = agents + servers
    return "installed" if all(found) else "partial" if any(found) else "absent"


@dataclass
class CoderPlan:
    keys: list[str]
    brew: BrewPlan | None = None
    skipped_hint: str | None = None  # command to print when nothing was installed because we couldn't ask


def prepare(ctx: Ctx, opts: Options, prompter: Prompter, system: System, requested: list[str] | None) -> CoderPlan:
    """Decide which coders to install. All questions are asked here, before anything is written."""
    if not opts.wants("coders"):
        return CoderPlan([])
    if requested is not None:
        keys = list(requested)
    else:
        keys = []
        detected = detect_languages(opts.project)
        if not detected:
            ctx.log("coders", "-", "no Go, Python, TypeScript or Swift project files found; name a language with `agentic-loadout coders <language>`")
        for key in detected:
            coder = CODERS[key]
            current = status(ctx, coder, opts.selected())
            if current == "installed":
                ctx.log("installed", coder.agent, f"({coder.server_key} MCP already set up)")
                keys.append(key)  # Refresh managed routing and add missing tier agents on upgrade.
            elif prompter.confirm(f"Detected {coder.label}. Install `{coder.agent}` with the {coder.server_key} MCP?"):
                keys.append(key)
        declined = [k for k in detected if k not in keys and status(ctx, CODERS[k], opts.selected()) != "installed"]
        hint = None
        if declined:
            hint = "uvx --python 3.12 agentic-loadout coders " + " ".join(declined)
            ctx.note(f"Language coders not installed ({', '.join(declined)}). Install them any time with: {hint}")
        if not keys:
            return CoderPlan([], None, hint)
    plan = CoderPlan(keys)
    if "swift" in keys:
        plan.brew = plan_swift(opts.project, prompter, system, opts.allow_brew)
        for message in plan.brew.messages:
            ctx.note(message)
    return plan


def install_server(ctx: Ctx, opts: Options, coder: Coder, system: System, executor: Executor) -> None:
    """Register the coder's MCP server with `mcps`, in the project or user-wide (--global). The server is never registered
    in both places: when the other scope already has it, that tool is skipped with a warning. Tools whose config is
    identical share one call (Cursor's Go workspace variable and Swift binary path differ per client)."""
    groups: dict[str, tuple[dict, list[str]]] = {}
    for tool in opts.selected():
        server = server_for(coder, tool, opts.project, system)
        if coder.key == "go":
            migrate_legacy_go_server(ctx, tool, server)  # the WIP launcher of earlier loadout versions
        other = mcp_file(opts.project, tool, not opts.global_scope)
        if coder.server_key in servers_at(ctx, other, tool):
            ctx.warn(f"{coder.server_key} is already registered for {tool} in {other}; it was not added again in the "
                     f"{'user-wide' if opts.global_scope else 'project'} scope so it is not registered twice. Remove one copy with "
                     f"`npx @danielxir96/mcps remove {coder.server_key} -a {AGENT_NAMES[tool]}`"
                     f"{' -g' if not opts.global_scope else ''}, then re-run.")
            continue
        groups.setdefault(json.dumps(server, sort_keys=True), (server, []))[1].append(tool)
    for server, tools in groups.values():
        for tool in tools:  # earlier writes to these files must reach disk before mcps edits them
            ctx.flush(mcp_file(opts.project, tool, opts.global_scope))
        cmd = mcps_command(opts, coder.repo, coder.server_key, server, tools)
        for line in run_mcps(cmd, opts, executor, ctx.lines.append):
            ctx.warn(f"{coder.server_key}: kept the existing entry, which differs from the shipped one ({line}). "
                     "Replace it by re-running `mcps add` with `--overwrite`, or edit it yourself.")
        if coder.key == "go" and "codex" in tools:
            ensure_codex_startup_timeout(ctx, mcp_file(opts.project, "codex", opts.global_scope), coder.server_key,
                                         server["command"], server["args"], CODEX_STARTUP_TIMEOUT_SEC)


def install(ctx: Ctx, opts: Options, plan: CoderPlan, system: System, memory: bool, executor: Executor | None = None) -> list[Section]:
    """Write the agents and MCP servers; returns the routing-rule sections for the instruction file."""
    sections = []
    executor = executor or runners.default_executor
    if plan.brew is not None and (plan.brew.install_binary or plan.brew.install_xcode_build_server):
        if ctx.dry_run:
            ctx.log("would run", "brew install", " ".join(f for f, on in ((pins.SWIFT_BREW_FORMULA, plan.brew.install_binary),
                    (pins.XCODE_BUILD_SERVER_FORMULA, plan.brew.install_xcode_build_server)) if on))
        else:
            for error in run_plan(plan.brew, system, ctx.lines.append):  # first: mcps needs the Swift binary to exist
                ctx.warn(error)
    for key in plan.keys:
        coder = CODERS[key]
        write_agent(ctx, opts.selected(), coder.agent, agent_bytes(coder, memory))
        write_agent(ctx, opts.selected(), coder.agent + "-small", agent_bytes(coder, memory, small=True))
        if key == "swift" and not ctx.dry_run and system.which(SWIFT_BINARY) is None:
            ctx.warn(f"{SWIFT_BINARY} is not installed, so the {coder.server_key} MCP was not registered. Install it (macOS, "
                     "Homebrew) and run `agentic-loadout coders swift` again.")
        else:
            install_server(ctx, opts, coder, system, executor)
        sections.append(coder.section)
        ctx.note(f"{coder.agent}: {coder.prerequisite}")
    return sections


def list_coders(ctx: Ctx, opts: Options) -> str:
    detected = detect_languages(opts.project)
    rows = [f"  {'language':<11} {'coder':<18} {'MCP':<14} {'detected':<9} {'state':<10} small"]
    for key, coder in CODERS.items():
        rows.append(f"  {key:<11} {coder.agent:<18} {coder.server_key:<14} {'yes' if key in detected else 'no':<9} "
                    f"{status(ctx, coder, opts.selected()):<10} "
                    + ("installed" if all(ctx.exists(ctx.project / VENDORS[t].agents_dir / agent_filename(t, coder.agent + "-small")) for t in opts.selected()) else "missing"))
    return "\n".join(rows)
