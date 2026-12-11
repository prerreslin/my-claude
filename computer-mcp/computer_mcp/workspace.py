"""Hidden agent workspace: windows parked outside the visible screen.

Parked windows stay restored (not minimized, not cloaked), so every app keeps a full UI tree and renders,
but the user never sees them. Agent-launched windows also lose their taskbar button.
State is shared by all servers and the panel through .runtime/parked.json under a named mutex.
"""
import ctypes
import json
import threading
import time

import comtypes
import comtypes.client
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
from ctypes import wintypes as wt

from . import inputsim
from . import win32 as w
from .config import ROOT

STATE = ROOT / ".runtime" / "parked.json"
GAP = 400


class ITaskbarList(IUnknown):
    _iid_ = GUID("{56FDF342-FD6D-11d0-958A-006097C9A090}")
    _methods_ = [
        COMMETHOD([], HRESULT, "HrInit"),
        COMMETHOD([], HRESULT, "AddTab", (["in"], wt.HWND, "hwnd")),
        COMMETHOD([], HRESULT, "DeleteTab", (["in"], wt.HWND, "hwnd")),
        COMMETHOD([], HRESULT, "ActivateTab", (["in"], wt.HWND, "hwnd")),
        COMMETHOD([], HRESULT, "SetActiveAlt", (["in"], wt.HWND, "hwnd")),
    ]


def _taskbar(hwnd: int, show: bool) -> bool:
    try:
        tb = comtypes.client.CreateObject(GUID("{56FDF344-FD6D-11d0-958A-006097C9A090}"), interface=ITaskbarList)
        tb.HrInit()
        tb.AddTab(hwnd) if show else tb.DeleteTab(hwnd)
        return True
    except (OSError, comtypes.COMError):
        return False


def _load() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _lock():
    return w.NamedLock("parked", 5)


def parked() -> dict[int, dict]:
    with _lock():
        data = _load()
    live = {int(k): v for k, v in data.items() if w.IsWindow(int(k))}
    return live


def is_parked(hwnd: int) -> bool:
    return hwnd in parked()


def _placement(hwnd: int) -> w.WINDOWPLACEMENT:
    p = w.WINDOWPLACEMENT(length=ctypes.sizeof(w.WINDOWPLACEMENT))
    w.GetWindowPlacement(hwnd, ctypes.byref(p))
    return p


def set_noactivate(hwnd: int, on: bool) -> None:
    """WS_EX_NOACTIVATE keeps a hidden window from ever becoming the foreground window,
    so the user's keystrokes never land in it."""
    ex = w.GetWindowLongPtrW(hwnd, w.GWL_EXSTYLE)
    new = ex | w.WS_EX_NOACTIVATE if on else ex & ~w.WS_EX_NOACTIVATE
    if new != ex:
        w.SetWindowLongPtrW(hwnd, w.GWL_EXSTYLE, new)


def _no_animation(hwnd: int) -> None:
    on = wt.BOOL(True)
    w.DwmSetWindowAttribute(hwnd, w.DWMWA_TRANSITIONS_FORCEDISABLED, ctypes.byref(on), ctypes.sizeof(on))


def move_offscreen(hwnd: int) -> None:
    """Restore (if needed) straight into a spot left of the virtual screen, without activation."""
    p = _placement(hwnd)
    n = p.rcNormalPosition
    width, height = max(n.right - n.left, 400), max(n.bottom - n.top, 300)
    vx, vy, _, _ = w.virtual_screen()
    x, y = vx - width - GAP, vy
    _no_animation(hwnd)
    if w.IsIconic(hwnd) or w.IsZoomed(hwnd):
        q = w.WINDOWPLACEMENT(length=ctypes.sizeof(w.WINDOWPLACEMENT), showCmd=w.SW_SHOWNOACTIVATE)
        q.rcNormalPosition = wt.RECT(x, y, x + width, y + height)
        w.SetWindowPlacement(hwnd, ctypes.byref(q))
    # Async: a window of a busy app (still starting up) would otherwise block this thread ~100 ms.
    w.SetWindowPos(hwnd, 0, x, y, width, height, w.SWP_NOACTIVATE | w.SWP_NOZORDER | SWP_ASYNCWINDOWPOS)


SWP_ASYNCWINDOWPOS = 0x4000


def is_offscreen(hwnd: int) -> bool:
    l, t, r, b = w.window_rect(hwnd)
    vx, vy, vr, vb = w.virtual_screen()
    return r <= vx or l >= vr or b <= vy or t >= vb


