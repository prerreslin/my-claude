"""Autotest: draw in Paint through the MCP server.

Opens Paint (visible only with CMCP_REAL_INPUT_TESTS=1, else hidden), finds the canvas, then drag (2-point line, 5-point polyline) and click_at.
Background steps use method="postmessage". Real-input steps (method="sendinput") run only with
CMCP_REAL_INPUT_TESTS=1. Paint is closed without saving at the end, even on failure.
python tests/test_draw_paint.py
"""
import asyncio
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import win32 as w  # noqa: E402
from mcp_client import session  # noqa: E402

AGENT = "tests-paint"
REAL_INPUT = os.environ.get("CMCP_REAL_INPUT_TESTS") == "1"
results: list[tuple[str, bool, str]] = []

RECT_RE = re.compile(r"\[(e\d+)\].*?@(-?\d+),(-?\d+) (\d+)x(\d+)")
ROLE_RE = re.compile(r"\[(e\d+)\]\s+([A-Za-z]+)")


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail else ""), flush=True)


def parse_rects(text: str) -> list[tuple[str, int, int, int, int]]:
    out = []
    for line in text.splitlines():
        m = RECT_RE.search(line)
        if not m:
            continue
        role = ROLE_RE.search(line)
        out.append((role.group(2) if role else "", *(int(v) for v in m.groups()[1:])))
    return out


async def paint_windows(call) -> set[int]:
    found = set()
    for line in (await call("list_windows")).splitlines():
        parts = line.split()
        if parts and "paint" in line.lower():
            try:
                found.add(int(parts[0], 16))
            except ValueError:
                continue
    return found


async def open_paint(call) -> tuple[int | None, str]:
    before = await paint_windows(call)
    out = await call("open_app", name_or_path="mspaint.exe", hidden=not REAL_INPUT, agent=AGENT)
    m = re.search(r"new window (0x[0-9A-Fa-f]+)", out)
    if m:
        return int(m.group(1), 16), out
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        new = await paint_windows(call) - before
        if new:
            return min(new), out
        await asyncio.sleep(0.5)
    return None, out


async def find_canvas(call, win: str, timeout: float = 10) -> tuple[int, int, int, int] | None:
    deadline = time.monotonic() + timeout
    while True:
        for role in ("Group", "Pane", "Custom", "Image"):
            for query in ("Холст", "Canvas", "canvas"):
                text = await call("find", window=win, query=query, role=role, agent=AGENT)
                for _, x, y, cw, ch in parse_rects(text):
                    if cw * ch >= 10000:
                        return x, y, cw, ch
        if time.monotonic() > deadline:
            break
        await asyncio.sleep(0.5)
    state = await call("get_state", window=win, rects=True, agent=AGENT)
    cands = [(cw * ch, x, y, cw, ch) for role, x, y, cw, ch in parse_rects(state)
             if role in ("Pane", "Custom", "Image", "Document") and cw * ch >= 10000]
    if not cands:
        return None
    _, x, y, cw, ch = max(cands)
    return x, y, cw, ch


def at(rect: tuple[int, int, int, int], fx: float, fy: float) -> list[int]:
    x, y, cw, ch = rect
    return [x + int(cw * fx), y + int(ch * fy)]


def judge(name: str, res: str, method: str):
    if res.startswith("ok:") and "changed: true" in res:
        check(f"{name} changes canvas", True, res)
    elif method == "postmessage" and res.startswith("unverified:") and "changed: false" in res:
        print(f"[WARN] {name}: background messages had no effect (WinUI canvas wants real pointer input)\n"
              f"       {res}", flush=True)
        check(f"{name} reports unverified honestly", True)
    else:
        check(f"{name} changes canvas", False, res)


async def draw_steps(call, win: str, rect, method: str, label: str):
    line = [at(rect, 0.25, 0.3), at(rect, 0.75, 0.3)]
    poly = [at(rect, fx, fy) for fx, fy in ((0.2, 0.6), (0.35, 0.45), (0.5, 0.65), (0.65, 0.45), (0.8, 0.6))]
    click = at(rect, 0.5, 0.85)

    res = await call("drag", window=win, points=line, coords="screen", method=method, agent=AGENT)
    judge(f"{label}: 2-point line", res, method)

    res = await call("drag", window=win, points=poly, coords="screen", method=method, agent=AGENT)
    judge(f"{label}: 5-point polyline", res, method)

    res = await call("click_at", window=win, x=click[0], y=click[1], coords="screen",
                     method=method, agent=AGENT)
    judge(f"{label}: click_at inside canvas", res, method)


async def close_paint(call, win: str, hwnd: int):
    w.PostMessageW(hwnd, w.WM_CLOSE, 0, 0)  # posted alt+f4 lands on a XAML InputSiteWindowClass child and is ignored
    await asyncio.sleep(1.0)
    for name in ("Не сохранять", "Don't save"):
        found = await call("find", window=win, query=name, role="Button", agent=AGENT)
        m = re.search(r"\[(e\d+)\]", found)
        if m:
            res = await call("click", element_id=m.group(1), method="uia", agent=AGENT)
            print(f"       close dialog click: {res}", flush=True)
            break
    await asyncio.sleep(1.0)
    check("Paint closed without saving", not w.IsWindow(hwnd))


async def main():
    async with session() as call:
        hwnd = None
        win = ""
        try:
            hwnd, out = await open_paint(call)
            print(out, flush=True)
            check(f"Paint window opened (hidden={not REAL_INPUT})", hwnd is not None, out)
            if hwnd is None:
                return
            win = f"0x{hwnd:X}"
            await asyncio.sleep(1.5)

            rect = await find_canvas(call, win)
            check("canvas found", rect is not None and rect[2] * rect[3] >= 10000, repr(rect))
            if rect is None:
                return

            await draw_steps(call, win, rect, "postmessage", "background")

            if REAL_INPUT:
                await draw_steps(call, win, rect, "sendinput", "real input")
            else:
                print("SKIP real input (set CMCP_REAL_INPUT_TESTS=1)", flush=True)
        finally:
            if hwnd is not None:
                await close_paint(call, win, hwnd)


if __name__ == "__main__":
    asyncio.run(main())
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)
