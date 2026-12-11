---
name: team-build
description: Use when the user asks to generate or build code/a site/an app: run graphify if the project is non-empty, then split work across parallel subagents by layer and show who does what. Sites/UI also load site-design.
---

# Team build

Reply to the user in Russian, short. Subagent reports to the main agent: caveman style, max 5 lines (what changed, tests pass/fail), raw logs only for the failing part.

## Compatibility
Written for Claude Code: model names (Haiku / Sonnet / Opus) and the plugins ponytail, caveman, impeccable, graphify, context7 are Claude Code things. In another agent (for example Codex) map them: Haiku = the cheapest model, Sonnet = the default model, Opus = the strongest model; skip any plugin or MCP step that is not installed and say so in the report. Subagents and parallel agents need a client that supports them; without that, run the layers one by one in the same order.
## Mode (decide first)
- Small task (1-2 files, minor fix): no team, no contracts. One Sonnet agent with ponytail, Haiku for tests. graphify only if the project is large.
- Project, not a site (backend, script, app logic, game, mod, library): full flow below. Skills: graphify, ponytail (code agents), ponytail-review, caveman reports, context7, verification-loop, interview-me if the brief is vague.
- Site or UI (any redesign, new section or multi-page change counts, never "small task"): full flow + load the `site-design` skill.
- Unsure: pick the smaller mode and say so in one line.

## 0. Start
- Context looks over ~70% full: suggest /compact or a new chat before a big task.
- Non-empty project: ALWAYS graphify first (`python -m graphify ...`, bare `graphify` is not on PATH):
  - no `graphify-out/graph.json`: `python -m graphify extract . --code-only`, then `python -m graphify cluster-only . --no-label --no-viz`.
  - graph exists: `python -m graphify update .`.
  - Docs/PDF/images need the /graphify skill (LLM); only on request.
  - Agents read `graphify-out/GRAPH_REPORT.md` and use `python -m graphify query "<question>"` instead of rereading the repo. An agent's first action is a graphify query for its area, then `contracts/`; open real files before editing. Its report ends with `graph: N queries` (N=0 on a non-empty project = redo).
  Empty project: skip.

## 1. Contracts (Opus, once)
Opus writes the skeleton in `contracts/`: folders, DB schema, API contracts, shared types, base components. Keep it short. Nobody builds before contracts exist.

## 2. Parallel build by layer
- Split into independent parts with own folders (frontend, backend, content, tests). Each agent writes ONLY in its folder, others read-only. A file never goes to two agents.
- Max 3-4 parallel build agents (extra Haiku test agents ok). If B waits on A, don't parallelize.
- Fresh context per agent: its task, its folder, `contracts/`, graphify lookup. Never pass chat history. Long projects: `STATE.md` (done / next / decisions) in the repo.
- Before launching print a table: agent | model | folder | task. Update the task list as agents finish.
- After each module/layer: `python -m graphify update .` (cheap, no LLM).
- Tests: one Haiku agent per module, run by script; wake a model only on failure.

## Models
- Haiku 5.5: tests, content, translations, SEO text, boilerplate, small edits by example, lint/format, renames, docs, running scripts and summarizing, photos, arena candidates (not design). Unsure if light: try Haiku, escalate to Sonnet after one failure.
- Sonnet 5.5: feature logic, integration, final review, arena judge, design arena candidates.
- Opus 5.5: contracts/architecture, and bugs that survived two fixes.

## Toolkit (use what is installed; never install without asking)
- rtk: hook installed; run noisy commands (git, tests, grep) through the shell, built-in Read/Grep bypass it.
- context7 MCP: current library docs before using any API.
- playwright MCP: frontend/test agents only; text snapshots over screenshots.
- Keep enabled MCP servers minimal: each costs context every turn.
- ponytail for code-writing agents (full), ponytail-review for the reviewer. Test/content Haiku agents skip it. Don't load unslop-code, frontend-design, unslop-ui.

## Bugs and verification
- Bug: reproduce as a failing test, state the cause in one line (from error/trace), fix, rerun. Survives two fixes: Opus.
- A report counts only with the real command output of the check; "should work" is not a result.
- Before done: Haiku runs the final check (verification-loop if installed, else project build+test). Sonnet only on failure. Then Sonnet reviewer runs ponytail-review.

## When the user dislikes something
- Can't say what's wrong: don't guess. Arena `--quick`: Haiku candidates, one Sonnet judge, same brief, clearly different directions. Show the 3-4 most distinct, one line each; their pick reveals the criterion. Design work: candidates on Sonnet.
- Names the problem ("too big", "wrong color"): just fix it.

## Finish
- One Sonnet reviewer integrates: build, tests, layers match contracts. Skipping a phase must be said in the report.
- Never invent facts, numbers, clients, hashes or quotes on a real person's or business's site; use real data or a neutral placeholder, or ask once.
- Non-empty project: `python -m graphify update .`.
- Final report: what was built, where, one next step.