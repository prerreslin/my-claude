"""Autotest: type "Hello World" into a minimized Notepad while its keyboard layout is Russian.

Runs through the real MCP server over stdio. Opens a temp .txt in Notepad (new window or new tab),
works only with that file, saves it, checks the bytes on disk, closes the tab.
python tests/test_notepad_ru.py [--no-sendinput]
"""
import asyncio
import re
import sys
import tempfile
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import win32 as w  # noqa: E402
from mcp_client import session  # noqa: E402

RU = "00000419"
results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail else ""), flush=True)


def layout_of(hwnd: int) -> int:
    tid, _ = w.thread_pid(hwnd)
    return (w.GetKeyboardLayout(tid) or 0) & 0xFFFF


async def find_window(call, stem: str, timeout: float = 10) -> int | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for line in (await call("list_windows")).splitlines():
            if stem in line:
                return int(line.split()[0], 16)
        await asyncio.sleep(0.5)
    return None


def element_id(text: str, role: str) -> str | None:
    m = re.search(r"\[(e\d+)\] " + role, text)
    return m.group(1) if m else None


async def main(use_sendinput: bool):
    stem = f"cmcp_test_{uuid.uuid4().hex[:8]}"
    path = Path(tempfile.gettempdir()) / f"{stem}.txt"
    path.write_text("", encoding="utf-8")
    async with session() as call:
        out = await call("open_app", name_or_path="notepad.exe", args=f'"{path}"')
        print(out)
        hwnd = await find_window(call, stem)
        check("notepad window with test file found", hwnd is not None, out)
        if hwnd is None:
            return
        win = f"0x{hwnd:X}"
        was_max = bool(w.IsZoomed(hwnd))

        old_hkl = w.GetKeyboardLayout(w.thread_pid(hwnd)[0])
        ru = w.LoadKeyboardLayoutW(RU, 0)
        w.PostMessageW(hwnd, w.WM_INPUTLANGCHANGEREQUEST, 0, ru)
        await asyncio.sleep(0.5)
        check("notepad keyboard layout is Russian", layout_of(hwnd) == 0x419, f"layout=0x{layout_of(hwnd):04X}")

        w.ShowWindow(hwnd, w.SW_MINIMIZE)
        await asyncio.sleep(0.5)
        check("notepad minimized", bool(w.IsIconic(hwnd)))

        found = await call("find", window=win, role="Document")
        doc = element_id(found, "Document")
        check("find Document element", doc is not None, found)
        if not doc:
            return

        res = await call("type", element_id=doc, text="Hello World", clear=True)
        check("type 'Hello World' (clear) in background", res.startswith("ok:") and "verified" in res, res)
        txt = await call("read_text", target=doc)
        check("read_text returns exactly 'Hello World'", txt.splitlines()[-1] == "Hello World", txt)
        check("window still minimized (no focus steal)", bool(w.IsIconic(hwnd)))

        res = await call("key", combo="end", element_id=doc)
        check("key 'end' in background", res.startswith("ok:"), res)
        res = await call("type", element_id=doc, text=" и Привет 123")
        check("append mixed Latin/Cyrillic text in background", res.startswith("ok:"), res)
        res = await call("key", combo="enter", element_id=doc)
        check("key 'enter' in background", res.startswith("ok:"), res)
        res = await call("type", element_id=doc, text="line2")
        check("type on new line", res.startswith("ok:"), res)
        txt = await call("read_text", target=doc)
        body = "\n".join(txt.splitlines()[2:])
        check("text is 'Hello World и Привет 123\\nline2'", body == "Hello World и Привет 123\nline2", repr(body))

        if use_sendinput:
            res = await call("type", element_id=doc, text=" Hello SendInput", method="sendinput")
            check("Unicode SendInput under Russian layout", res.startswith("ok:") and "verified" in res, res)
            check("window minimized again after real input", bool(w.IsIconic(hwnd)))

        w.ShowWindow(hwnd, 3 if was_max else w.SW_RESTORE)
        await asyncio.sleep(0.5)
        res = await call("key", combo="ctrl+s", window=win)
        check("ctrl+s (real input, VK combo works under RU layout)", res.startswith("ok:"), res)
        await asyncio.sleep(1.0)
        saved = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
        expected = "Hello World и Привет 123\nline2" + (" Hello SendInput" if use_sendinput else "")
        check("file on disk has the typed text", saved == expected, repr(saved))

        if stem in w.window_text(hwnd):
            res = await call("key", combo="ctrl+w", window=win)
            check("close test tab", res.startswith("ok:"), res)
        w.PostMessageW(hwnd, w.WM_INPUTLANGCHANGEREQUEST, 0, old_hkl) if w.IsWindow(hwnd) else None
    path.unlink(missing_ok=True)


if __name__ == "__main__":
    asyncio.run(main("--no-sendinput" not in sys.argv))
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)
