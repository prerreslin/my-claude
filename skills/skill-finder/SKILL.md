---
name: "skill-finder"
description: "Find and vet skills, plugins or MCP servers for a task: check installed first, then search the web, check safety, install only after ok. Use for 'найди скилл', 'есть ли скилл на', find skill."
---

# skill-finder

Reply in Russian, short, result first. Goal: find a skill/plugin/MCP for one task with the fewest tokens, never install blind.

## Order (stop at the first hit)
1. Installed: list names and descriptions only (skills in `~/.claude/skills`, `skills-disabled`, plugins in settings, `claude mcp list`). Do not open SKILL.md bodies. If one fits, say its name and stop. A disabled one that fits: offer to enable.
2. Web: one WebSearch (standard mode) with 3-5 words: task + `claude code skill` (or `MCP`). Only if thin, one more search with different words. Max 3 searches total.
3. Pick at most 3 candidates. Read only the README top via WebFetch, not whole repos.

## Vet each candidate (one line each)
Source and author, last update, stars or installs, what it adds to context (number of skills/tools: more = more tokens), does it run scripts/hooks, needs paid key or account. Flag: unknown author, copy of a known repo under another name, asks for credentials, `curl | sh`, unpinned hooks.

## Output
Table: name | what it does | cost in context | risk | verdict (ставить / не надо / позже). Then one line: recommended pick and the exact install command.

## Rules
- Install only after the user says "ок" for the exact command. Prefer the official marketplace or the owner's repo; skip mirrors.
- Prefer one small skill over a big bundle; a bundle only if the user needs most of it.
- Never read `.env` or secrets; never put keys in commands in chat.
- After install: tell to restart Claude Code, and how to remove it.
- Do not search again for the same task within the session; reuse the table.