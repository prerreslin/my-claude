# my-claude

Мой набор настроек Claude Code, собранный так, чтобы его можно было поставить по частям: самому или через своего ИИ.
Три независимые папки:

| Папка | Что это |
|---|---|
| [`computer-mcp`](computer-mcp/) | MCP-сервер для Windows 11: ИИ видит окна текстом (UI Automation) и работает в приложениях в фоне. Есть кнопка «Стоп», чёрные списки и скрытое рабочее пространство. |
| [`skills`](skills/) | 46 скиллов: оркестратор сборки `team-build`, веб-дизайн, 13 скиллов по three.js, экономия токенов, повседневные правила разработки. [Каталог](skills/README.ru.md). |
| [`claude-config`](claude-config/) | Три субагента (haiku / sonnet / opus), правила `CLAUDE.md` и переносимый `settings.example.json`. |

В каждой папке свой README и `AGENT_INSTALL.md`: пошаговая инструкция для твоего ИИ-агента.

## Установка

Проще всего поручить это агенту:

> Склонируй https://github.com/prerreslin/my-claude и поставь `computer-mcp`, затем `skills` и `claude-config`
> по файлам `AGENT_INSTALL.md` в каждой папке. Перед изменением моих настроек спрашивай.

Руками, только MCP-сервер (Windows 11, Python 3.10+, git):

```powershell
git clone https://github.com/prerreslin/my-claude
cd my-claude\computer-mcp
python install.py
```

## Безопасность

`computer-mcp` даёт ИИ реальный контроль над ПК. Прочитай [SECURITY.md](SECURITY.md) и заполни чёрные списки в
`computer-mcp/config.toml` до первого запуска.

## Статус

Всё собрано и проверено только на машине автора. Установщики и инструкции на чистой машине не гонялись, возможны
шероховатости. Нашёл ошибку: заведи issue.

## Лицензия

Собственный код и тексты: [MIT](LICENSE). Скиллы других авторов сохраняют свои лицензии: [THIRD_PARTY.md](THIRD_PARTY.md).

English version: [README.md](README.md).