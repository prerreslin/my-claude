import os
from fnmatch import fnmatchcase

from .config import Config
from .errors import Blocked

PANEL_TITLE = "computer-mcp control"
_WILD = set("*?[")


def _match(value: str, pattern: str, substring: bool) -> bool:
    v, p = value.casefold(), pattern.casefold()
    if _WILD & set(p):
        return fnmatchcase(v, p)
    return p in v if substring else v == p


def app_rule(cfg: Config, proc: str, title: str) -> str | None:
    if PANEL_TITLE in title:
        return "built-in: computer-mcp control panel"
    stem = proc[:-4] if proc.lower().endswith(".exe") else proc
    for raw in cfg.deny_apps:
        kind, _, pat = raw.partition(":")
        if kind.lower() not in ("proc", "title"):
            kind, pat = "any", raw
        kind = kind.lower()
        if kind in ("any", "proc") and (_match(proc, pat, False) or _match(stem, pat, False)):
            return f"deny_apps: {raw}"
        if kind in ("any", "title") and title and _match(title, pat, True):
            return f"deny_apps: {raw}"
    return None


def check_app(cfg: Config, proc: str, title: str) -> None:
    rule = app_rule(cfg, proc, title)
    if rule:
        raise Blocked(rule)


def _norm_path(p: str) -> str:
    return os.path.normcase(os.path.abspath(os.path.expandvars(os.path.expanduser(p)))).rstrip("\\/")


def check_path(cfg: Config, path: str) -> None:
    target = _norm_path(path)
    for raw in cfg.deny_folders:
        f = _norm_path(raw)
        if target == f or target.startswith(f + os.sep):
            raise Blocked(f"deny_folders: {raw}")


def check_command(cfg: Config, command: str) -> None:
    for raw in cfg.deny_commands:
        if _match(command, raw, True):
            raise Blocked(f"deny_commands: {raw}")


def _action_match(entries, label: str, tool: str, params: dict) -> str | None:
    """Entries: 'tool' or 'tool:argument-glob', e.g. 'close_window', 'key:alt+f4'."""
    values = [str(v) for v in params.values() if isinstance(v, (str, int)) and not isinstance(v, bool)]
    for raw in entries:
        name, _, argpat = raw.partition(":")
        if not fnmatchcase(tool, name.strip().lower()):
            continue
        if not argpat or any(_match(v, argpat.strip(), False) for v in values):
            return f"{label}: {raw}"
    return None


def action_rule(cfg: Config, tool: str, params: dict) -> str | None:
    return _action_match(cfg.deny_actions, "deny_actions", tool, params)


def confirm_rule(cfg: Config, tool: str, params: dict) -> str | None:
    return _action_match(cfg.confirm_actions, "confirm_actions", tool, params)
