---
name: git-workflow
description: Use for git tasks: commits, branches, merges, rebases, resolving conflicts, undoing mistakes, .gitignore (гит, коммит, ветка, конфликт).
---
# Git workflow
- Check `git status` and `git diff` before committing. Small, focused commits with a clear imperative message.
- Never commit secrets, keys, .env files or large build output; add them to .gitignore.
- Never force-push, reset --hard, or delete branches without the user's explicit yes. Explain the effect first.
- To undo: prefer `git restore`, `git revert` or a new branch over history rewriting on shared branches.
- Conflicts: show the conflicting hunks, explain both sides, resolve, then run the tests.
