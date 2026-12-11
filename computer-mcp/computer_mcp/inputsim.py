"""Real input (SendInput) as the last resort, plus PostMessage helpers and key parsing."""
import ctypes
import math
import time
from contextlib import contextmanager
from ctypes import wintypes

from . import win32 as w
from .config import ROOT, Config
from .errors import ToolError, UserActive

VK = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "pause": 0x13, "capslock": 0x14,
    "esc": 0x1B, "escape": 0x1B, "space": 0x20, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "end": 0x23, "home": 0x24, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "insert": 0x2D, "ins": 0x2D, "delete": 0x2E, "del": 0x2E, "apps": 0x5D, "menu": 0x5D,
    "numlock": 0x90, "scrolllock": 0x91,
    ";": 0xBA, "=": 0xBB, ",": 0xBC, "-": 0xBD, ".": 0xBE, "/": 0xBF, "`": 0xC0,
    "[": 0xDB, "\\": 0xDC, "]": 0xDD, "'": 0xDE,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 25)})
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5D, 0x90}
MODS = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B}
CHAR_KEYS = set("abcdefghijklmnopqrstuvwxyz0123456789;=,-./`[\\]'")

BUTTONS = ("left", "right", "middle")
_POST = {
    "left": (w.WM_LBUTTONDOWN, w.WM_LBUTTONUP, w.WM_LBUTTONDBLCLK, w.MK_LBUTTON),
    "right": (w.WM_RBUTTONDOWN, w.WM_RBUTTONUP, w.WM_RBUTTONDBLCLK, w.MK_RBUTTON),
    "middle": (w.WM_MBUTTONDOWN, w.WM_MBUTTONUP, w.WM_MBUTTONDBLCLK, w.MK_MBUTTON),
}
_SEND = {
    "left": (w.MOUSEEVENTF_LEFTDOWN, w.MOUSEEVENTF_LEFTUP),
    "right": (w.MOUSEEVENTF_RIGHTDOWN, w.MOUSEEVENTF_RIGHTUP),
    "middle": (w.MOUSEEVENTF_MIDDLEDOWN, w.MOUSEEVENTF_MIDDLEUP),
}
OWNER_FILE = ROOT / ".runtime" / "realinput_owner.txt"

_injected_until = 0
_user_input_before_injection = 0


def parse_combo(combo: str) -> tuple[list[str], str, int]:
    tokens = [t.strip().lower() for t in combo.replace(" ", "").split("+")]
    if combo.strip().endswith("++"):
        tokens = tokens[:-2] + ["="]
    if not tokens or not tokens[-1]:
        raise ToolError(f"cannot parse key combo '{combo}'")
    *mods, key = tokens
    for m in mods:
        if m not in MODS:
            raise ToolError(f"unknown modifier '{m}' in '{combo}'. Use ctrl, alt, shift, win.")
    if key not in VK:
        raise ToolError(f"unknown key '{key}'. Examples: enter, esc, tab, f5, ctrl+s, alt+f4, ctrl+shift+n")
    return [("ctrl" if m == "control" else m) for m in mods], key, VK[key]


def user_idle_seconds() -> float:
    info = w.LASTINPUTINFO(cbSize=ctypes.sizeof(w.LASTINPUTINFO))
    w.GetLastInputInfo(ctypes.byref(info))
    now = w.GetTickCount()
    last = info.dwTime
    if _injected_until and last <= _injected_until + 150:
        last = _user_input_before_injection
    return ((now - last) & 0xFFFFFFFF) / 1000.0


def real_input_mode(cfg) -> str:
    mode = getattr(cfg, "real_input", None)
    if mode in ("off", "visible", "always"):
        return mode
    return "always" if cfg.allow_real_input else "off"


def require_idle(cfg: Config, check) -> None:
    if real_input_mode(cfg) == "off":
        raise ToolError("this needs real keyboard/mouse input, which is disabled to keep the agent invisible "
                        "([input] allow_real_input = false). Use a UI element instead (e.g. a menu item or "
                        "button found with find), ask the user, or have them set allow_real_input = \"visible\".")
    deadline = time.monotonic() + cfg.wait_for_idle_seconds
    while user_idle_seconds() < cfg.user_idle_seconds:
        if time.monotonic() > deadline:
            raise UserActive()
        check()
        time.sleep(0.2)


