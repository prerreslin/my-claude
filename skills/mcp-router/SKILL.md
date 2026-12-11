---
name: mcp-router
description: "Use at the start of any task that needs external tools (MCP/connectors): pick only the MCP servers the task needs, load them (ToolSearch if available), skip the rest. Keep a one-line catalog of your MCP servers here."
---

# MCP router

All MCP servers can stay connected; each task uses only its own. Load a server's tools only from the row that matches the task, in ONE call (`ToolSearch select:<names>` where the client has it). Never load or list the rest "just to see". Reply in the user's language, short.

## Setup (once)
This file is a template. Run `claude mcp list` (or your client's equivalent), then edit the table and the catalog below to match YOUR servers: one sentence per server, delete rows and lines for servers you do not have.

## Task -> MCP (examples, adapt)
| Task | Use | Skip |
|---|---|---|
| Plain chat, question, writing | none | all |
| Code (no UI) | context7 (library docs) | browsers |
| Site / UI test | playwright (text snapshot; screenshot only to judge looks) | a real-login browser unless a login is needed |
| Actions on live sites with the user's logins | a real-browser MCP (for example claude-in-chrome: read_page, find, get_page_text first) | playwright |
| Mail | Gmail MCP if connected; sending needs the user's explicit yes | |
| Publish a page / doc | the artifacts or docs connector, if present | |

## Catalog (one line each)
- **context7**: current docs and examples for any library/API version; use before guessing an API.
- **playwright**: browser control for testing your own sites; accessibility snapshots (text), optional screenshots.
- **claude-in-chrome**: the user's real Chrome with their sign-ins: read_page, find, get_page_text, forms, console and network logs.
- (add your own servers here)

## Rules
- Task needs an MCP that is not in the row: check it exists (one ToolSearch query or `claude mcp list`) before telling the user it is missing.
- A skill cannot switch servers off; it only decides what to load. To cut context, disable unused servers in the client.
- New MCP appears: add one line to the catalog. Keep every line to one sentence.
- Do not re-verify the catalog every chat; check `claude mcp list` only when a tool fails or looks new.