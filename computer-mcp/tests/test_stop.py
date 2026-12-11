"""Autotest: emergency stop hotkey and Resume. Presses Ctrl+Alt+Pause for real: run while away from the PC.
python tests/test_stop.py
"""
import asyncio
import sys
import time
from pathlib import Path

sys.coinit_flags = 0
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from computer_mcp import inputsim, uia, windows  # noqa: E402
from mcp_client import session  # noqa: E402

results: list[bool] = []


def check(name: str, ok: bool, detail: str = ""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"\n       {detail}" if detail and not ok else ""), flush=True)


def press_panel_button(name: str) -> bool:
    panel = next((x for x in windows.list_windows() if "computer-mcp control" in x.title), None)
    if panel is None:
        return False
    a = uia.auto()
    for el in a.descendants(a.root_of(panel.hwnd), a.name_condition(name)):
        p = uia.pattern(el, "invoke")
        if p is not None:
            p.Invoke()
            return True
    return False


async def main():
    async with session() as call:
        first = await call("list_windows")
        check("server answers before stop", not first.startswith("stopped"), first[:120])
        inputsim.send_combo(["ctrl", "alt"], 0x13)
        await asyncio.sleep(0.8)
        t0 = time.monotonic()
        res = await call("list_windows")
        check("Ctrl+Alt+Pause stops all calls", res.startswith("stopped by user"), res[:160])
        check("stopped call returns immediately", time.monotonic() - t0 < 1.0)
        res = await call("open_app", name_or_path="notepad.exe")
        check("actions are refused while stopped", res.startswith("stopped by user"), res[:160])
        check("panel Resume button pressed", press_panel_button("Продолжить"))
        await asyncio.sleep(0.6)
        res = await call("list_windows")
        check("calls work again after Resume", not res.startswith("stopped"), res[:160])


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)
