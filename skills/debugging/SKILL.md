---
name: debugging
description: Use when something is broken, crashes, behaves wrongly or fails a test: finding root causes of bugs and errors (баг, ошибка, не работает, краш, падает).
---
# Debugging
1. Get the exact error text, steps and environment. Reproduce it before changing anything.
2. Narrow down: which input, which commit, which layer. Bisect rather than guess.
3. State a hypothesis, test it with a cheap check (log, print, small script), then conclude.
4. Fix the root cause, not the symptom. Add a test or check that would have caught it.
5. Re-run the original reproduction and report the real result.
Do not change several things at once. If two attempts fail, step back and re-read the error and the code path.
