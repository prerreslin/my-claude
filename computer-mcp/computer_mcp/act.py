"""Actions. Order of methods: UIA patterns, then PostMessage/SendMessage to the hwnd, then SendInput."""
import ctypes
import os
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from contextlib import ExitStack, contextmanager

import psutil
from comtypes import COMError

from . import capture, command, inputsim, policy, uia, workspace
from . import win32 as w
from .config import Config
from .errors import NotApplicable, ToolError, UserActive
from .uia import EXPAND_NAMES, TOGGLE_NAMES, Entry, auto, store
from .windows import Win, info, list_windows, proc_name, resolve, top_level_hwnds

METHODS = ("auto", "uia", "postmessage", "sendinput")
GESTURE_METHODS = ("auto", "postmessage", "sendinput")
PIXEL_THRESHOLD = 20
NO_CHANGE = "no observable change (call get_state or screenshot if unsure)"
SELECT_FIRST = {"ListItem", "TreeItem", "DataItem", "TabItem", "RadioButton"}  # single click selects, Invoke opens


@dataclass
class Ctx:
    cfg: Config
    check: Callable[[], None]
    track_pid: Callable[[int], None]
    owned: Callable[[int], bool] = lambda pid: False
    agent: str = ""
    send: Callable[[dict], None] = lambda msg: None
    meta: dict = field(default_factory=dict)


@contextmanager
def window_lock(ctx: Ctx, hwnd: int):
    """One action at a time per window, across all agents and server processes."""
    lock = w.NamedLock(f"win-{hwnd:X}", ctx.cfg.action_timeout_seconds * 0.7)
    try:
        lock.__enter__()
    except TimeoutError:
        raise ToolError("window is busy with another agent's action; retry in a moment")
    try:
        yield
    finally:
        lock.__exit__()


def emit(ctx: Ctx, hwnd: int, verb: str, el=None, name: str = "", rect: list[int] | None = None) -> None:
    """Tell the overlay where the agent is working."""
    if not ctx.cfg.overlay_enabled or not w.IsWindow(hwnd):
        return
    if el is not None:
        try:
            r = el.CurrentBoundingRectangle
            if r.right > r.left and r.bottom > r.top:
                rect = [r.left, r.top, r.right, r.bottom]
        except COMError:
            pass
    ctx.send({"type": "target", "agent": ctx.agent, "hwnd": hwnd, "wrect": list(w.window_rect(hwnd)),
              "rect": rect, "verb": verb, "name": name[:60]})


def _entry_window(ctx: Ctx, eid: str) -> tuple[Entry, Win]:
    entry = store.get(eid)
    if not w.IsWindow(entry.top):
        raise ToolError(f"window of {eid} is closed. Call list_windows.")
    win = info(entry.top)
    policy.check_app(ctx.cfg, win.proc, win.title)
    ctx.meta["window"] = win.label()
    ctx.meta["secret"] = entry.password
    return entry, win


def _snapshot(entry: Entry, win: Win) -> dict:
    s: dict = {"title": w.window_text(win.hwnd) if w.IsWindow(win.hwnd) else None}
    s["windows"] = {h for h in top_level_hwnds() if w.IsWindowVisible(h) and w.GetWindowTextLengthW(h)}
    el = entry.el
    try:
        s["name"] = el.CurrentName
        s["focused"] = bool(el.CurrentHasKeyboardFocus)
    except COMError:
        s["gone"] = True
        return s
    for kind, attr in (("toggle", "CurrentToggleState"), ("expand", "CurrentExpandCollapseState"),
                       ("select", "CurrentIsSelected"), ("value", "CurrentValue")):
        p = uia.pattern(el, kind)
        if p is not None:
            try:
                s[kind] = getattr(p, attr)
            except COMError:
                pass
    return s


def _diff(a: dict, b: dict, secret: bool) -> tuple[bool, str]:
    out = []
    if b.get("gone") and not a.get("gone"):
        out.append("element disappeared")
    if a.get("title") != b.get("title"):
        out.append(f"window title {a.get('title')!r} -> {b.get('title')!r}" if b.get("title") is not None
                   else "window closed")
    new = b["windows"] - a["windows"]
    if new:
        out.append("new window: " + ", ".join(f'0x{h:X} "{w.window_text(h)}"' for h in list(new)[:3]))
    if a.get("toggle") != b.get("toggle") and "toggle" in b:
        out.append(f"{TOGGLE_NAMES.get(a.get('toggle'))} -> {TOGGLE_NAMES.get(b['toggle'])}")
    if a.get("expand") != b.get("expand") and "expand" in b:
        out.append(f"{EXPAND_NAMES.get(a.get('expand'))} -> {EXPAND_NAMES.get(b['expand'])}")
    if a.get("select") != b.get("select") and "select" in b:
        out.append("selected" if b["select"] else "deselected")
    if a.get("value") != b.get("value") and "value" in b:
        out.append("value changed" if secret else f"value -> {b['value'][:80]!r}")
    if a.get("name") != b.get("name") and "name" in b:
        out.append(f"name -> {b['name'][:80]!r}")
    if not a.get("focused") and b.get("focused"):
        out.append("element focused")
    return (True, "; ".join(out)) if out else (False, NO_CHANGE)


