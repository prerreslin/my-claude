"""One-shot installer: venv + dependencies + registration in Claude Code, Codex and Claude Desktop.
Usage: python install.py   (Windows, Python 3.10+; re-running is safe)
"""
import glob
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PY = ROOT / ".venv" / "Scripts" / "python.exe"
SERVER = ROOT / "server.py"
NAME = "computer-mcp"


def run(cmd, **kw):
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def main() -> int:
    if os.name != "nt":
        sys.exit("computer-mcp works on Windows 11 only (UI Automation).")
    if sys.version_info < (3, 10):
        sys.exit(f"Python 3.10+ needed, found {sys.version.split()[0]}. Install Python 3.12 from python.org.")

    if not VENV_PY.exists():
        print("creating .venv ...")
        subprocess.run([sys.executable, "-m", "venv", str(ROOT / ".venv")], check=True)
    print("installing dependencies (PySide6 is big, wait a few minutes) ...")
    subprocess.run([str(VENV_PY), "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")], check=True)

    py, srv = str(VENV_PY), str(SERVER)

    claude = shutil.which("claude")
    if claude:
        run([claude, "mcp", "remove", NAME, "--scope", "user"])  # ignore "not found"
        r = run([claude, "mcp", "add", NAME, "--scope", "user", "--", py, srv])
        print("Claude Code:", "registered" if r.returncode == 0 else "FAILED " + r.stderr.strip())
    else:
        print("Claude Code: `claude` not found, skipped")

    codex = shutil.which("codex")
    if codex:
        run([codex, "mcp", "remove", NAME])
        r = run([codex, "mcp", "add", NAME, "--", py, srv])
        print("Codex:", "registered" if r.returncode == 0 else "FAILED " + r.stderr.strip())
    else:
        print("Codex: `codex` not found, skipped")

    appdata, local = os.environ.get("APPDATA", ""), os.environ.get("LOCALAPPDATA", "")
    cfgs = glob.glob(os.path.join(local, "Claude-Data", "*", "claude_desktop_config.json"))
    cfgs += glob.glob(os.path.join(appdata, "Claude", "claude_desktop_config.json"))
    for cfg in cfgs:
        p = Path(cfg)
        data = json.loads(p.read_text(encoding="utf-8") or "{}")
        data.setdefault("mcpServers", {})[NAME] = {"command": py, "args": [srv]}
        shutil.copy(p, p.with_suffix(".json.bak"))
        p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        print("Claude Desktop: registered in", p)
    if not cfgs:
        print("Claude Desktop: config not found, skipped")

    r = run([py, str(ROOT / "tests" / "mcp_client.py"), "list_windows"], timeout=120)
    print("self-check:", "OK" if r.returncode == 0 else "FAILED\n" + (r.stderr or r.stdout)[-800:])
    print("Done. Fully restart Claude / Codex (Desktop: tray icon -> Quit), then ask: 'show window list'.")
    return 0 if r.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
