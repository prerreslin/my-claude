"""Autotest: batch and the token-saving defaults, on a hidden Character Map window.

python tests/test_batch.py
"""
import asyncio
import re
import sys

from mcp_client import session

AGENT = "tests-batch"
results: list[bool] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"\n       {detail}"), flush=True)


async def main():
    async with session() as call:
        out = await call("open_app", name_or_path="charmap.exe", agent=AGENT)
        m = re.search(r"new window (0x[0-9A-Fa-f]+)", out)
        check("Character Map opened hidden", bool(m), out)
        if not m:
            return
        win = m.group(1)
        try:
            state = await call("get_state", window=win)
            check("get_state has no coordinates by default", not re.search(r" @-?\d+,-?\d+ ", state), state[:500])
            rects = await call("get_state", window=win, rects=True)
            check("get_state rects=true has coordinates", bool(re.search(r" @-?\d+,-?\d+ ", rects)), rects[:500])
            print(f"       get_state: {len(rects)} -> {len(state)} chars")

            edits = await call("find", window=win, role="Edit")
            edit = re.search(r"^\[(e\d+)\]", edits, re.M).group(1)
            res = await call("batch", agent=AGENT, steps=[
                {"tool": "type", "element_id": edit, "text": "привет", "clear": True},
                {"tool": "wait", "seconds": 0.2},
                {"tool": "read_text", "target": edit}])
            check("type + wait + read_text in one call", res.rstrip().endswith("привет") and "3 read_text:" in res, res)

            res = await call("batch", agent=AGENT, steps=[
                {"tool": "find", "window": win, "role": "CheckBox"}, {"tool": "click", "element_id": "$"}])
            check('"$" clicks the only match', "2 click: ok" in res, res)

            res = await call("batch", agent=AGENT, steps=[
                {"tool": "find", "window": win, "role": "Button"}, {"tool": "click", "element_id": "$"},
                {"tool": "key", "combo": "esc", "window": win}])
            check('"$" refuses several matches and stops', "needs exactly 1 match" in res and "3 key" not in res, res)

            res = await call("batch", steps=[
                {"tool": "click", "element_id": "e999999"}, {"tool": "read_text", "target": edit}])
            check("stops at the first error", "1 click: error" in res and "stopped at step 1 of 2" in res
                  and "read_text" not in res, res)
            for bad in ("run_command", "open_app", "close_window", "batch", None):
                res = await call("batch", steps=[{"tool": bad, "command": "echo hi"}])
                check(f"{bad} is refused in batch", "1 error: tool must be" in res, res)
            res = await call("batch", steps=[{"tool": "key", "combo": "a", "window": win, "repeat": 9999}])
            check("step arguments are validated", "1 error" in res, res)

            shot = await call("batch", steps=[{"tool": "screenshot", "window": win},
                                              {"tool": "screenshot", "window": win, "region": [0, 0, 200, 100]}])
            check("default scale is 0.45", "scale=0.45" in shot, shot)
            check("region keeps full scale", "200x100 scale=1 " in shot, shot)
            bad = await call("screenshot", window=win, region=[9000, 9000, 10, 10])
            check("region outside the window is an error", bad.startswith("error"), bad)

            listed = await call("list_windows", name="charmap")
            check("list_windows filter", win.lower() in listed.lower() and len(listed.splitlines()) == 1, listed)
            none = await call("list_windows", name="zzz-no-such-window")
            check("list_windows filter without matches", none.startswith("no window matches"), none)

            page = await call("read_text", target=win, max_chars=200)
            check("read_text max_chars pages and tells how to go on", "max_chars=200)" in page, page)
        finally:
            await call("close_window", window=win, force=True, agent=AGENT)


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if results and all(results) else 1)