def _win_snapshot(win: Win) -> dict:
    return {"title": w.window_text(win.hwnd) if w.IsWindow(win.hwnd) else None,
            "windows": {h for h in top_level_hwnds() if w.IsWindowVisible(h) and w.GetWindowTextLengthW(h)}}


def _pixel_snap(win: Win):
    return None if not w.IsWindow(win.hwnd) or w.IsIconic(win.hwnd) else capture.snap(win.hwnd)


def _verdict(a: dict, b: dict, secret: bool, img_a, img_b) -> tuple[bool, str]:
    changed, text = _diff(a, b, secret)
    count, box = capture.diff(img_a, img_b)
    if count < 0:
        return True, f"{text}; window size changed" if changed else "window size changed"
    if count > PIXEL_THRESHOLD and box:
        evidence = f"pixels changed in {box[2]}x{box[3]} at {box[0]},{box[1]} (window coords)"
        return True, f"{text}; {evidence}" if changed else evidence
    return changed, text


def _line(what: str, method: str, changed: bool, text: str) -> str:
    return f"{'ok' if changed else 'unverified'}: {what} via {method}; changed: {str(changed).lower()}; {text}"


def _hwnd_for(entry: Entry) -> int:
    return auto().hwnd_of(entry.el) or entry.top


def _screen_center(entry: Entry) -> tuple[int, int]:
    r = entry.el.CurrentBoundingRectangle
    if r.right <= r.left or r.bottom <= r.top:
        raise NotApplicable("element has no on-screen rectangle")
    return (r.left + r.right) // 2, (r.top + r.bottom) // 2


def _deepest_child(hwnd: int, sx: int, sy: int) -> tuple[int, int, int]:
    flags = w.CWP_SKIPINVISIBLE | w.CWP_SKIPTRANSPARENT
    cur = hwnd
    for _ in range(32):
        pt = ctypes.wintypes.POINT(sx, sy)
        w.ScreenToClient(cur, ctypes.byref(pt))
        child = w.ChildWindowFromPointEx(cur, pt, flags)
        if not child or child == cur:
            return cur, pt.x, pt.y
        cur = child
    pt = ctypes.wintypes.POINT(sx, sy)
    w.ScreenToClient(cur, ctypes.byref(pt))
    return cur, pt.x, pt.y


# ---------- click ----------

def _m_invoke(entry, win, kind):
    p = uia.pattern(entry.el, "invoke")
    if p is None or kind == "right":
        raise NotApplicable()
    p.Invoke()


def _m_toggle(entry, win, kind):
    p = uia.pattern(entry.el, "toggle")
    if p is None or kind != "left":
        raise NotApplicable()
    p.Toggle()


def _m_select(entry, win, kind):
    p = uia.pattern(entry.el, "select")
    if p is None or kind != "left":
        raise NotApplicable()
    p.Select()


def _m_expand(entry, win, kind):
    p = uia.pattern(entry.el, "expand")
    if p is None or kind != "left":
        raise NotApplicable()
    state = p.CurrentExpandCollapseState
    if state == 3:
        raise NotApplicable()
    p.Collapse() if state == 1 else p.Expand()


def _m_default_action(entry, win, kind):
    p = uia.pattern(entry.el, "legacy")
    if p is None or kind == "right":
        raise NotApplicable()
    try:
        if not p.CurrentDefaultAction:
            raise NotApplicable()
    except COMError:
        raise NotApplicable()
    p.DoDefaultAction()


def _m_post_click(entry, win, kind):
    if w.IsIconic(win.hwnd):
        raise NotApplicable("window is minimized, mouse messages need real coordinates")
    sx, sy = _screen_center(entry)
    target, x, y = _deepest_child(_hwnd_for(entry), sx, sy)
    lp = w.make_lparam(x, y)
    msgs = [(w.WM_MOUSEMOVE, 0)]
    if kind == "right":
        msgs += [(w.WM_RBUTTONDOWN, w.MK_RBUTTON), (w.WM_RBUTTONUP, 0)]
    else:
        msgs += [(w.WM_LBUTTONDOWN, w.MK_LBUTTON), (w.WM_LBUTTONUP, 0)]
        if kind == "double":
            msgs += [(w.WM_LBUTTONDBLCLK, w.MK_LBUTTON), (w.WM_LBUTTONUP, 0)]
    for msg, wp in msgs:
        if not w.PostMessageW(target, msg, wp, lp):
            raise ToolError(f"PostMessage failed (error {ctypes.get_last_error()})")
    if kind == "right":
        w.PostMessageW(target, w.WM_CONTEXTMENU, target, w.make_lparam(sx, sy))


