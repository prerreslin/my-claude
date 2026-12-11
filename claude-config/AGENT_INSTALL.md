# Install the config (instructions for an AI agent)

Files here go into the user's `~/.claude` (`%USERPROFILE%\.claude` on Windows). Never overwrite what exists.

1. `agents/*.md`: copy to `~/.claude/agents/`. If a file with the same name exists, show a diff and ask.
2. `CLAUDE.md`: if the user has no `~/.claude/CLAUDE.md`, copy it. If they do, show the sections of ours that
   are missing and ask which to append. Do not replace their file.
3. `settings.example.json`: MERGE into `~/.claude/settings.json` (create `{}` if missing). Keep every key the user
   already has; for conflicts (`model`, `effortLevel`, `env` values, `permissions.allow`) ask. Before merging
   `permissions.allow`, tell the user it lets Bash, PowerShell, Edit and Write run without prompts, and add it
   only if they agree. The plugins in `enabledPlugins` must be installed first (see ../skills/AGENT_INSTALL.md).
4. Tell the user to start a new Claude Code session.