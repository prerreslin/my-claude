# claude-config

Мои общие настройки Claude Code: субагенты, правила (`CLAUDE.md`) и `settings.json`.

| Файл | Что это |
|---|---|
| `agents/haiku-worker.md` | рутина: тесты, тексты, переводы, переименования |
| `agents/sonnet-dev.md` | логика, интеграция, ревью (основной строитель) |
| `agents/opus-architect.md` | архитектура и баги, пережившие две правки |
| `CLAUDE.md` | правила: короткие ответы, маршрутизация MCP и скиллов, экономия контекста, ЛИМИТЫ |
| `settings.example.json` | переносимая часть `settings.json` (переменные, разрешения, плагины) |

`settings.example.json` это не копия моего файла. Я убрал токен локального шлюза, адрес прокси, хуки Roblox/rtk и мои
пути. Его нужно **влить** в свой `~/.claude/settings.json`, а не заменять им.

В `CLAUDE.md` есть ссылки на MCP-серверы и скиллы, которых может не быть у тебя (perplexity-docs, strix, claude-docs,
headroom, peek, cco-*). Если их нет, Claude их просто не использует; можно удалить строки.
В `permissions.allow` разрешены Bash, PowerShell, Edit, Write без запросов: убери, если хочешь подтверждения.

English: [README.md](README.md).