class RealInputRefused(ToolError):
    def __init__(self, msg: str, parked: bool = False):
        super().__init__(msg)
        self.parked = parked


def _real_input(ctx: Ctx, win: Win, fn: Callable[[], None]) -> None:
    cfg = ctx.cfg
    if workspace.is_parked(win.hwnd):
        raise RealInputRefused("window is in the hidden agent workspace; real input needs it on screen. "
                               "Use UI elements instead, or call show_window first.", parked=True)
    mode = inputsim.real_input_mode(cfg)
    if mode == "off":
        raise RealInputRefused("this needs real keyboard/mouse input, which is disabled "
                               "([input] allow_real_input = false). Use a UI element instead (e.g. a menu item or "
                               "button found with find), or ask the user.")
    if mode == "visible":
        cur = info(win.hwnd)
        if cur.minimized:
            raise RealInputRefused("window is minimized; real input only works on windows the user can see "
                                   '([input] allow_real_input = "visible"). Restore it with show_window first.')
        if not cur.on_current_desktop:
            raise RealInputRefused("window is on another virtual desktop; real input only works on windows the "
                                   "user can see.")
    inputsim.require_idle(cfg, ctx.check)
    with ExitStack() as stack:
        try:
            stack.enter_context(inputsim.mouse_lease(ctx.agent or "agent", cfg.real_input_wait_seconds))
        except ToolError as e:
            raise RealInputRefused(str(e)) from e
        with inputsim.foreground(win.hwnd):
            fn()


def _m_sendinput_click(ctx):
    def run(entry, win, kind):
        def do():
            time.sleep(0.1)
            inputsim.click_at(*_screen_center(entry), kind)
        _real_input(ctx, win, do)
    return run


def click(ctx: Ctx, eid: str, kind: str, method: str) -> str:
    if method not in METHODS:
        raise ToolError(f"method must be one of {METHODS}")
    entry, win = _entry_window(ctx, eid)
    uia_chain = {
        "left": [("uia:invoke", _m_invoke), ("uia:toggle", _m_toggle), ("uia:select", _m_select),
                 ("uia:expand_collapse", _m_expand), ("uia:default_action", _m_default_action)],
        "double": [("uia:invoke", _m_invoke), ("uia:default_action", _m_default_action)],
        "right": [],
    }[kind]
    if kind == "left" and entry.role in SELECT_FIRST:
        uia_chain.sort(key=lambda m: m[0] != "uia:select")
    chain = []
    if method in ("auto", "uia"):
        chain += uia_chain
    if method in ("auto", "postmessage"):
        chain.append(("postmessage", _m_post_click))
    if method in ("auto", "sendinput"):
        chain.append(("sendinput", _m_sendinput_click(ctx)))
    with window_lock(ctx, win.hwnd):
        emit(ctx, win.hwnd, {"left": "click", "double": "double-click", "right": "right-click"}[kind],
             entry.el, entry.name)
        return _run_chain(ctx, entry, win, chain, kind, f"{kind}-click {eid}")


def give_focus_back(fg_before: int, target: int, method: str) -> str:
    """Background methods must not leave the user's focus on the agent's window."""
    if method.startswith("sendinput") or not fg_before or fg_before == target:
        return ""
    fg = w.GetForegroundWindow()
    if fg and (fg == target or w.thread_pid(fg)[1] == w.thread_pid(target)[1]) and w.IsWindow(fg_before):
        inputsim.activate(fg_before, steal_from=fg)
        return " (app grabbed focus; returned it to your window)"
    return ""


def _run_chain(ctx, entry, win, chain, arg, what) -> str:
    before = _snapshot(entry, win)
    img_before = _pixel_snap(win)
    fg_before = w.GetForegroundWindow()
    skipped = []
    for name, fn in chain:
        ctx.check()
        try:
            fn(entry, win, arg)
        except NotApplicable as e:
            if e.args:
                skipped.append(f"{name}: {e.args[0]}")
            continue
        except COMError as e:
            skipped.append(f"{name}: {e.args[1] if len(e.args) > 1 else e}")
            continue
        ctx.meta["method"] = name
        time.sleep(0.35)
        focus = give_focus_back(fg_before, win.hwnd, name)
        changed, text = _verdict(before, _snapshot(entry, win), entry.password, img_before, _pixel_snap(win))
        return _line(what, name, changed, text) + focus
    detail = f" ({'; '.join(skipped)})" if skipped else ""
    raise ToolError(f"no input method worked for {what}{detail}")


# ---------- click_at / drag ----------

