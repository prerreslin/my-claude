"""Renders the live viewer for a hidden agent window into .runtime/viewer.png without showing any window.
python tests/render_viewer.py
"""
import asyncio
import os
import re
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
sys.coinit_flags = 0
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PySide6.QtWidgets import QApplication  # noqa: E402

from computer_mcp import win32 as w, workspace  # noqa: E402
from computer_mcp.config import store  # noqa: E402
from computer_mcp.overlay import Overlay  # noqa: E402
from computer_mcp.panel import QSS  # noqa: E402
from computer_mcp.viewer import Viewer  # noqa: E402
from mcp_client import session  # noqa: E402

w.SetProcessDpiAwarenessContext(w.DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)


async def main():
    base = Path(tempfile.gettempdir()) / f"cmcp_view_{uuid.uuid4().hex[:4]}"
    for name in ("Отчёты", "Фото", "Проект"):
        (base / name).mkdir(parents=True)
    (base / "смета.xlsx").write_text("x", encoding="utf-8")
    hwnd = 0
    try:
        async with session() as call:
            out = await call("open_app", name_or_path="explorer.exe", args=f'"{base}"', agent="research-2")
            hwnd = int(re.search(r"new window (0x[0-9A-F]+)", out).group(1), 16)
            found = await call("find", window=f"0x{hwnd:X}", query="Фото", role="ListItem", agent="research-2")
            eid = re.search(r"\[(e\d+)\]", found).group(1)
            res = await call("click", element_id=eid, agent="research-2")
            print(res)
            l, t, r, b = w.window_rect(hwnd)
            await asyncio.sleep(0.3)
            app = QApplication.instance() or QApplication(sys.argv)
            app.setStyleSheet(QSS)
            overlay = Overlay(store.get)
            import comtypes  # noqa: F401
            from computer_mcp import uia
            a = uia.auto()
            el = [e for e in a.descendants(a.root_of(hwnd), a.name_condition("Фото"))][0]
            rr = el.CurrentBoundingRectangle
            overlay.on_target({"agent": "research-2", "hwnd": hwnd, "wrect": [l, t, r, b],
                               "rect": [rr.left, rr.top, rr.right, rr.bottom], "verb": "click", "name": "Фото"})
            viewer = Viewer(overlay, hwnd, lambda h: None)
            viewer.resize(980, 640)
            for _ in range(30):
                app.processEvents()
                time.sleep(0.02)
            viewer.grab().save(str(ROOT / ".runtime" / "viewer.png"))
            print("hidden:", workspace.is_parked(hwnd), "offscreen:", workspace.is_offscreen(hwnd),
                  "fg is agent window:", w.GetForegroundWindow() == hwnd)
    finally:
        if hwnd and w.IsWindow(hwnd):
            w.PostMessageW(hwnd, w.WM_CLOSE, 0, 0)
        await asyncio.sleep(0.6)
        workspace.forget_dead()
        shutil.rmtree(base, ignore_errors=True)


asyncio.run(main())
