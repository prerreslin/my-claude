---
name: code-review
description: Use when asked to review code, a diff or a pull request, or to check a change for problems (ревью, проверь код, что не так с кодом).
---
# Code review
- Read the whole change and its context before commenting.
- Check in this order: correctness and edge cases, security (input, secrets, injection), error handling, tests, readability, performance.
- Report findings ranked by severity. Each one: where, what goes wrong with a concrete input, suggested fix. Skip style nitpicks unless asked.
- Say plainly if you found nothing serious. Do not invent problems.