def _int_point(p) -> tuple[int, int]:
    if not isinstance(p, (list, tuple)) or len(p) != 2 or not all(
            isinstance(v, int) and not isinstance(v, bool) for v in p):
        raise ToolError(f"each point must be [x, y] with integer coordinates, got {p!r}")
    return p[0], p[1]


def _covered_check(hwnd: int, sx: int, sy: int) -> None:
    top = w.GetAncestor(w.WindowFromPoint(ctypes.wintypes.POINT(sx, sy)), w.GA_ROOT)
    if top != hwnd:
        raise ToolError("point is covered by another window")


def _gesture(ctx: Ctx, window: str, pts: list[tuple[int, int]], button: str, double: bool, coords: str,
             step_ms: int, method: str, verb: str, what: str) -> str:
    if method not in GESTURE_METHODS:
        raise ToolError(f"method must be one of {GESTURE_METHODS}")
    if button not in inputsim.BUTTONS:
        raise ToolError(f"button must be one of {inputsim.BUTTONS}")
    if not 0 <= step_ms <= 50:
        raise ToolError("step_ms must be 0..50")
    win = resolve(window)
    policy.check_app(ctx.cfg, win.proc, win.title)
    ctx.meta["window"] = win.label()
    if win.minimized:
        raise ToolError("window is minimized; restore it with show_window first")
    screen = [w.to_screen(win.hwnd, x, y, coords) for x, y in pts]
    xs, ys = [p[0] for p in screen], [p[1] for p in screen]
    pad = 12
    rect = [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad]
    what += f" {coords} ({pts[0][0]},{pts[0][1]})" + (f" -> ({pts[-1][0]},{pts[-1][1]})" if len(pts) > 1 else "")
    with window_lock(ctx, win.hwnd):
        emit(ctx, win.hwnd, verb, rect=rect)
        fg_before = w.GetForegroundWindow()

        def attempt(name: str, run: Callable[[], None]) -> tuple[bool, str]:
            before, img_before = _win_snapshot(win), _pixel_snap(win)
            ctx.check()
            run()
            ctx.meta["method"] = name
            time.sleep(0.3)
            return _verdict(before, _win_snapshot(win), False, img_before, _pixel_snap(win))

        def send():
            def do():
                _covered_check(win.hwnd, *screen[0])
                time.sleep(0.1)
                inputsim.send_mouse_path(screen, button, double, step_ms, ctx.check)
            _real_input(ctx, win, do)

        if method == "sendinput":
            changed, text = attempt("sendinput", send)
            return _line(what, "sendinput", changed, text)
        changed, text = attempt("postmessage", lambda: inputsim.post_mouse_path(
            win.hwnd, screen, button, double, step_ms, ctx.check))
        focus = give_focus_back(fg_before, win.hwnd, "postmessage")
        if changed:
            return _line(what, "postmessage", True, text) + focus
        if method == "postmessage":
            return _line(what, "postmessage", False,
                         f"{text}; app may ignore window messages, retry with method='sendinput'") + focus
        try:
            changed, text = attempt("sendinput", send)
        except RealInputRefused as e:
            tip = ("app may ignore window messages; call show_window, then retry with method='sendinput'"
                   if e.parked else f"app may ignore window messages; real input not possible: {e}")
            return _line(what, "postmessage", False, tip) + focus
        except UserActive:
            return _line(what, "postmessage", False, "app may ignore window messages; the user is active, "
                         "retry later with method='sendinput'") + focus
        return _line(what, "sendinput", changed, text if changed else f"{text} (after postmessage and sendinput)")


def click_at(ctx: Ctx, window: str, x: int, y: int, button: str, double: bool, coords: str, method: str) -> str:
    pt = _int_point([x, y])
    kind = "double-click" if double else "click"
    verb = "right-click" if button == "right" and not double else kind
    return _gesture(ctx, window, [pt], button, double, coords, 8, method, verb, f"{button} {kind} at")


def drag(ctx: Ctx, window: str, points: list, button: str, coords: str, step_ms: int, method: str) -> str:
    if not isinstance(points, list) or not 2 <= len(points) <= 2000:
        raise ToolError("points must be a list of 2..2000 [x, y] pairs")
    pts = [_int_point(p) for p in points]
    return _gesture(ctx, window, pts, button, False, coords, step_ms, method, "drag",
                    f"{button} drag over {len(pts)} points")


# ---------- type ----------

def _norm(s: str | None) -> str | None:
    return None if s is None else s.replace("\r\n", "\n").replace("\r", "\n")


def _read(entry: Entry, own_hwnd: int) -> str | None:
    text = uia.element_text(entry.el)
    if text is None and own_hwnd:
        text = w.get_text_via_message(own_hwnd)
    return _norm(text)