def park(hwnd: int, *, hide_taskbar: bool, agent: str = "", placement: w.WINDOWPLACEMENT | None = None) -> None:
    p = placement or _placement(hwnd)
    with _lock():
        data = _load()
        if str(hwnd) not in data:
            n = p.rcNormalPosition
            data[str(hwnd)] = {
                "title": w.window_text(hwnd), "agent": agent, "since": time.time(),
                "show": p.showCmd, "flags": p.flags, "rect": [n.left, n.top, n.right, n.bottom],
                "taskbar_hidden": False,
            }
        move_offscreen(hwnd)
        if hide_taskbar and _taskbar(hwnd, False):
            data[str(hwnd)]["taskbar_hidden"] = True
        if hide_taskbar:
            set_noactivate(hwnd, True)
            data[str(hwnd)]["noactivate"] = True
        else:  # NOACTIVATE windows get no taskbar button and ignore its click
            set_noactivate(hwnd, False)
        _save(data)


def unpark(hwnd: int, activate: bool = False) -> bool:
    with _lock():
        data = _load()
        rec = data.pop(str(hwnd), None)
        _save(data)
    if rec is None or not w.IsWindow(hwnd):
        return False
    if rec.get("noactivate"):
        set_noactivate(hwnd, False)
    l, t, r, b = rec["rect"]
    if not w.IsWindowVisible(hwnd):
        w.SetWindowPos(hwnd, 0, l, t, r - l, b - t, w.SWP_NOACTIVATE | w.SWP_NOZORDER)
        return True
    show = rec["show"]
    was_max = show == w.SW_SHOWMAXIMIZED or (show == w.SW_SHOWMINIMIZED and rec.get("flags", 0) & 2)
    q = w.WINDOWPLACEMENT(length=ctypes.sizeof(w.WINDOWPLACEMENT))
    q.rcNormalPosition = wt.RECT(l, t, r, b)
    if show == w.SW_SHOWMINIMIZED and not activate:
        q.showCmd = w.SW_SHOWMINNOACTIVE
    elif was_max:
        q.showCmd = w.SW_SHOWMAXIMIZED
    else:
        q.showCmd = w.SW_SHOWNORMAL if activate else w.SW_SHOWNOACTIVATE
    w.SetWindowPos(hwnd, 0, l, t, r - l, b - t, w.SWP_NOACTIVATE | w.SWP_NOZORDER)
    w.SetWindowPlacement(hwnd, ctypes.byref(q))
    if rec.get("taskbar_hidden"):
        _taskbar(hwnd, True)
    if activate:
        w.SetForegroundWindow(hwnd)
    return True


def unpark_all() -> int:
    return sum(unpark(h) for h in list(parked()))


def forget_dead() -> None:
    with _lock():
        data = _load()
        live = {k: v for k, v in data.items() if w.IsWindow(int(k))}
        if live != data:
            _save(live)


class LaunchCatcher:
    """WinEvent hook that parks matching new top-level windows the moment they are created or shown,
    so a hidden launch never flashes on screen."""

    def __init__(self, match, user_fg: int = 0):
        self.match = match
        self.user_fg = user_fg
        self.focus_returns = 0
        self._attempts: dict[int, int] = {}
        self.candidates: dict[int, tuple[w.WINDOWPLACEMENT, tuple[int, int, int, int]]] = {}
        self.caught: dict[int, w.WINDOWPLACEMENT] = {}
        self._cb = w.WINEVENTPROC(self._on_event)
        self._hooks = []

    def _on_event(self, hook, event, hwnd, id_object, id_child, thread, ms):
        if id_object != 0 or id_child != 0 or not hwnd:
            return
        if w.GetAncestor(hwnd, w.GA_ROOT) != hwnd:
            return
        if event == w.EVENT_SYSTEM_FOREGROUND:
            # The launched app grabbed keyboard focus: hand it back at once, so the user's typing keeps
            # going to their own window instead of the hidden one.
            if (hwnd in self.candidates or self.match(hwnd)) and self.user_fg and w.IsWindow(self.user_fg):
                self.focus_returns += 1
                inputsim.activate(self.user_fg, steal_from=hwnd)
            return
        if hwnd not in self.candidates:
            if not self.match(hwnd):
                return
            self.candidates[hwnd] = (_placement(hwnd), w.window_rect(hwnd))
            set_noactivate(hwnd, True)
        if w.IsWindowVisible(hwnd) and hwnd not in self.caught:
            self.caught[hwnd] = self.candidates[hwnd][0]
        if not is_offscreen(hwnd):
            move_offscreen(hwnd)

    def _return_focus(self) -> None:
        """Polled every few ms: EVENT_SYSTEM_FOREGROUND arrives ~100 ms after the real switch."""
        fg = w.GetForegroundWindow()
        if not fg or fg == self.user_fg or not self.user_fg or not w.IsWindow(self.user_fg):
            return
        if self._attempts.get(fg, 0) >= 3:
            return
        if fg in self.candidates or self.match(fg):
            self._attempts[fg] = self._attempts.get(fg, 0) + 1
            self.focus_returns += 1
            inputsim.activate(self.user_fg, steal_from=fg)

    def release_unshown(self) -> None:
        """Helper windows that never became visible go back where they were."""
        for hwnd, (_, (l, t, r, b)) in self.candidates.items():
            if hwnd not in self.caught and w.IsWindow(hwnd) and not w.IsWindowVisible(hwnd):
                set_noactivate(hwnd, False)
                w.SetWindowPos(hwnd, 0, l, t, r - l, b - t, w.SWP_NOACTIVATE | w.SWP_NOZORDER)

    def start(self) -> None:
        """Hook on a dedicated thread, before the app is launched: ShellExecuteEx may return only after
        the app already showed its window."""
        self._stop = threading.Event()
        ready = threading.Event()
        self._thread = threading.Thread(target=self._pump, args=(ready,), name="launch-catcher", daemon=True)
        self._thread.start()
        self._focus_thread = threading.Thread(target=self._focus_loop, name="focus-return", daemon=True)
        self._focus_thread.start()
        ready.wait(2)

    def _focus_loop(self) -> None:
        while not self._stop.is_set():
            self._return_focus()
            time.sleep(0.002)

    def _pump(self, ready: threading.Event) -> None:
        for lo, hi in ((w.EVENT_OBJECT_CREATE, w.EVENT_OBJECT_SHOW),
                       (w.EVENT_OBJECT_LOCATIONCHANGE, w.EVENT_OBJECT_LOCATIONCHANGE),
                       (w.EVENT_SYSTEM_FOREGROUND, w.EVENT_SYSTEM_FOREGROUND)):
            h = w.SetWinEventHook(lo, hi, None, self._cb, 0, 0,
                                  w.WINEVENT_OUTOFCONTEXT | w.WINEVENT_SKIPOWNPROCESS)
            if h:
                self._hooks.append(h)
        ready.set()
        msg = wt.MSG()
        try:
            while not self._stop.is_set():
                while w.PeekMessageW(ctypes.byref(msg), None, 0, 0, w.PM_REMOVE):
                    pass
                time.sleep(0.002)
        finally:
            for h in self._hooks:
                w.UnhookWinEvent(h)

    def wait(self, seconds: float, done) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline and not done():
            time.sleep(0.02)
        self._stop.set()
        self._thread.join(2)


