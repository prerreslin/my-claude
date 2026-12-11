# claude-config

My general Claude Code configuration: sub-agents, rules (`CLAUDE.md`) and a portable `settings.json` example.

| File | What it is |
|---|---|
| `agents/haiku-worker.md` | Routine work: tests, texts, translations, renames, lint fixes |
| `agents/sonnet-dev.md` | Feature logic, integration, review (the default builder) |
| `agents/opus-architect.md` | Architecture, contracts and bugs that survived two failed fixes |
| `CLAUDE.md` | Rules: short answers, MCP and skill routing, context saving, limits |
| `settings.example.json` | The portable part of my `settings.json`: env vars, permissions, plugins |

## Install

Follow [AGENT_INSTALL.md](AGENT_INSTALL.md): copy the agents into `~/.claude/agents/`, merge the rules and settings into
your own files. Never replace your existing `CLAUDE.md` or `settings.json` wholesale.

## Read before using

- `settings.example.json` is **not** a copy of my file. I removed my gateway token, proxy address, machine-specific hooks and
  local paths. Merge it into your `~/.claude/settings.json`.
- `permissions.allow` lets Bash, PowerShell, Edit and Write run without prompts. Remove it if you want confirmations.
- `enabledPlugins` needs the plugins installed first (see [../skills/AGENT_INSTALL.md](../skills/AGENT_INSTALL.md)).
- `CLAUDE.md` mentions MCP servers and skills you may not have (perplexity-docs, strix, claude-docs, headroom, peek, cco-*).
  Claude simply will not use missing ones; delete those lines if you like.
- The rules are written partly in Russian (limits section). Translate them if you prefer another language.

Русская версия: [README.ru.md](README.ru.md).