def type_text(ctx: Ctx, eid: str, text: str, clear: bool, method: str) -> str:
    if method not in METHODS:
        raise ToolError(f"method must be one of {METHODS}")
    entry, win = _entry_window(ctx, eid)
    with window_lock(ctx, win.hwnd):
        emit(ctx, win.hwnd, "type", entry.el, entry.name)
        return _type_text(ctx, eid, entry, win, text, clear, method)


def _type_text(ctx: Ctx, eid: str, entry: Entry, win: Win, text: str, clear: bool, method: str) -> str:
    try:
        own = uia.as_int_handle(entry.el.CurrentNativeWindowHandle)
    except COMError:
        own = 0
    want = _norm(text)
    before = _read(entry, own)
    fg_before = w.GetForegroundWindow()
    tried = []

    def done(name: str) -> str:
        ctx.meta["method"] = name
        time.sleep(0.15)
        focus = give_focus_back(fg_before, win.hwnd, name)
        after = _read(entry, own)
        if after is None:
            check = "unverified (element text not readable)"
        elif (clear and after == want) or (not clear and want in after and after != before):
            check = "verified: text present in element"
        else:
            check = "warning: element text does not match what was typed; call read_text"
        return f"ok: typed {len(text)} chars into {eid} via {name}; {check}{focus}"

    def changed() -> bool:
        return _read(entry, own) != before

    vp = uia.pattern(entry.el, "value")
    writable = vp is not None and not _safe(lambda: vp.CurrentIsReadOnly, True)

    if method in ("auto", "uia") and writable and clear:
        ctx.check()
        try:
            vp.SetValue(text)
            if _read(entry, own) == want:
                return done("uia:value")
            tried.append("uia:value: value did not change")
        except COMError as e:
            tried.append(f"uia:value: {e}")

    if method in ("auto", "postmessage") and own:
        ctx.check()
        if clear:
            if w.send_message(own, w.WM_SETTEXT, 0, ctypes.addressof(buf := ctypes.create_unicode_buffer(text))):
                if before is None or changed() or before == want:
                    return done("sendmessage:wm_settext")
            tried.append("wm_settext: no effect")
        else:
            inputsim.char_message(own, text, ctx.check)
            if before is None or changed():
                return done("sendmessage:wm_char")
            tried.append("wm_char: no effect")

    if method in ("auto", "uia") and writable and not clear and before is not None:
        ctx.check()
        try:
            vp.SetValue((before or "") + text)
            if changed():
                return done("uia:value_append")
            tried.append("uia:value_append: value did not change")
        except COMError as e:
            tried.append(f"uia:value_append: {e}")

    if method in ("auto", "sendinput"):
        def do():
            for _ in range(20):
                try:
                    entry.el.SetFocus()
                    if entry.el.CurrentHasKeyboardFocus:
                        break
                except COMError:
                    pass
                time.sleep(0.05)
            else:
                raise ToolError(f"could not focus {eid} for real input")
            time.sleep(0.1)
            if clear:
                inputsim.send_combo(["ctrl"], 0x41)
                inputsim.send_combo([], 0x2E)
            inputsim.send_unicode_text(text, ctx.check)
        _real_input(ctx, win, do)
        return done("sendinput:unicode")

    raise ToolError(f"could not type into {eid} ({'; '.join(tried) or 'no applicable method'})")


def _safe(fn, default):
    try:
        return fn()
    except COMError:
        return default


# ---------- key ----------

def key(ctx: Ctx, combo: str, window: str | None, eid: str | None, repeat: int, method: str) -> str:
    if method not in METHODS or method == "uia":
        raise ToolError("method must be auto, postmessage or sendinput")
    if not 1 <= repeat <= 50:
        raise ToolError("repeat must be 1..50")
    mods, name, vk = inputsim.parse_combo(combo)
    if eid:
        entry, win = _entry_window(ctx, eid)
        target = _hwnd_for(entry)
    elif window:
        win = resolve(window)
        policy.check_app(ctx.cfg, win.proc, win.title)
        ctx.meta["window"] = win.label()
        entry = None
        target = w.focus_hwnd_of_thread(win.tid) or win.hwnd
    else:
        raise ToolError("pass window or element_id")
    with window_lock(ctx, win.hwnd):
        emit(ctx, win.hwnd, f"key {combo}", entry.el if entry else None, entry.name if entry else "")
        return _key(ctx, combo, mods, name, vk, win, entry, target, repeat, method)


