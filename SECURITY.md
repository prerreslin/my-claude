# Security policy

## What this repository can do to your machine

`computer-mcp` lets an AI agent see and operate Windows applications on your computer. Treat it like giving someone
remote control of your PC: install it only if you accept that an agent (and any prompt-injected content it reads) can
click, type, open programs and run commands, within the limits you configure.

Before first use, edit `computer-mcp/config.toml` and add password managers, banking apps, `.ssh` and anything else
the agent must never see to `deny_apps`, `deny_folders` and `deny_commands`. The Stop button and `Ctrl+Alt+Pause`
halt the agent immediately.

`claude-config/settings.example.json` allows Bash, PowerShell, Edit and Write without prompts. Enable that only on purpose.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Use GitHub's private reporting:
**Security tab -> Report a vulnerability** on this repository. Include what you did, what you expected and what happened.
There is no bug bounty and no response-time guarantee; this is a personal project.

## Supported versions

Only the latest commit on `main`.