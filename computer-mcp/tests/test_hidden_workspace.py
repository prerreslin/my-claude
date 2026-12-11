"""Autotest: hidden agent workspace. Invisible to the user: nothing appears on screen, focus is not touched.
python tests/test_hidden_workspace.py
"""
import asyncio
import base64
import re
import shutil
import sys
import threading
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import win32 as w, workspace  # noqa: E402
from mcp_client import session  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail and not ok else ""), flush=True)


async def wait_title(hwnd: int, part: str, timeout: float = 6) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if part in w.window_text(hwnd):
            return True
        await asyncio.sleep(0.2)
    return False


async def main():
    base = Path(tempfile.gettempdir()) / f"cmcp_hidden_{uuid.uuid4().hex[:6]}"
    (base / "inner_folder").mkdir(parents=True)
    (base / "inner_folder" / "deep.txt").write_text("x", encoding="utf-8")
    (base / "note.txt").write_text("x", encoding="utf-8")
    hwnd = 0
    fg = w.GetForegroundWindow()
    seen_onscreen = []

    async def watch():
        while True:
            for h in workspace.parked() or {}:
                pass
            if hwnd and w.IsWindowVisible(hwnd) and not workspace.is_offscreen(hwnd):
                seen_onscreen.append(time.monotonic())
            await asyncio.sleep(0.02)

    launch_flash: list[tuple] = []
    stop = threading.Event()

    focus_ms: list[float] = []

    def launch_watch():
        from computer_mcp.windows import top_level_hwnds
        stolen_since = None
        while not stop.is_set():
            fg_now = w.GetForegroundWindow()
            if base.name in w.window_text(fg_now):
                stolen_since = stolen_since or time.monotonic()
            elif stolen_since:
                focus_ms.append((time.monotonic() - stolen_since) * 1000)
                stolen_since = None
            for h in top_level_hwnds():
                if base.name in w.window_text(h) and w.IsWindowVisible(h) and not workspace.is_offscreen(h):
                    launch_flash.append((h, w.window_rect(h), round(time.monotonic(), 3)))
            time.sleep(0.002)
        if stolen_since:
            focus_ms.append((time.monotonic() - stolen_since) * 1000)

    threading.Thread(target=launch_watch, daemon=True).start()
    try:
        async with session() as call:
            out = await call("open_app", name_or_path="explorer.exe", args=f'"{base}"', agent="tester")
            stop.set()
            time.sleep(0.05)
            longest = max(focus_ms, default=0)
            print(f"       info: keyboard focus on agent window: {len(focus_ms)} times, longest {longest:.0f} ms")
            check("agent window held keyboard focus < 20 ms", longest < 20, f"{focus_ms}")
            check("no on-screen flash during launch", not launch_flash,
                  f"{len(launch_flash)} samples (5 ms apart) on screen, first {launch_flash[:1]}")
            m = re.search(r"new window (0x[0-9A-F]+) .*hidden\(agent workspace\)", out)
            check("explorer opened hidden", m is not None, out)
            if not m:
                return
            hwnd = int(m.group(1), 16)
            watcher = asyncio.create_task(watch())
            check("window is off-screen", workspace.is_offscreen(hwnd), str(w.window_rect(hwnd)))
            check("window not minimized (full UI tree)", not w.IsIconic(hwnd))
            check("agent window never took focus", w.GetForegroundWindow() != hwnd)
            win = f"0x{hwnd:X}"
            listed = await call("list_windows")
            check("list_windows marks it hidden", f"0x{hwnd:X}" in listed and "hidden(agent workspace)" in listed, listed)

            found = await call("find", window=win, query="note.txt", role="ListItem", agent="tester")
            item = re.search(r"\[(e\d+)\] ListItem", found)
            check("find works in hidden window", item is not None, found)
            res = await call("click", element_id=item.group(1), agent="tester")
            check("click selects", "via uia:select" in res, res)
            found = await call("find", window=win, query="inner_folder", role="ListItem", agent="tester")
            folder = re.search(r"\[(e\d+)\] ListItem", found)
            res = await call("double_click", element_id=folder.group(1), agent="tester")
            check("double_click opens folder", res.startswith("ok:") and await wait_title(hwnd, "inner_folder"), res)
            found = await call("find", window=win, query="deep.txt", agent="tester")
            check("folder content visible", "deep.txt" in found, found)

            shot = await call("screenshot", window=win, scale=0.4, agent="tester")
            check("screenshot of hidden window", "via printwindow" in shot or "via screen" in shot, shot)

            check("stayed off-screen the whole time", workspace.is_offscreen(hwnd) and not seen_onscreen,
                  f"on-screen samples: {len(seen_onscreen)}")
            check("agent window still has no focus", w.GetForegroundWindow() != hwnd)
            watcher.cancel()
    finally:
        if hwnd and w.IsWindow(hwnd):
            w.PostMessageW(hwnd, w.WM_CLOSE, 0, 0)
        await asyncio.sleep(0.6)
        workspace.forget_dead()
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)