def _key(ctx, combo, mods, name, vk, win, entry, target, repeat, method) -> str:
    snap = (lambda: _snapshot(entry, win)) if entry else (lambda: _win_snapshot(win))
    before = snap()
    img_before = _pixel_snap(win)
    fg_before = w.GetForegroundWindow()
    printable = not mods and name in inputsim.CHAR_KEYS
    background_ok = printable or (set(mods) <= {"alt"} and name not in inputsim.CHAR_KEYS)
    if method in ("auto", "postmessage") and background_ok:
        for _ in range(repeat):
            ctx.check()
            if printable:
                inputsim.char_message(target, name, ctx.check)
            else:
                inputsim.post_key(target, vk, "alt" in mods)
        used = "sendmessage:wm_char" if printable else "postmessage:wm_keydown"
    elif method == "postmessage":
        raise ToolError(f"'{combo}' cannot be sent in background: apps read ctrl/shift/win state from real "
                        "keyboard. Use method='auto' (real input when the user is idle).")
    else:
        def do():
            time.sleep(0.1)
            inputsim.send_combo(mods, vk, repeat)
        _real_input(ctx, win, do)
        used = "sendinput"
    ctx.meta["method"] = used
    time.sleep(0.35)
    focus = give_focus_back(fg_before, win.hwnd, used)
    changed, text = _verdict(before, snap(), bool(entry and entry.password), img_before, _pixel_snap(win))
    return f"ok: key {combo} x{repeat} -> 0x{target:X} via {used}; changed: {str(changed).lower()}; {text}{focus}"


# ---------- open_app ----------

def _start_menu_lookup(name: str) -> str | None:
    roots = [Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs",
             Path(os.environ.get("APPDATA", "")) / r"Microsoft\Windows\Start Menu\Programs"]
    q = name.casefold()
    contains = []
    for root in roots:
        if not root.is_dir():
            continue
        for lnk in root.rglob("*.lnk"):
            stem = lnk.stem.casefold()
            if stem == q:
                return str(lnk)
            if q in stem and "uninstall" not in stem:
                contains.append(str(lnk))
    return min(contains, key=len) if contains else None


def _shell_execute(target: str, args: str) -> tuple[int, int]:
    """Returns (pid, process handle); the caller closes the handle."""
    sei = w.SHELLEXECUTEINFOW(cbSize=ctypes.sizeof(w.SHELLEXECUTEINFOW),
                              fMask=w.SEE_MASK_NOCLOSEPROCESS | w.SEE_MASK_FLAG_NO_UI,
                              lpVerb="open", lpFile=target, lpParameters=args or None,
                              nShow=w.SW_SHOWNOACTIVATE)
    if not w.ShellExecuteExW(ctypes.byref(sei)):
        raise ToolError(f"could not start '{target}' (error {ctypes.get_last_error()})")
    return (w.GetProcessId(sei.hProcess) if sei.hProcess else 0), sei.hProcess


def has_caption(hwnd: int) -> bool:
    return w.GetWindowLongPtrW(hwnd, -16) & 0x00C00000 == 0x00C00000


def hide_window(ctx: Ctx, window: str) -> str:
    win = resolve(window)
    policy.check_app(ctx.cfg, win.proc, win.title)
    ctx.meta["window"] = win.label()
    ctx.meta["method"] = "park"
    if workspace.is_parked(win.hwnd):
        return f"ok: 0x{win.hwnd:X} is already in the hidden agent workspace"
    fg = w.GetForegroundWindow()
    with window_lock(ctx, win.hwnd):
        workspace.park(win.hwnd, hide_taskbar=False, agent=ctx.agent)
    if fg == win.hwnd:
        nxt = [h for h in top_level_hwnds() if h != win.hwnd and w.IsWindowVisible(h)
               and w.GetWindowTextLengthW(h) and not workspace.is_offscreen(h) and not w.IsIconic(h)]
        if nxt:
            inputsim.activate(nxt[0], steal_from=win.hwnd)
    return (f"ok: moved 0x{win.hwnd:X} \"{win.title}\" into the hidden agent workspace (off-screen, still "
            "fully usable). The user gets it back with show_window, the panel, or its taskbar button.")


def show_window(ctx: Ctx, window: str, activate: bool) -> str:
    win = resolve(window)
    policy.check_app(ctx.cfg, win.proc, win.title)
    ctx.meta["window"] = win.label()
    ctx.meta["method"] = "unpark"
    fg = w.GetForegroundWindow()
    if not workspace.unpark(win.hwnd, activate=activate):
        return f"ok: 0x{win.hwnd:X} is not hidden; nothing to do"
    if not activate and fg and fg != win.hwnd and w.GetForegroundWindow() == win.hwnd:
        inputsim.activate(fg, steal_from=win.hwnd)
    emit(ctx, win.hwnd, "shown")
    return f"ok: 0x{win.hwnd:X} \"{win.title}\" is visible to the user again" + (" and focused" if activate else "")


