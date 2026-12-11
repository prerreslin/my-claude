"""Autotest: several agents at once, all in the hidden workspace (invisible to the user).
- agents A and B share one MCP session (like subagents of one Claude Code session),
- agent C uses a second session (a second server process, like another Claude window),
- A and B also click concurrently in the same window to check per-window serialization.
python tests/test_parallel_agents.py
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
from computer_mcp import win32 as w, workspace  # noqa: E402
from mcp_client import session  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail and not ok else ""), flush=True)


def make_dir(tag: str) -> Path:
    base = Path(tempfile.gettempdir()) / f"cmcp_par_{tag}_{uuid.uuid4().hex[:4]}"
    for i in range(3):
        (base / f"folder_{i}").mkdir(parents=True)
        (base / f"folder_{i}" / f"inside_{i}.txt").write_text("x", encoding="utf-8")
    return base


async def agent_work(call, name: str, base: Path, log: list) -> int:
    t_open = time.monotonic()
    out = await call("open_app", name_or_path="explorer.exe", args=f'"{base}"', agent=name)
    log.append((name, "open_app", t_open, time.monotonic(), out.startswith("ok:")))
    m = re.search(r"new window (0x[0-9A-F]+)", out)
    if not m:
        raise AssertionError(f"{name}: no window: {out}")
    hwnd = int(m.group(1), 16)
    win = f"0x{hwnd:X}"
    for i in range(3):
        t0 = time.monotonic()
        found = await call("find", window=win, query=f"folder_{i}", role="ListItem", agent=name)
        eid = re.search(r"\[(e\d+)\] ListItem", found).group(1)
        res = await call("click", element_id=eid, agent=name)
        log.append((name, "click", t0, time.monotonic(), not res.startswith("error")))
    return hwnd


async def main():
    dirs = {n: make_dir(n) for n in ("A", "B", "C")}
    hwnds: list[int] = []
    log: list[tuple] = []
    try:
        async with session() as s1, session() as s2:
            t0 = time.monotonic()
            got = await asyncio.gather(
                agent_work(s1, "agent-A", dirs["A"], log),
                agent_work(s1, "agent-B", dirs["B"], log),
                agent_work(s2, "agent-C", dirs["C"], log),
                return_exceptions=True)
            took = time.monotonic() - t0
            errors = [g for g in got if isinstance(g, Exception)]
            check("three agents finished without errors", not errors, repr(errors))
            hwnds = [g for g in got if isinstance(g, int)]
            check("each agent got its own hidden window", len(set(hwnds)) == 3 and
                  all(workspace.is_parked(h) for h in hwnds))
            clicks = [x for x in log if x[1] == "click"]
            check("all 9 clicks succeeded", len(clicks) == 9 and all(x[4] for x in clicks), repr(log))
            overlaps = sum(1 for a in log for b in log if a[0] != b[0] and a[2] < b[3] and b[2] < a[3]
                           and "click" in (a[1], b[1]))
            check("one agent clicks while another is still launching (parallel)", overlaps > 0,
                  f"took {took:.1f}s")

            if len(hwnds) == 3:
                win = f"0x{hwnds[0]:X}"
                f1 = await s1("find", window=win, query="folder_1", role="ListItem", agent="agent-A")
                f2 = await s1("find", window=win, query="folder_2", role="ListItem", agent="agent-B")
                e1 = re.search(r"\[(e\d+)\]", f1).group(1)
                e2 = re.search(r"\[(e\d+)\]", f2).group(1)
                r1, r2 = await asyncio.gather(s1("click", element_id=e1, agent="agent-A"),
                                              s2_click(s2, win, "folder_2"))
                check("two agents clicking in one window both succeed (serialized)",
                      not r1.startswith("error") and not r2.startswith("error"), f"{r1} | {r2}")
            log_lines = (Path(__file__).resolve().parent.parent / "logs" / "actions.jsonl").read_text(
                encoding="utf-8").splitlines()[-40:]
            check("log records agent names", any('"agent": "agent-C"' in ln for ln in log_lines))
    finally:
        for h in hwnds:
            if w.IsWindow(h):
                w.PostMessageW(h, w.WM_CLOSE, 0, 0)
        await asyncio.sleep(0.8)
        workspace.forget_dead()
        for d in dirs.values():
            shutil.rmtree(d, ignore_errors=True)


async def s2_click(s2, win: str, name: str) -> str:
    found = await s2("find", window=win, query=name, role="ListItem", agent="agent-C")
    return await s2("click", element_id=re.search(r"\[(e\d+)\]", found).group(1), agent="agent-C")


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)
