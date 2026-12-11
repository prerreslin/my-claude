# my-claude

A personal [Claude Code](https://docs.claude.com/en/docs/claude-code) setup, packaged so another person (or their coding
agent) can install it piece by piece. Three independent folders:

| Folder | What it is |
|---|---|
| [`computer-mcp`](computer-mcp/) | An MCP server for Windows 11 that lets an AI agent see and operate desktop apps in the background (UI Automation text tree, not screenshots), with a Stop button, deny lists and a hidden agent workspace. |
| [`skills`](skills/) | 46 skills: a build orchestrator (`team-build`), web design (`site-design`, `unslop`, 13 three.js skills, GSAP), token and context savers, everyday engineering rules. [Catalog](skills/README.md). |
| [`claude-config`](claude-config/) | Three sub-agents (haiku / sonnet / opus), a `CLAUDE.md` rule set and a portable `settings.example.json`. |

Every folder has its own README and an `AGENT_INSTALL.md`: step-by-step instructions written for a coding agent.

## Install

The intended way is to let your coding agent do it:

> Clone https://github.com/prerreslin/my-claude and install `computer-mcp`, then `skills` and `claude-config`,
> following the `AGENT_INSTALL.md` file in each folder. Ask me before changing any of my existing settings.

Manual install of the MCP server only (Windows 11, Python 3.10+, git):

```powershell
git clone https://github.com/prerreslin/my-claude
cd my-claude\computer-mcp
python install.py
```

## Requirements

- `computer-mcp`: Windows 11 only. Developed and tested on Python 3.12.
- `skills` and `claude-config`: Claude Code (any OS). Some skills expect extra plugins or MCP servers; they are listed
  in [`skills/AGENT_INSTALL.md`](skills/AGENT_INSTALL.md).

## Security

`computer-mcp` gives an AI agent real control over your PC. Read [SECURITY.md](SECURITY.md) and fill in the deny lists in
`computer-mcp/config.toml` before you use it.

## Status

Everything was built and run on the author's machine only. Installers and instructions have not been verified on a clean
machine yet, so expect rough edges. Please open an issue if something does not work.

## Third-party content and license

Original content is released under the [MIT License](LICENSE). Some skills come from other authors and keep their own
licenses; see [THIRD_PARTY.md](THIRD_PARTY.md).

Русская версия: [README.ru.md](README.ru.md).