def open_app(ctx: Ctx, name_or_path: str, args: str | list[str], wait_seconds: float, hidden: bool,
             wait: bool = False) -> str:
    cfg = ctx.cfg
    if not isinstance(args, str):
        args = subprocess.list2cmdline(args)
    spec = name_or_path.strip().strip('"')
    if not spec:
        raise ToolError("name_or_path is empty")
    if os.path.exists(spec):
        target, how = os.path.abspath(spec), "path"
    elif found := shutil.which(spec):
        target, how = found, "PATH"
    elif lnk := _start_menu_lookup(spec):
        target, how = lnk, "start menu"
    else:
        target, how = spec, "shell"
    for p in {spec, target}:
        if os.path.isabs(p):
            policy.check_path(cfg, p)
        policy.check_app(cfg, os.path.basename(p), "")
    policy.check_command(cfg, f"{target} {args}".strip())
    ctx.meta["window"] = target
    if not hidden:
        return _launch(ctx, target, how, args, wait_seconds, hidden, wait)
    try:
        # One hidden launch at a time across all agents: window ownership is decided by timing.
        with w.NamedLock("launch", 45):
            return _launch(ctx, target, how, args, wait_seconds, hidden, wait)
    except TimeoutError:
        raise ToolError("another agent is starting an app right now; retry in a few seconds")


def _is_descendant(wpid: int, root: int) -> bool:
    try:
        return any(p.pid == root for p in psutil.Process(wpid).parents()[:6])
    except psutil.Error:
        return False


def _launch(ctx: Ctx, target: str, how: str, args: str, wait_seconds: float, hidden: bool, wait_exit: bool) -> str:
    hbox = [0]  # process handle, kept open until the call ends
    try:
        return _launch_inner(ctx, target, how, args, wait_seconds, hidden, wait_exit, hbox)
    finally:
        if hbox[0]:
            w.CloseHandle(hbox[0])


