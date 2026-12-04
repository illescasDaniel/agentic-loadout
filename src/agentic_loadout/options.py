from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .vendors import TOOLS

COMPONENTS = ("sdd", "memory", "docs", "agents", "coders", "worktree", "entire")
ALIASES = {"agemem": "memory"}  # loadout 0.6.x name; `--without agemem` keeps working


@dataclass
class Options:
    project: Path
    tools: list[str] = field(default_factory=lambda: ["claude"])
    with_coders: list[str] | None = None  # None: detect and confirm; [] with "coders" in `without`: skip
    without: frozenset[str] = frozenset()
    no_hooks: bool = False
    entire: bool = False  # Entire is opt-in (--with entire / --entire), or kept for a project that already uses it
    entire_upload_sessions: bool = False
    personal_settings: bool = False
    git_exclude: bool = False
    claude_compat: bool = False
    model: str | None = None
    global_scope: bool = False  # --global: `npx skills` and MCP servers user-wide (-g); instructions, agents and memory stay in the project
    dry_run: bool = False
    no_input: bool = False
    yes: bool = False
    allow_brew: bool = False
    force: bool = False

    def wants(self, component: str) -> bool:
        if component == "entire":
            return self.entire and "entire" not in self.without
        return component not in self.without

    @property
    def hide(self) -> bool:
        """Keep the files this run creates out of git (personal mode implies it)."""
        return self.personal_settings or self.git_exclude

    def selected(self) -> list[str]:
        return [t for t in TOOLS if t in self.tools]
