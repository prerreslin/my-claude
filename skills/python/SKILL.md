---
name: python
description: Use for Python scripts, packages, automation and tooling: venv, pip, pathlib, typing, pytest, packaging, Windows quirks (питон, скрипт, venv, pip).
---
# Python
- Use a virtual environment per project; pin dependencies in requirements.txt or pyproject.
- Prefer the standard library; add a package only when it clearly saves work.
- Use pathlib, f-strings, context managers; type hints on public functions.
- Windows: handle paths with pathlib, open text files with encoding="utf-8", prefer `py -3` over bare `python` in instructions.
- Scripts: a main() guarded by __name__, clear errors, no bare except.
- Test with pytest for anything beyond a throwaway script.
