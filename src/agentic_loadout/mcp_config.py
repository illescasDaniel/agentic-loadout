"""Read the MCP config files of a project (`.mcp.json`, `.cursor/mcp.json`, `.codex/config.toml`). Servers are written by
`mcps` (see runners.py); this module only reads them and migrates the old Go launcher."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from .files import Ctx, read_json, write_json
from .vendors import VENDORS

LEGACY_GO_BINARY = "/home/daniel/Projects/Code/MCPs/codenav-go-mcp/codenav-go-mcp"
USER_MCP_FILES = {"claude": ".claude.json", "cursor": ".cursor/mcp.json", "codex": ".codex/config.toml"}  # relative to $HOME


def mcp_file(project: Path, tool: str, user_wide: bool) -> Path:
    """The MCP config file `mcps` writes for `tool`: the project's, or the user-wide one with --global."""
    return Path.home() / USER_MCP_FILES[tool] if user_wide else project / VENDORS[tool].mcp_file


def migrate_legacy_go_server(ctx: Ctx, tool: str, server: dict) -> None:
    """Replace only the exact WIP launcher we previously generated; preserve user settings."""
    path = ctx.project / VENDORS[tool].mcp_file
    if not ctx.exists(path):
        return
    if tool == "codex":
        text = ctx.read(path).decode("utf-8")
        existing = _parse_toml(path, text).get("mcp_servers", {}).get("codenav-go", {})
        if not isinstance(existing, dict) or existing.get("command") != LEGACY_GO_BINARY or "args" in existing:
            return
        pattern = r'(?ms)^\[mcp_servers\.codenav-go\][ \t]*\r?\n(.*?)(?=^\[|\Z)'
        match = re.search(pattern, text)
        if not match:
            ctx.warn(f"{path}: old Go MCP launcher was not migrated; update it manually.")
            return
        block = match.group(0)
        newline = "\r\n" if "\r\n" in block else "\n"
        old_line = r'(?m)^command[ \t]*=[ \t]*' + re.escape(json.dumps(LEGACY_GO_BINARY)) + r'[ \t]*(?=\r?$)'
        replacement = 'command = "go"' + newline + 'args = ' + json.dumps(server["args"])
        if "startup_timeout_sec" in server and "startup_timeout_sec" not in existing and "startup_timeout_ms" not in existing:
            replacement += newline + f'startup_timeout_sec = {server["startup_timeout_sec"]}'
        updated, count = re.subn(old_line, lambda _: replacement, block, count=1)
        if count != 1:
            ctx.warn(f"{path}: old Go MCP launcher was not migrated; update it manually.")
            return
        text = text[:match.start()] + updated + text[match.end():]
        _parse_toml(path, text)
        ctx.write(path, text.encode("utf-8"))
        ctx.log(ctx.verb(path), path, "migrated WIP Go MCP launcher")
        return
    data, indent = read_json(path, ctx)
    servers = data.get("mcpServers", {})
    existing = servers.get("codenav-go", {}) if isinstance(servers, dict) else {}
    if not isinstance(existing, dict) or existing.get("command") != LEGACY_GO_BINARY or "args" in existing:
        return
    existing["command"] = server["command"]
    existing["args"] = list(server["args"])
    write_json(ctx, path, data, indent, ["migrated WIP Go MCP launcher"])


def servers_in(ctx: Ctx, tool: str) -> dict:
    """Servers already registered for `tool` in the project (empty when the file doesn't exist)."""
    return servers_at(ctx, ctx.project / VENDORS[tool].mcp_file, tool)


def servers_at(ctx: Ctx, path: Path, tool: str) -> dict:
    """Servers registered for `tool` in the config file at `path` (empty when the file doesn't exist)."""
    if not ctx.exists(path):
        return {}
    if tool == "codex":
        return _parse_toml(path, ctx.read(path).decode("utf-8")).get("mcp_servers", {})
    servers = read_json(path, ctx)[0].get("mcpServers", {})
    return servers if isinstance(servers, dict) else {}


def ensure_codex_startup_timeout(ctx: Ctx, path: Path, key: str, command: str, args: list[str], seconds: int) -> None:
    """`mcps` cannot set Codex's startup timeout. For the Codex entry we wrote (same command and arguments) with no
    timeout of its own, add `startup_timeout_sec`; an entry the user changed is left alone."""
    if not ctx.exists(path):
        return
    text = ctx.read(path).decode("utf-8")
    entry = _parse_toml(path, text).get("mcp_servers", {}).get(key)
    if not isinstance(entry, dict) or entry.get("command") != command or entry.get("args") != args:
        return
    if any(name.startswith("startup_timeout") for name in entry):
        return
    match = re.search(rf"(?m)^\[mcp_servers\.{re.escape(key)}\][ \t]*(\r?\n)", text)
    if not match:
        ctx.warn(f"{path}: could not set startup_timeout_sec for {key}; set it to {seconds} in that table.")
        return
    updated = text[:match.end()] + f"startup_timeout_sec = {seconds}{match.group(1)}" + text[match.end():]
    _parse_toml(path, updated)
    ctx.write(path, updated.encode("utf-8"))
    ctx.log(ctx.verb(path), path, f"+ {key} startup_timeout_sec = {seconds}")


def _parse_toml(path: Path, text: str) -> dict:
    try:
        config = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"error: {path} is not valid TOML ({exc}); fix it or move it away and re-run")
    if not isinstance(config.get("mcp_servers", {}), dict):
        raise SystemExit(f"error: {path}: mcp_servers must be a table")
    return config
