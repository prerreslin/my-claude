---
name: pc-control
description: Use when the task means operating the user's Windows PC: files and folders, installed apps, system info, settings, processes, shortcuts (управление пк, файлы, приложения, настройки).
---
# PC control
- Prefer command line (PowerShell) and file tools over clicking through a GUI; use GUI automation only when no CLI or API exists.
- Inspect before acting: list what will be touched, then do it. For bulk operations show the list first.
- Never delete permanently on your own. Move to a `_to_delete` folder and tell the user.
- Do not change system or security settings, install drivers, or edit the registry without an explicit yes from the user in chat.
- Never type passwords, keys, card numbers or other secrets into anything.
- PowerShell: quote paths with spaces, use -LiteralPath for odd characters, use UTF-8 explicitly when writing files.
- Keyboard layout may be Russian: enter text via Unicode or UI value setting, not by emulating physical keys.
- After the action, verify the result (file exists, setting changed) and report in one or two lines.