def _send(inputs: list[w.INPUT]) -> None:
    global _injected_until, _user_input_before_injection
    info = w.LASTINPUTINFO(cbSize=ctypes.sizeof(w.LASTINPUTINFO))
    w.GetLastInputInfo(ctypes.byref(info))
    if not (_injected_until and info.dwTime <= _injected_until + 150):
        _user_input_before_injection = info.dwTime
    arr = (w.INPUT * len(inputs))(*inputs)
    sent = w.SendInput(len(inputs), arr, ctypes.sizeof(w.INPUT))
    _injected_until = w.GetTickCount()
    if sent != len(inputs):
        raise ToolError("SendInput was blocked (target may run as administrator, or a secure desktop is active)")


def _key(vk: int, up: bool) -> w.INPUT:
    flags = (w.KEYEVENTF_KEYUP if up else 0) | (w.KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    i = w.INPUT(type=w.INPUT_KEYBOARD)
    i.ki = w.KEYBDINPUT(wVk=vk, wScan=w.MapVirtualKeyW(vk, 0), dwFlags=flags)
    return i


def _unicode(code_unit: int, up: bool) -> w.INPUT:
    i = w.INPUT(type=w.INPUT_KEYBOARD)
    i.ki = w.KEYBDINPUT(wVk=0, wScan=code_unit, dwFlags=w.KEYEVENTF_UNICODE | (w.KEYEVENTF_KEYUP if up else 0))
    return i


def _mouse(flags: int, dx: int = 0, dy: int = 0) -> w.INPUT:
    i = w.INPUT(type=w.INPUT_MOUSE)
    i.mi = w.MOUSEINPUT(dx=dx, dy=dy, dwFlags=flags)
    return i


def _abs_move(x: int, y: int) -> w.INPUT:
    l, t, r, b = w.virtual_screen()
    nx = round((x - l) * 65535 / max(1, r - l - 1))
    ny = round((y - t) * 65535 / max(1, b - t - 1))
    flags = w.MOUSEEVENTF_MOVE | w.MOUSEEVENTF_ABSOLUTE | w.MOUSEEVENTF_VIRTUALDESK
    return _mouse(flags, min(65535, max(0, nx)), min(65535, max(0, ny)))


def _move_to(x: int, y: int) -> None:
    w.SetCursorPos(x, y)
    _send([_abs_move(x, y)])


def send_combo(mods: list[str], vk: int, repeat: int = 1) -> None:
    seq = [_key(MODS[m], False) for m in mods]
    for _ in range(repeat):
        seq += [_key(vk, False), _key(vk, True)]
    seq += [_key(MODS[m], True) for m in reversed(mods)]
    _send(seq)


def send_unicode_text(text: str, check) -> None:
    """Layout-independent typing: KEYEVENTF_UNICODE per UTF-16 code unit, Enter as VK_RETURN."""
    # One character per SendInput with a short gap: VK_PACKET events queued faster than the target
    # thread drains them all resolve to the last character.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for i, ch in enumerate(text):
        if ch == "\n":
            _send([_key(0x0D, False), _key(0x0D, True)])
        else:
            data = ch.encode("utf-16-le")
            units = [int.from_bytes(data[k:k + 2], "little") for k in range(0, len(data), 2)]
            _send([x for cu in units for x in (_unicode(cu, False), _unicode(cu, True))])
        time.sleep(0.012)
        if i % 32 == 31:
            check()


def click_at(x: int, y: int, kind: str) -> None:
    pt = wintypes.POINT()
    w.GetCursorPos(ctypes.byref(pt))
    w.SetCursorPos(x, y)
    try:
        down, up = _SEND["right" if kind == "right" else "middle" if kind == "middle" else "left"]
        _send([_mouse(down), _mouse(up)] * (2 if kind == "double" else 1))
    finally:
        time.sleep(0.05)
        w.SetCursorPos(pt.x, pt.y)


def child_at(top: int, sx: int, sy: int) -> tuple[int, int, int]:
    flags = w.CWP_SKIPINVISIBLE | w.CWP_SKIPTRANSPARENT
    cur = top
    for _ in range(32):
        pt = wintypes.POINT(sx, sy)
        w.ScreenToClient(cur, ctypes.byref(pt))
        child = w.ChildWindowFromPointEx(cur, pt, flags)
        if not child or child == cur:
            return cur, pt.x, pt.y
        cur = child
    pt = wintypes.POINT(sx, sy)
    w.ScreenToClient(cur, ctypes.byref(pt))
    return cur, pt.x, pt.y


def interpolate(points: list[tuple[int, int]], step_px: int = 4) -> list[tuple[int, int]]:
    if not points:
        return []
    step = max(1, step_px)
    out = [tuple(points[0])]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        n = math.ceil(math.hypot(x1 - x0, y1 - y0) / step)
        for k in range(1, n):
            out.append((round(x0 + (x1 - x0) * k / n), round(y0 + (y1 - y0) * k / n)))
        out.append((x1, y1))
    return out


def _button(button: str) -> str:
    if button not in BUTTONS:
        raise ToolError(f"unknown button '{button}'. Use left, right or middle.")
    return button


def post_mouse_path(top: int, points_screen: list[tuple[int, int]], button: str, double: bool,
                    step_ms: int, check) -> int:
    down, up, dbl, mk = _POST[_button(button)]
    target, _, _ = child_at(top, *points_screen[0])

    def post(msg: int, wparam: int, p: tuple[int, int]) -> None:
        pt = wintypes.POINT(*p)
        w.ScreenToClient(target, ctypes.byref(pt))
        if not w.PostMessageW(target, msg, wparam, w.make_lparam(pt.x, pt.y)):
            raise ToolError(f"PostMessage to 0x{target:X} failed (error {ctypes.get_last_error()})")

    path = interpolate(points_screen)
    first, last = path[0], path[-1]
    post(w.WM_MOUSEMOVE, 0, first)
    post(down, mk, first)
    at = first
    try:
        if len(points_screen) == 1 and double:
            post(up, 0, first)
            post(dbl, mk, first)
        for i, p in enumerate(path[1:], 1):
            post(w.WM_MOUSEMOVE, mk, p)
            at = p
            if step_ms:
                time.sleep(step_ms / 1000)
            if i % 32 == 0:
                check()
    except BaseException:
        pt = wintypes.POINT(*at)
        w.ScreenToClient(target, ctypes.byref(pt))
        w.PostMessageW(target, up, 0, w.make_lparam(pt.x, pt.y))
        raise
    post(up, 0, last)
    if button == "right" and len(points_screen) == 1:
        sx, sy = first
        w.PostMessageW(target, w.WM_CONTEXTMENU, target, w.make_lparam(sx, sy))
    return target


def send_mouse_path(points_screen: list[tuple[int, int]], button: str, double: bool, step_ms: int, check) -> None:
    down, up = _SEND[_button(button)]
    path = interpolate(points_screen)
    saved = wintypes.POINT()
    w.GetCursorPos(ctypes.byref(saved))
    pressed = False
    try:
        _move_to(*path[0])
        if double and len(points_screen) == 1:
            _send([_mouse(down), _mouse(up), _mouse(down), _mouse(up)])
            return
        _send([_mouse(down)])
        pressed = True
        for i, p in enumerate(path[1:], 1):
            _move_to(*p)
            if step_ms:
                time.sleep(step_ms / 1000)
            if i % 32 == 0:
                check()
    finally:
        try:
            if pressed:
                _send([_mouse(up)])
        finally:
            time.sleep(0.05)
            w.SetCursorPos(saved.x, saved.y)


@contextmanager
def mouse_lease(agent: str, timeout_s: float):
    lock = w.NamedLock("realinput", timeout_s)
    try:
        lock.__enter__()
    except TimeoutError:
        try:
            owner = OWNER_FILE.read_text(encoding="utf-8").strip() or "unknown"
        except FileNotFoundError:
            owner = "unknown"
        raise ToolError(f"real mouse/keyboard is busy with agent '{owner}' (waited {timeout_s:.0f}s); retry later")
    try:
        OWNER_FILE.parent.mkdir(parents=True, exist_ok=True)
        OWNER_FILE.write_text(agent or "default", encoding="utf-8")
        yield
    finally:
        try:
            OWNER_FILE.write_text("", encoding="utf-8")
        finally:
            lock.__exit__(None, None, None)


def activate(hwnd: int, attach: bool = False, steal_from: int = 0) -> bool:
    """Make hwnd the foreground window. attach=True also joins the foreground thread's input queue:
    reliable, but joining the user's own thread can swallow their keystrokes, so it is used only for the
    real-input fallback (which waits until the user is idle). steal_from = the agent window that just took
    focus: joining that thread is harmless and lets focus go back to the user immediately."""
    fg = w.GetForegroundWindow()
    if fg == hwnd:
        return True
    try:
        _send([_mouse(w.MOUSEEVENTF_MOVE)])  # zero-length move: makes this process the last input source
    except ToolError:
        pass
    if steal_from and fg == steal_from and not attach:
        # Fast path: the app that stole focus is usually busy starting up, and joining its thread
        # waits for it (~100 ms). Try a plain switch first.
        w.SetForegroundWindow(hwnd)
        if w.GetForegroundWindow() == hwnd:
            return True
        attach = True
    cur = w.GetCurrentThreadId()
    fg_tid = w.thread_pid(fg)[0] if fg else 0
    attached = bool(attach and fg_tid and fg_tid != cur and w.AttachThreadInput(cur, fg_tid, True))
    try:
        w.SetForegroundWindow(hwnd)
        if attach:
            w.BringWindowToTop(hwnd)
    finally:
        if attached:
            w.AttachThreadInput(cur, fg_tid, False)
    for _ in range(10):
        if w.GetForegroundWindow() == hwnd:
            return True
        time.sleep(0.01)
    return False


@contextmanager
def foreground(hwnd: int):
    """Bring the window forward for real input, then put things back as they were."""
    prev = w.GetForegroundWindow()
    was_min = bool(w.IsIconic(hwnd))
    if was_min:
        w.ShowWindow(hwnd, w.SW_RESTORE)
        time.sleep(0.25)
    if not activate(hwnd, attach=True):
        if was_min:
            w.ShowWindow(hwnd, w.SW_SHOWMINNOACTIVE)
        raise ToolError("could not bring the window to the foreground for real input")
    try:
        yield
    finally:
        time.sleep(0.1)
        if was_min:
            w.ShowWindow(hwnd, w.SW_SHOWMINNOACTIVE)
        if prev and prev != hwnd and w.IsWindow(prev):
            activate(prev, attach=True)


def post_key(hwnd: int, vk: int, alt: bool) -> None:
    scan = w.MapVirtualKeyW(vk, 0)
    ext = 1 << 24 if vk in EXTENDED else 0
    down_lp = 1 | (scan << 16) | ext | ((1 << 29) if alt else 0)
    up_lp = down_lp | (1 << 30) | (1 << 31)
    down, up = (w.WM_SYSKEYDOWN, w.WM_SYSKEYUP) if alt else (w.WM_KEYDOWN, w.WM_KEYUP)
    if not w.PostMessageW(hwnd, down, vk, down_lp) or not w.PostMessageW(hwnd, up, vk, up_lp):
        raise ToolError(f"PostMessage to 0x{hwnd:X} failed (error {ctypes.get_last_error()})")


def char_message(hwnd: int, text: str, check) -> None:
    """Synchronous WM_CHAR per UTF-16 code unit. Independent of keyboard layout."""
    text = text.replace("\r\n", "\n").replace("\n", "\r")
    data = text.encode("utf-16-le")
    for k in range(0, len(data), 2):
        cu = int.from_bytes(data[k:k + 2], "little")
        if w.send_message(hwnd, w.WM_CHAR, cu, 1) is None:
            raise ToolError(f"window 0x{hwnd:X} did not accept WM_CHAR (hung or access denied)")
        if k % 128 == 0:
            check()
