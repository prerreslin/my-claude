# Install the skills (instructions for an AI agent)

You are a coding agent on the user's machine. Install the skills from this folder into Claude Code.
Order matters: dependencies first (they are not in this repo), then the skill folders.

## 1. Dependencies used by team-build / site-design

Plugins (run in a shell; each adds a GitHub marketplace, then installs from it):

```
claude plugin marketplace add DietrichGebert/ponytail   && claude plugin install ponytail@ponytail
claude plugin marketplace add JuliusBrussee/caveman     && claude plugin install caveman@caveman
claude plugin marketplace add pbakaus/impeccable        && claude plugin install impeccable@impeccable
claude plugin marketplace add addyosmani/agent-skills   && claude plugin install agent-skills@addy-agent-skills
```

They give: ponytail + ponytail-review, caveman, impeccable, interview-me (inside agent-skills).
These were installed this way on the author's machine. If a command differs in the user's Claude Code version,
check `claude plugin --help`, and tell the user what you changed.

MCP servers (standard npx commands, not verified by the author here; skip if the user does not want them):

```
claude mcp add context7 --scope user -- npx -y @upstash/context7-mcp
claude mcp add playwright --scope user -- npx -y @playwright/mcp@latest
```

design-taste-frontend (used by site-design; third-party, not in this repo): `npx skills add https://github.com/Leonxlnx/taste-skill --skill "design-taste-frontend"`.

graphify needs its Python package: `python -m pip install graphifyy` (then `python -m graphify --help`).
Node 22+ and Chrome are needed for design-taste-frontend's checker.

## 2. The skills in this folder

1. Make sure the repo is cloned (see the root README). Work in its `skills` folder.
2. Ask the user which skills to install, or install all. List the folder names first.
3. For each chosen skill copy the whole folder to `%USERPROFILE%\.claude\skills\<name>` (Windows) or
   `~/.claude/skills/<name>`. If a folder with that name already exists, do not overwrite: show a diff and ask.
4. Tell the user to start a new Claude Code session; skills load at startup.

## 3. Not included, tell the user

`site-design` can use the author's personal design library (styles.md, refs.md), photo script and component
registry. They are not in this repo: the skill asks for them or skips those steps. API keys are never in the repo.
The optional `rtk` command-output compressor hook is also not included.