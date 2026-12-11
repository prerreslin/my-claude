# SYSTEM & WORKFLOW RULES

## 1. TOKEN OPTIMIZATION & RESPONSE STYLE
- **Zero Fluff / Caveman Density**: Skip intros, introspections, "Sure!", "Here is...", and "In conclusion". Write blunt, ultra-short, dense sentences without unnecessary filler (`caveman`).
- **Concise Code**: No verbose comments, no self-evident docstrings, no placeholder code (`// TODO`).

## 2. MCP & TOOL ROUTING MATRIX
- **Codebase Graphing**: Use `/graphify` to generate and inspect project architecture graphs/diagrams. Query the graph first instead of re-reading raw files to save tokens.
- **Library/Framework Docs**: Route to `context7` (`@upstash/context7-mcp`) FIRST for fresh docs/APIs instead of guessing.
- **Web Research / Perplexity**: Use `perplexity-docs` HTTP MCP for deep queries and Perplexity API specs.
- **Browser & End-to-End Testing**: Route page visits, UI scraping, and browser automation to `playwright`.
- **Security Scans**: Use `strix` MCP for vulnerability checks.
- **Claude & Anthropic Specs**: Use `claude-docs` MCP for API & Anthropic features.

## 3. SKILL ACTIVATION TRIGGERS
- **Ultra-Low Token Explanations**: Apply `caveman` style for maximum prose density and minimal word count.
- **Large Files / Logs**: Route to `headroom` / `peek` / `cco-*` to avoid context bloat.
- **CLI / Rust / Performance**: Use `security-guardian`, `performance`, `design-patterns`.

## 4. CONTEXT CONTROL & COST SAVINGS
- **Graph-First Navigation**: Always check `/graphify` output or `cco-anatomy` maps before opening files.
- Inspect large files using line offsets or `headroom` before reading whole files.
- Prefer targeted updates over replacing full source files.
- Keep session patch states compact.

## 5. ЛИМИТЫ
- Короткие ответы без воды. Нужные скиллы подтягивай по задаче, не жди автозапуска.
- Новая задача = новый чат. Handoff: в любом проекте веди PROGRESS.md в корне (сделано / дальше / решения / файлы в работе, до 15 строк, перезаписывай, не дописывай бесконечно). Обновляй после каждого этапа и перед концом сессии, не жди просьбы. Старт сессии: сначала PROGRESS.md, не история. STATE.md и handoff.md в скиллах = этот же файл.
- Файл или картинку, уже прочитанные в этом чате, не читай заново. Скриншоты только если текст/DOM не помогает, ширина до ~1000px.
- Рутину (тесты, тексты, переводы, правки по образцу) отдавай Haiku. Opus только архитектура и баги после двух неудач.
- Субагенты: haiku-worker (рутина), sonnet-dev (логика, ревью), opus-architect (архитектура, баги после 2 неудач). Усилие: низкое на рутине, высокое на архитектуре и сложных багах.
- План и отчёты только на задачах от 3 шагов.
- В Unreal-проекте читай Docs/ и граф, не весь Source.

# graphify
- **graphify** (`~/.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.