def _launch_inner(ctx: Ctx, target: str, how: str, args: str, wait_seconds: float, hidden: bool, wait_exit: bool,
                  hbox: list) -> str:
    cfg = ctx.cfg
    pids_before = set(psutil.pids())
    wins_before = set(top_level_hwnds())
    titles_before = {x.hwnd: x.title for x in list_windows()}
    fg_before = w.GetForegroundWindow()
    if hidden and os.path.basename(target).casefold() == "explorer.exe" and "/separate" not in args.casefold():
        args = f"/separate,{args}" if args else "/separate"  # own process, so its windows are provably ours
    pid_box = [0]

    visible_before = {h for h in wins_before if w.IsWindowVisible(h)}

    def match(hwnd: int) -> bool:
        # Hidden pre-created windows count too: Explorer shows a pooled window instead of creating one.
        if hwnd in visible_before:
            return False
        # A still-invisible window may get WS_CAPTION only right before it is shown, so it is caught early
        # and filtered at the end; a visible one must already look like an app window.
        if w.IsWindowVisible(hwnd) and not has_caption(hwnd):
            return False
        return ours(w.thread_pid(hwnd)[1])

    expected = {os.path.basename(target).casefold()} if target.lower().endswith(".exe") else set()
    never_hide = {n.casefold() for n in cfg.never_hide}

    def ours(wpid: int) -> bool:
        """Only a process this call started: the launched pid, its descendants, or a brand-new process of
        the same program (Explorer /separate is started through COM, not as a child). Processes that
        existed before (the Explorer shell, single-instance apps) also own the user's own windows and
        dialogs, and a new process of another program may be the user's, so those are never hidden."""
        if wpid in pids_before:
            return False
        if proc_name(wpid).casefold() in never_hide:
            return False
        if wpid == pid_box[0]:
            return True
        if proc_name(wpid).casefold() in expected:
            return True
        return bool(pid_box[0]) and _is_descendant(wpid, pid_box[0])

    catcher = workspace.LaunchCatcher(match, fg_before) if hidden else None
    if catcher:
        catcher.start()
    try:
        pid, handle = _shell_execute(target, args)
    except ToolError:
        if catcher:
            catcher.wait(0, lambda: True)
        raise
    pid_box[0] = pid
    hbox[0] = handle
    if pid:
        ctx.track_pid(pid)
        expected.add(proc_name(pid).casefold())
    ctx.meta["method"] = "shellexecute" + (" hidden" if hidden else "")
    t_start = time.monotonic()
    wait = max(0.0, min(wait_seconds, 30.0))

    def exited() -> bool:
        return bool(hbox[0]) and command.exit_code(hbox[0]) is not None
    if catcher:
        first = [0.0]

        def settled() -> bool:
            ctx.check()
            if any(has_caption(h) for h in catcher.caught) and not first[0]:
                first[0] = time.monotonic()
            if wait_exit and exited() and not catcher.caught:
                return True
            return bool(first[0]) and time.monotonic() - first[0] > 3.0  # apps re-apply saved position ~2 s in
        catcher.wait(wait, settled)
        catcher.release_unshown()
        for h, placement in catcher.caught.items():
            if not w.IsWindow(h):
                continue
            if has_caption(h):
                workspace.park(h, hide_taskbar=not cfg.taskbar_buttons, agent=ctx.agent, placement=placement)
            else:
                l, t, r, b = catcher.candidates[h][1]
                workspace.set_noactivate(h, False)
                w.SetWindowPos(h, 0, l, t, r - l, b - t, w.SWP_NOACTIVATE | w.SWP_NOZORDER)
    deadline = time.monotonic() + (0.6 if catcher and catcher.caught else wait)
    new: list[Win] = []
    retitled: list[Win] = []
    while time.monotonic() < deadline:
        ctx.check()
        time.sleep(0.25)
        if wait_exit and exited():
            break
        current = list_windows()
        new = [x for x in current if x.hwnd not in wins_before]
        retitled = [x for x in current if x.hwnd in titles_before and titles_before[x.hwnd] != x.title]
        if new or retitled:
            time.sleep(0.4)
            current = list_windows()
            new = [x for x in current if x.hwnd not in wins_before]
            retitled = [x for x in current if x.hwnd in titles_before and titles_before[x.hwnd] != x.title]
            break
    lines = [f"ok: started {target} ({how}) via shellexecute" + (f", pid {pid}" if pid else "")]
    new = [x for x in new if ours(x.pid)]
    for x in new:
        if x.pid not in pids_before:
            ctx.track_pid(x.pid)
        if hidden and not workspace.is_parked(x.hwnd):
            workspace.park(x.hwnd, hide_taskbar=not cfg.taskbar_buttons, agent=ctx.agent)
        state = "hidden(agent workspace)" if workspace.is_parked(x.hwnd) else x.state
        if policy.app_rule(cfg, x.proc, x.title):
            lines.append(f"new window 0x{x.hwnd:X} [blocked by user config] {x.proc}")
        else:
            lines.append(f'new window 0x{x.hwnd:X} "{x.title}" {x.proc} {state}')
    fg = w.GetForegroundWindow()
    if hidden and fg != fg_before and fg_before and w.IsWindow(fg_before) and \
            (fg in {x.hwnd for x in new} or workspace.is_parked(fg)):
        inputsim.activate(fg_before, steal_from=fg)
        lines.append("(focus returned to the user's window)")
    if new and hidden:
        lines.append("windows are hidden from the user; call show_window when the user should see one")
    for x in retitled if not new else []:
        if not policy.app_rule(cfg, x.proc, x.title):
            lines.append(f'existing window changed (new tab?): 0x{x.hwnd:X} "{x.title}" {x.proc} {x.state}')
    code = command.exit_code(hbox[0]) if hbox[0] else None
    if not new and not retitled:
        if code is not None and not wait_exit:
            lines.append(f"process {pid} exited with code {code} (no window)")
        elif not wait_exit:
            lines.append("no new window appeared yet (app may reuse an existing window or open slowly); call list_windows")
    if wait_exit:
        if not hbox[0]:
            lines.append("cannot wait: the shell gave no process handle (URI, or a document opened by another process)")
        else:
            limit = t_start + max(0.0, min(wait_seconds, 600.0))
            while code is None and time.monotonic() < limit:
                ctx.check()
                time.sleep(0.1)
                code = command.exit_code(hbox[0])
            lines.append(f"process exited with code {code}" if code is not None
                         else f"process still running after {wait_seconds:g} s")
    return "\n".join(lines)


def close_window(ctx: Ctx, window: str, force: bool) -> str:
    win = resolve(window)
    policy.check_app(ctx.cfg, win.proc, win.title)
    ctx.meta["window"] = win.label()
    ctx.meta["method"] = "wm_close"
    with window_lock(ctx, win.hwnd):
        w.PostMessageW(win.hwnd, w.WM_CLOSE, 0, 0)
        deadline = time.monotonic() + 5
        while w.IsWindow(win.hwnd) and time.monotonic() < deadline:
            ctx.check()
            time.sleep(0.1)
    if not w.IsWindow(win.hwnd):
        return f'ok: closed 0x{win.hwnd:X} "{win.title}"; changed: true'
    if force:
        if not ctx.owned(win.pid):
            raise ToolError("force only works for apps started by the agent")
        command.kill_tree(win.pid)
        ctx.meta["method"] = "kill"
        return f'ok: killed process {win.pid} of 0x{win.hwnd:X} "{win.title}"; changed: true'
    dlg = next((x for x in list_windows() if x.hwnd != win.hwnd and x.pid == win.pid
                and w.GetWindow(x.hwnd, w.GW_OWNER) == win.hwnd and w.IsWindowVisible(x.hwnd)), None)
    ask = f' app asks something (dialog 0x{dlg.hwnd:X} "{dlg.title}"): call get_state' if dlg else " call get_state"
    return f"unverified: 0x{win.hwnd:X} still open; changed: false;{ask}"
