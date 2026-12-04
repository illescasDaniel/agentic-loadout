# Changelog

## [0.9.1] - 2026-12-04

### Added
- `--global` (also for `coders`): installs the `npx skills` skills (sdd-html-feature, worktree) and the MCP servers
  user-wide (`-g`). Off by default. memory-1, docs-1, the subagents and the instruction files always stay in the project.
- Language coders' MCP servers are registered with [mcps](https://github.com/illescasDaniel/mcps) (`@danielxir96/mcps`,
  pinned in `pins.py`), which writes them for each selected client.

### Changed
- Node.js 22+ is needed for the MCP installer, so `npx` is checked for every language coder, not only TypeScript.
- The Swift coder is only registered when `codenav-swift-mcp` is on the PATH; Homebrew now runs before registration.
  Without the binary the agents are still written and a warning says how to finish.
- An existing MCP entry that differs from the shipped one is kept and reported as a warning.

- The Go coder's Codex entry gets `startup_timeout_sec = 60` after `mcps` writes it, as before, unless it was changed.
- The MCP server is never registered both in the project and user-wide. `--global` (and the project install) skip a client
  whose other scope already has it, with a warning. The "already installed" check counts either scope.

## [0.9.0] - 2026-12-04

### Changed
- The `architect` and `utility` agents use `medium` reasoning effort (previously `high` and `low`).
- Subagents inherit the session's model instead of pinned Sonnet or Haiku, including the small coders (which also inherit the session's reasoning effort), the reviewer and `utility`. The `architect` and `code-grader` stay on Opus for Claude Code and use `gpt-6.1-sol` for Codex and Cursor.
- Existing generated agent files are not overwritten on re-run; use `--force` to pick up inherited models.

## [0.8.1] - 2026-11-17

### Fixed
- Preserve legacy memory stores and require exporting and verifying saved notes before any cleanup.
- Correct the generated grader reference to the HTML SDD QA instructions.

## [0.8.0] - 2026-11-17

### Changed
- Replace sdd-feature with the pinned sdd-html-feature skill and its single-page approval workflow. Existing old skill copies are retained and reported for manual review.
- Move the agemem migration instructions into a separate guide.

## [0.7.5] - 2026-11-17

### Fixed
- docs-1's `docs_index.py` no longer crashes with `FileNotFoundError` on every command when `git` is not installed;
  it now works as documented, without staleness checks (docs-1 at `13b2e53`).

### Changed
- memory-1 and docs-1 gain Purpose, Examples, Requirements, Limitations and Troubleshooting sections and a "not for"
  boundary in their descriptions (memory-1 at `a141c5a`); both now score A, 93.5/100, on NVIDIA SkillEvaluator's
  quality check.

## [0.7.4] - 2026-11-17

### Changed
- memory-1 no longer special-cases one memory tool. When memory is first set up, the skill looks for an existing
  project memory (another `memory/` layout, `memory-bank/`, `.agemem/`, status files, memory sections in `AGENTS.md` or
  `CLAUDE.md`) and proposes a migration to `NOW.md`, `LATER.md` and dated notes, keeping the old files until you
  confirm. The legacy-memory item no longer mentions a shortcut to ignore.
- memory-1 gains frontmatter metadata (license, author, version, tags), a Scripts table, and a Requirements and limits
  section that states what the session export reads and keeps (memory-1 at `4fbbd81`).
- docs-1 gains the same metadata (license, author, version, tags), a Scripts table, a Requirements and limits section
  (git history needed for staleness checks, what `check` reads and runs, which output lines are failures) and a setup
  step to create `docs/` first (docs-1 at `c1f75fc`).

## [0.7.3] - 2026-11-17

### Changed
- memory-1's session archive, `INDEX.md` included, is now always local: the ignore rule is `/sessions` in
  `memory/.gitignore` (the exporter adds it when missing) instead of a `.gitignore` inside `memory/sessions/` that kept
  the index tracked. Projects that already track it need `git rm -r --cached memory/sessions` (old copies stay in git
  history); the skill says so (memory-1 at `ab2f497`).
