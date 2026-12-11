"""Autotest: get_state filters on Paint: max_lines, groups, popup windows.

Opens Paint hidden (default), checks truncation, a group filter picked from the listed names, and
whether a ribbon click produces a "popup 0x" line (reported as WARN when none appears). Closes Paint
without saving at the end, even on failure.
python tests/test_get_state_filters.py
"""
import asyncio
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import win32 as w  # noqa: E402
from mcp_client import session  # noqa: E402

AGENT = "tests-state"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail else ""), flush=True)


def warn(msg: str):
    print(f"[WARN] {msg}", flush=True)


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
    out = await call("open_app", name_or_path="mspaint.exe", agent=AGENT)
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


def group_names(text: str) -> list[str]:
    m = re.search(r"named groups: (.*?)(?: \.\.\.)?\)", text)
    if not m:
        return []
    return [n.strip() for n in m.group(1).split(",") if n.strip()]


async def close_paint(call, win: str, hwnd: int):
    w.PostMessageW(hwnd, w.WM_CLOSE, 0, 0)  # posted alt+f4 lands on a XAML InputSiteWindowClass child and is ignored
    await asyncio.sleep(1.0)
    for name in ("Не сохранять", "Don't save"):
        found = await call("find", window=win, query=name, role="Button", agent=AGENT)
        m = re.search(r"\[(e\d+)\]", found)
        if m:
            await call("click", element_id=m.group(1), method="uia", agent=AGENT)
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
            check("Paint window opened", hwnd is not None, out)
            if hwnd is None:
                return
            win = f"0x{hwnd:X}"
            await asyncio.sleep(1.5)

            capped = await call("get_state", window=win, max_lines=40, agent=AGENT)
            check("max_lines=40 gives 'truncated at 40'", "truncated at 40" in capped,
                  capped.splitlines()[-1] if capped else "empty output")

            full = await call("get_state", window=win, agent=AGENT)
            names = group_names(capped) or group_names(full)
            if not names:
                names = re.findall(r'(?:Group|ToolBar|Pane|Tab|Menu) "([^"]+)"', full)
            check("named groups listed", bool(names), capped[-200:])

            if names:
                name = names[0]
                filtered = await call("get_state", window=win, groups=[name], agent=AGENT)
                check(f"groups=[{name!r}] prints path line", "path:" in filtered, filtered[:200])
                check("groups output is shorter than full tree", len(filtered) < len(full),
                      f"{len(filtered)} vs {len(full)} chars")

            text_btn = None
            for query, role in (("Текст", "SplitButton"), ("Text", "SplitButton"),
                                ("Текст", "Button"), ("Text", "Button")):
                found = await call("find", window=win, query=query, role=role, agent=AGENT)
                m = re.search(r"\[(e\d+)\]", found)
                if m:
                    text_btn = m.group(1)
                    break

            if text_btn is None:
                warn("no Text/Текст SplitButton or Button found, popup check skipped")
            else:
                res = await call("click", element_id=text_btn, method="uia", agent=AGENT)
                print(f"       click: {res}", flush=True)
                await asyncio.sleep(1.0)
                state = await call("get_state", window=win, agent=AGENT)
                if "popup 0x" in state:
                    check("popup 0x line appears after ribbon click", True)
                elif 'Pane "PopupHost"' in state:
                    check("XAML popup shown inside the main tree after ribbon click", True)
                else:
                    warn("no 'popup 0x' line after clicking Text (no popup opened)")
                await call("key", combo="escape", window=win, method="postmessage", agent=AGENT)
        finally:
            if hwnd is not None:
                await close_paint(call, win, hwnd)


if __name__ == "__main__":
    asyncio.run(main())
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)
