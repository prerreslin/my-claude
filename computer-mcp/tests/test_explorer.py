"""Autotest: Explorer, visible and minimized. Creates a temp folder, navigates and selects via UIA only.
python tests/test_explorer.py
"""
import asyncio
import re
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import win32 as w  # noqa: E402
from mcp_client import session  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail and not ok else ""), flush=True)


def first_id(text: str, role: str, name: str) -> str | None:
    m = re.search(r"\[(e\d+)\] " + role + r' "' + re.escape(name) + '"', text)
    return m.group(1) if m else None


async def wait_title(hwnd: int, part: str, timeout: float = 6) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if part in w.window_text(hwnd):
            return True
        await asyncio.sleep(0.25)
    return False


async def main():
    base = Path(tempfile.gettempdir()) / f"cmcp_dir_{uuid.uuid4().hex[:6]}"
    (base / "inner_folder").mkdir(parents=True)
    (base / "inner_folder" / "deep.txt").write_text("x", encoding="utf-8")
    (base / "note.txt").write_text("x", encoding="utf-8")
    hwnd = 0
    try:
        async with session() as call:
            out = await call("open_app", name_or_path="explorer.exe", args=f'"{base}"', hidden=False)
            m = re.search(r"(?:new window|existing window changed \(new tab\?\):) (0x[0-9A-F]+) \"[^\"]*" + base.name, out)
            check("explorer window opened", m is not None, out)
            if not m:
                return
            hwnd = int(m.group(1), 16)
            win = f"0x{hwnd:X}"
            await asyncio.sleep(1.0)

            state = await call("get_state", window=win)
            check("get_state lists the files", "inner_folder" in state and "note.txt" in state, state[:1500])
            found = await call("find", window=win, query="note.txt", role="ListItem")
            item = first_id(found, "ListItem", "note.txt")
            check("find ListItem note.txt", item is not None, found)
            res = await call("click", element_id=item)
            check("click selects note.txt (uia:select, does not open it)", "via uia:select" in res, res)

            w.ShowWindow(hwnd, w.SW_MINIMIZE)
            await asyncio.sleep(0.6)
            found = await call("find", window=win, query="inner_folder", role="ListItem")
            folder = first_id(found, "ListItem", "inner_folder")
            check("minimized Explorer is moved to the hidden workspace and searchable", folder is not None and "agent workspace" in found, found)
            check("explorer did not take focus", w.GetForegroundWindow() != hwnd)
            res = await call("click", element_id=folder)
            check("click selects folder in background", "selected" in res, res)
            res = await call("double_click", element_id=folder)
            ok = res.startswith("ok:") and await wait_title(hwnd, "inner_folder")
            check("double_click opens folder in background", ok, res + f" | title={w.window_text(hwnd)!r}")
            check("still no focus steal", w.GetForegroundWindow() != hwnd)
            found = await call("find", window=win, query="deep.txt", role="ListItem")
            check("new folder content visible", "deep.txt" in found, found)
            found = await call("find", window=win, query="Назад", role="Button")
            if "[e" not in found:
                found = await call("find", window=win, query="Back", role="Button")
            btn = re.search(r"\[(e\d+)\] Button", found)
            res = await call("click", element_id=btn.group(1)) if btn else found
            back = res.startswith("ok:") and await wait_title(hwnd, base.name)
            check("Back button via UIA navigates back in background", back, res + f" | title={w.window_text(hwnd)!r}")
            check("no focus steal after Back", w.GetForegroundWindow() != hwnd)
            res = await call("key", combo="alt+left", window=win)
            print(f"       info: alt+left in background -> {res}")
    finally:
        if hwnd and w.IsWindow(hwnd):
            w.PostMessageW(hwnd, w.WM_CLOSE, 0, 0)
        await asyncio.sleep(0.5)
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)