- Worktree sessions are collected into the main checkout: from a linked git worktree the export writes to the main
  checkout's `memory/sessions`, links the worktree's folder to it when it can, and matches the sessions of every
  worktree of the repository, including worktrees outside the project folder.

## [0.7.2] - 2026-11-16

### Added
- memory-1's session export now reads [opencode](https://opencode.ai) sessions too (from its SQLite database, opened
  read-only; subagent sessions are skipped), next to Claude Code and Codex (memory-1 at `9572f47`).

## [0.7.1] - 2026-11-16

Found while upgrading a real project from 0.6.x.

### Fixed
- Agent files that were kept because you edited them, and that still tell agents to use agemem tools, are now named in
  the final review list with the two ways to fix them (`--force`, or have your agent remove the agemem instructions).
  Before, they were only reported as "differs from the shipped version".
- memory-1's session export no longer writes Codex subagent and automatic-review rollouts as sessions (memory-1 at
  `642ef0c`); in one project they were about half of the exported files.
- `export_sessions.py --entire --dry-run` no longer lists as new the Entire sessions that the same run would already
  write from the agent's own transcripts.

## [0.7.0] - 2026-11-16

### Breaking
- **agemem is no longer installed.** The agemem MCP server, its hooks, its `uvx` install and the `memory-wrapup` skill
  are gone, and so are the `project_memory_*` tools the rules and subagents used. Project memory is now plain Markdown in
  `memory/`, kept by the [memory-1](https://github.com/illescasDaniel/memory-1-skill) skill, and project docs by the
  [docs-1](https://github.com/illescasDaniel/docs-1-skill) skill. Memory no longer needs a server, a hook or `uv`.
  Re-running on a project set up with agemem removes the MCP entries, hooks and wrap-up skill, rewrites the memory rules
  section, and leaves `.agemem/` and `memory/activeContext.md`, `progress.md`, `decisions.md`, `archive.md` on disk, listed
  in the final message. Converting them is manual; the README has a prompt to paste into your coding agent.
- Entire session history is now **opt-in**: use `--with entire` (or `--entire`). It used to be on whenever the `entire`
  CLI was installed. A project whose rules already have the Entire section keeps it on (with a note); `--without entire`
  turns it off and removes that section. `--entire` is now an option of its own; it used to be an accepted abbreviation
  of `--entire-upload-sessions`, which must now be written out.
- The `.agents/scripts/entire_sessions.py` adapter is gone (removed on re-run when it is the script loadout installed).
  Its work is done by `export_sessions.py --entire`, part of the memory-1 skill copy.
- The Claude Code setting `autoMemoryEnabled: false` is no longer written. An existing value is left alone. The README now
  recommends setting it, so there is one shared memory in the repository.

### Changed
- memory-1 and docs-1 are shipped inside the package as adapted copies, each pinned to the upstream commit it was made
  from (`src/agentic_loadout/assets/skills/UPSTREAM.md`), and copied into `.claude/skills/` and `.agents/skills/`; they are
  no longer fetched with `npx skills`. A project that had them from `npx skills` gets one copy: the npx copy is replaced and
  its `skills-lock.json` entry removed. Node.js is needed only for the `sdd-feature` and `worktree` skills and the
  TypeScript coder.
- Each installed skill folder gets a `.loadout-manifest.json` with the hash of every file, so a later release updates
  the files you did not edit and keeps the ones you did (`--force` overwrites those too).
- Entire needs CLI 0.10.0 or newer (0.12.2 and 0.13.2 were tested). A missing or older CLI is reported with install
  instructions and what was skipped; the run continues.
- The architect, coder and workflow texts no longer name agemem tools.
- `--without agemem` is accepted as `--without memory` (new: `--without docs`); `--memory-model` is accepted and ignored,
  both with a notice.

### Added
- `export_sessions.py --entire` in the memory-1 copy adds sessions that only Entire has (read from git data, same format
  and redaction, never rewrites a file). It reads Entire's compact transcript format version 1 and warns on any other.
- `scripts/sync_skills.py` rebuilds the vendored skills from upstream checkouts at given commits and checks that removing
  the marked loadout blocks gives the upstream files back byte for byte.

## [0.6.1] - 2026-11-13

- Update agemem to 0.4.0: every recall returns a one-line summaries tier (one `>` abstract per
  `memory/*.md`, seeded by `agemem init`), and `project_memory_recall` accepts an optional `path`
  under `memory/` that scopes the bank and source layers to that subtree while notes stay global —
  measured 90–96% smaller packets at equal relevance against released 0.3.0.
- The memory rules section new projects receive teaches the abstract rule and `path`-scoped recall.

## [0.6.0] - 2026-11-10

- Update agemem to 0.3.0 and install its `memory-wrapup` skill (pinned, only that skill) whenever agemem is installed.
  The skill works agemem's pending queue with `project_memory_pending`, `project_memory_resolve` and
  `project_memory_dismiss`.
- Refresh the memory rules section to agemem's revised guidance (what memory is for, confidence marks, `CONFLICT:`
  lines, correcting stale notes, one topic file per parallel agent) and tell the main agent to suggest the wrap-up when a
  task is finished and before a push, before handing a commit to a subagent. Re-running updates the section in place.
- Subagents (`architect`, `coder`, `code-grader`, `code-reviewer`) may not call `project_memory_resolve` or
  `project_memory_dismiss`, in addition to the existing memory-writing tools.

## [0.5.0] - 2026-11-04

- Add normal and small Go coders with codenav-go MCP navigation and Go module/workspace detection. The public MCP runs
  through `go run ...@latest`; reruns migrate the previous WIP binary path while preserving environment settings.
- Add optional Entire checkpoint capture and agent guidance, enabled when Entire is installed. Automatic transcript
  uploads are disabled by default and require explicit opt-in.
- Update agemem to 0.2.2 and preserve existing project provider settings, including QSIV-to-Jev cascade, on reruns.
- Update the project image and installer prompt to explain how Entire complements agemem without requiring Entire hosting.

## [0.3.0] - 2026-11-03

- Install small-model coder variants and an independent reviewer alongside standard coders, with shared language navigation and delegation guidance.
- Existing installations gain the new files on re-run. Customized generated files are preserved unless `--force` is used; omitted components are not deleted. Model availability and Cursor fallback depend on the account.

## [0.2.1] - 2026-10-29

- Requires agemem 0.2.1, which makes the shared memory store safe when several worktrees or processes write at once.

## [0.2.0] - 2026-10-29

- Requires agemem 0.2.0, whose MCP and hook entries no longer contain this machine's project path, so `.mcp.json`,
  `.cursor/mcp.json`, `.codex/config.toml` and the Claude hooks can be committed. The "absolute project path" warning is
  gone.
- agemem's Claude Code hooks and `autoMemoryEnabled: false` now go to the shared `.claude/settings.json`;
  `--personal-settings` passes agemem's `--local-settings` so they go to `.claude/settings.local.json` instead.
- Re-running on a project set up with 0.1.0 migrates agemem's entries (agemem replaces them and removes the old
  hooks from `.claude/settings.local.json`).

## [0.1.0] - 2026-10-29

First release.

- One command that installs a coding-agent setup into a project, for Claude Code, Cursor and Codex, writing only
  inside the project.
- Project memory through agemem (0.1.1+), which also turns off Claude Code's built-in auto-memory.
- The `sdd-feature` spec-driven development skill and the `worktree` skill, installed with `npx skills` at pinned
  commits.
- Subagents (`architect`, `coder`, `code-grader`, `utility`) and the workflow rules.
- Language coders (`coder-python`, `coder-typescript`, `coder-swift`) with their navigation MCPs, detected and
  confirmed, with a `coders` command.
- `--personal-settings` and `--git-exclude` keep the changes out of git; `--dry-run`, `--without`, `--yes` and
  `--no-input` for control and automation.
