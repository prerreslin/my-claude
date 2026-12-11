import ctypes
import re
from dataclasses import dataclass

import comtypes
import comtypes.client
import psutil
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown
from ctypes import wintypes as wt

from . import win32 as w
from .errors import ToolError


class IVirtualDesktopManager(IUnknown):
    _iid_ = GUID("{a5cd92ff-29be-454c-8d04-d82879fb3f1b}")
    _methods_ = [
        COMMETHOD([], HRESULT, "IsWindowOnCurrentVirtualDesktop",
                  (["in"], wt.HWND, "topLevelWindow"), (["out", "retval"], ctypes.POINTER(wt.BOOL), "onCurrent")),
        COMMETHOD([], HRESULT, "GetWindowDesktopId",
                  (["in"], wt.HWND, "topLevelWindow"), (["out", "retval"], ctypes.POINTER(GUID), "desktopId")),
        COMMETHOD([], HRESULT, "MoveWindowToDesktop",
                  (["in"], wt.HWND, "topLevelWindow"), (["in"], ctypes.POINTER(GUID), "desktopId")),
    ]


_CLSID_VDM = GUID("{aa509086-5ca9-4c25-8f95-589d3c07b48a}")
_vdm = None
_proc_names: dict[int, str] = {}


def _desktop_manager():
    global _vdm
    if _vdm is None:
        try:
            _vdm = comtypes.client.CreateObject(_CLSID_VDM, interface=IVirtualDesktopManager)
        except (OSError, comtypes.COMError):
            _vdm = False
    return _vdm or None


def desktop_of(hwnd: int) -> tuple[bool, str]:
    vdm = _desktop_manager()
    if vdm is None:
        return True, ""
    try:
        current = bool(vdm.IsWindowOnCurrentVirtualDesktop(hwnd))
        did = str(vdm.GetWindowDesktopId(hwnd))[1:9]
    except (OSError, comtypes.COMError):
        return True, ""
    return current, did


def proc_name(pid: int) -> str:
    name = _proc_names.get(pid)
    if name is None:
        try:
            name = psutil.Process(pid).name()
        except psutil.Error:
            name = "?"
        _proc_names[pid] = name
    return name


@dataclass
class Win:
    hwnd: int
    title: str
    cls: str
    pid: int
    tid: int
    proc: str
    minimized: bool
    maximized: bool
    on_current_desktop: bool
    desktop: str

    @property
    def state(self) -> str:
        return "minimized" if self.minimized else ("maximized" if self.maximized else "normal")

    def label(self) -> str:
        return f'0x{self.hwnd:X} "{self.title}" ({self.proc})'


def info(hwnd: int) -> Win:
    tid, pid = w.thread_pid(hwnd)
    current, did = desktop_of(hwnd)
    return Win(hwnd=hwnd, title=w.window_text(hwnd), cls=w.class_name(hwnd), pid=pid, tid=tid,
               proc=proc_name(pid), minimized=bool(w.IsIconic(hwnd)), maximized=bool(w.IsZoomed(hwnd)),
               on_current_desktop=current, desktop=did)


def top_level_hwnds() -> list[int]:
    out: list[int] = []

    @w.WNDENUMPROC
    def cb(hwnd, _):
        out.append(hwnd)
        return True

    w.EnumWindows(cb, 0)
    return out


def _is_app_window(hwnd: int) -> bool:
    if not w.IsWindowVisible(hwnd) or w.GetWindowTextLengthW(hwnd) == 0:
        return False
    ex = w.GetWindowLongPtrW(hwnd, w.GWL_EXSTYLE)
    if ex & w.WS_EX_TOOLWINDOW and not ex & w.WS_EX_APPWINDOW:
        return False
    return w.class_name(hwnd) not in ("Progman", "WorkerW", "Shell_TrayWnd")


def list_windows() -> list[Win]:
    wins = []
    for hwnd in top_level_hwnds():
        if not _is_app_window(hwnd):
            continue
        win = info(hwnd)
        if w.is_cloaked(hwnd) and win.on_current_desktop:
            continue
        wins.append(win)
    return wins


_HANDLE = re.compile(r"^(0x[0-9a-fA-F]+|\d+)$")


def resolve(spec: str) -> Win:
    spec = spec.strip()
    if not spec:
        raise ToolError("window is required: pass an hwnd from list_windows (e.g. 0x1A2B) or a title substring")
    if _HANDLE.match(spec):
        hwnd = int(spec, 0)
        if not w.IsWindow(hwnd):
            raise ToolError(f"window {spec} does not exist. Call list_windows.")
        root = w.GetAncestor(hwnd, w.GA_ROOT) or hwnd
        return info(root)
    q = spec.casefold()
    wins = list_windows()
    exact = [x for x in wins if x.title.casefold() == q]
    if len(exact) == 1:
        return exact[0]
    hits = [x for x in wins if q in x.title.casefold()
            or x.proc.casefold() in (q, q + ".exe")]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise ToolError(f"no window matches '{spec}'. Call list_windows.")
    listing = "; ".join(x.label() for x in hits[:8])
    raise ToolError(f"'{spec}' matches {len(hits)} windows, pass an hwnd: {listing}")