class ParkGuard:
    """Runs in the panel.
    - A hidden window moved itself back on screen (apps restore their saved position): push it off again.
    - A hidden agent window took keyboard focus by itself: give focus back to the user's last window."""

    def __init__(self):
        self._cb = w.WINEVENTPROC(self._on_event)
        self._cache: dict[int, dict] = {}
        self._cache_at = 0.0
        self.user_fg = w.GetForegroundWindow()
        self._last_return = 0.0
        threading.Thread(target=self._pump, name="park-guard", daemon=True).start()

    def _on_event(self, hook, event, hwnd, id_object, id_child, thread, ms):
        if id_object != 0 or id_child != 0 or not hwnd:
            return
        if event == w.EVENT_SYSTEM_FOREGROUND:
            if hwnd not in self._cache:
                self.user_fg = hwnd
            return  # focus is handed back by the polling loop in _pump
        if hwnd not in self._cache:
            return
        if w.IsWindowVisible(hwnd) and not is_offscreen(hwnd) and hwnd in parked():
            move_offscreen(hwnd)

    def _pump(self):
        hooks = [w.SetWinEventHook(lo, hi, None, self._cb, 0, 0, w.WINEVENT_OUTOFCONTEXT)
                 for lo, hi in ((w.EVENT_OBJECT_SHOW, w.EVENT_OBJECT_SHOW),
                                (w.EVENT_OBJECT_LOCATIONCHANGE, w.EVENT_OBJECT_LOCATIONCHANGE),
                                (w.EVENT_SYSTEM_FOREGROUND, w.EVENT_SYSTEM_FOREGROUND))]
        msg = wt.MSG()
        stamp = None
        try:
            while True:
                if time.monotonic() - self._cache_at > 0.03:
                    self._cache_at = time.monotonic()
                    try:
                        now = STATE.stat().st_mtime_ns
                    except OSError:
                        now = None
                    if now != stamp:
                        stamp = now
                        self._cache = parked()
                        for h in self._cache:
                            if w.IsWindowVisible(h) and not is_offscreen(h):
                                move_offscreen(h)
                while w.PeekMessageW(ctypes.byref(msg), None, 0, 0, w.PM_REMOVE):
                    pass
                fg = w.GetForegroundWindow()
                rec = self._cache.get(fg)
                if rec is None:
                    if fg:
                        self.user_fg = fg
                elif rec.get("taskbar_hidden") and self.user_fg and w.IsWindow(self.user_fg) and \
                        time.monotonic() - self._last_return > 0.25 and fg in parked():  # cache lags unpark by up to 30 ms
                    self._last_return = time.monotonic()
                    inputsim.activate(self.user_fg, steal_from=fg)
                time.sleep(0.004)
        finally:
            for h in hooks:
                if h:
                    w.UnhookWinEvent(h)
