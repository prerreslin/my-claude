# computer-mcp: drawing, coordinate clicks, honest results

Contracts for the parallel build. Each agent writes ONLY its own files (see Ownership) and codes against
the signatures here. Do not change a signature without changing this file first.

## Ownership

| agent   | files it may write                                                        |
|---------|---------------------------------------------------------------------------|
| input   | computer_mcp/inputsim.py, computer_mcp/win32.py, computer_mcp/capture.py  |
| actions | computer_mcp/act.py, computer_mcp/config.py, config.toml, server.py       |
| observe | computer_mcp/observe.py                                                   |
| tests   | tests/test_draw_paint.py, tests/test_get_state_filters.py, README.md, edits of "ok:" asserts in existing tests |

Everything else is read-only for everyone.

## Coordinates

All new tools take points in the **client area** of the top-level window by default (`coords="client"`).
Other values:
- `"window"`: pixels of the window rectangle, same frame as `screenshot` at `scale=1.0` without `region`.
- `"screen"`: absolute virtual-screen pixels, same frame as the `@x,y` in get_state lines.

Conversion lives in win32 (input agent):

```python
def client_origin(hwnd: int) -> tuple[int, int]      # screen position of client (0,0), via ClientToScreen
def client_size(hwnd: int) -> tuple[int, int]        # GetClientRect width, height
def to_screen(hwnd: int, x: int, y: int, coords: str) -> tuple[int, int]   # coords in {"client","window","screen"}
```

`to_screen` raises ToolError for an unknown `coords`. For `"client"` and `"window"` it raises ToolError when the
point is outside the window rect/client size ("point (x,y) is outside the client area WxH").

## win32 additions (input agent)

Constants: `WM_MBUTTONDOWN=0x207, WM_MBUTTONUP=0x208, WM_MBUTTONDBLCLK=0x209, WM_RBUTTONDBLCLK=0x206,
MK_MBUTTON=0x10, MOUSEEVENTF_MIDDLEDOWN=0x20, MOUSEEVENTF_MIDDLEUP=0x40, MOUSEEVENTF_ABSOLUTE=0x8000,
MOUSEEVENTF_VIRTUALDESK=0x4000, GW_OWNER=4`.
Functions: `ClientToScreen`, `GetClientRect`, `GetWindow` (ctypes bindings, same `_fn` style),
plus the three helpers above.

## inputsim additions (input agent)

```python
BUTTONS = ("left", "right", "middle")

def child_at(top: int, sx: int, sy: int) -> tuple[int, int, int]
    # deepest visible child window under screen point; returns (hwnd, x, y) in that hwnd's client coords

def interpolate(points: list[tuple[int, int]], step_px: int = 4) -> list[tuple[int, int]]
    # densify a polyline so consecutive points are <= step_px apart; keeps every original vertex

def post_mouse_path(top: int, points_screen: list[tuple[int, int]], button: str, double: bool,
                    step_ms: int, check) -> int
    # Background input. Target = child_at(top, *points_screen[0]) and stays the same hwnd for the whole
    # gesture (like mouse capture); every point is converted to that hwnd's client coords (may go negative).
    # Sequence: WM_MOUSEMOVE(p0), XBUTTONDOWN(p0, MK flag), WM_MOUSEMOVE(pi, MK flag) for each interpolated
    # point with step_ms sleep, XBUTTONUP(last). double=True with one point: down, up, DBLCLK, up.
    # button="right" on a single point also posts WM_CONTEXTMENU. Calls check() every 32 points.
    # Returns the target hwnd. Raises ToolError if PostMessage fails.

def send_mouse_path(points_screen: list[tuple[int, int]], button: str, double: bool, step_ms: int, check) -> None
    # Real input. Saves the cursor, moves to p0, button down, moves through interpolated points
    # (SetCursorPos + zero-length MOUSEEVENTF_MOVE so apps see WM_MOUSEMOVE), button up, restores the cursor
    # in finally (button is released in finally too, even on error/stop). double: two down/up pairs at p0.

def click_at(x: int, y: int, kind: str) -> None   # existing; keep working (left/right/double), used by act.py

@contextmanager
def mouse_lease(agent: str, timeout_s: float):
    # The ONE physical mouse+keyboard, shared by all agents and server processes.
    # Cross-process: win32.NamedLock("realinput", timeout_s). On enter writes the owner name to
    # .runtime/realinput_owner.txt, on exit clears it. On timeout raises
    # ToolError(f"real mouse/keyboard is busy with agent '{owner}' (waited {timeout_s:.0f}s); retry later")

def real_input_mode(cfg) -> str            # "off" | "visible" | "always"  (reads cfg.real_input)
def require_idle(cfg, check) -> None       # existing; raises ToolError only when real_input_mode(cfg) == "off"
```

## capture additions (input agent)

```python
def snap(hwnd: int) -> "PIL.Image.Image | None"
    # cheap full-window capture for change detection: PrintWindow, fallback screen copy, grayscale, half size.
    # None if minimized or capture fails. Never raises.

def diff(a, b) -> tuple[int, tuple[int, int, int, int] | None]
    # (changed pixel count at full scale, bbox (x, y, w, h) in window coords at full scale) with a small noise
    # threshold (abs delta > 24). (0, None) if a or b is None or sizes differ (sizes differ -> count = -1).
```

## config (actions agent)

- `[input] allow_real_input` accepts `false | true | "visible"`. Parsed into `Config.real_input: str`:
  false -> "off", true -> "always", "visible" -> "visible". **Default "visible"** (in Config and config.toml).
  Keep a read-only property `allow_real_input` -> `real_input != "off"` for compatibility.
- "visible": real input only for windows the user can see: not parked, not minimized, on the current
  virtual desktop. "always": may restore a minimized window (inputsim.foreground does it). Parked windows never
  get real input in any mode.
- `[input] real_input_wait_seconds = 30` -> `Config.real_input_wait_seconds: float` (mouse_lease timeout).
- `[output] max_lines = 0` -> `Config.max_lines: int` (0 = unlimited) default line cap for get_state.
- `[workspace] hide_agent_windows` already exists; open_app(hidden=None) uses it. Keep.

## Result format (actions agent)

Mouse tools (click, double_click, right_click, click_at, drag) return one line:

```
ok: <what> via <method>; changed: true; <evidence>
unverified: <what> via <method>; changed: false; <hint>
```

- `changed` is true if UIA state changed (existing `_snapshot`/`_diff` signals), a new window appeared,
  or `capture.diff` reports > 20 changed pixels. Evidence for pixels: `pixels changed in WxH at x,y (window coords)`.
- `_diff` becomes `_diff(a, b, secret) -> tuple[bool, str]`.
- `key` keeps the `ok:` prefix but adds `changed: true|false;` after `via <method>;`.
- `type` unchanged.
- Hard failures stay `error: ...` (ToolError).

## Tools (actions agent writes server.py + act.py)

```python
click_at(window: str, x: int, y: int, button: "left"|"right"|"middle" = "left", double: bool = False,
         coords: "client"|"window"|"screen" = "client", method: "auto"|"postmessage"|"sendinput" = "auto",
         agent: str | None = None) -> str

drag(window: str, points: list[list[int]] (min 2 points, max 2000, each [x, y]),
     button: "left"|"right"|"middle" = "left", coords = "client", step_ms: int = 8 (0..50),
     method: "auto"|"postmessage"|"sendinput" = "auto", agent: str | None = None) -> str
```

act.py:
```python
def click_at(ctx, window, x, y, button, double, coords, method) -> str
def drag(ctx, window, points, button, coords, step_ms, method) -> str
```

Method chain for both:
1. `postmessage`: `inputsim.post_mouse_path`, wait 0.3 s, `capture.diff` of before/after `capture.snap`.
2. In `auto`, only if step 1 shows no pixel change AND real input is allowed for this window (mode + idle):
   `sendinput` via `_real_input` -> `inputsim.send_mouse_path`, then diff again.
   If real input is not allowed, return `unverified:` with hint: for a parked window
   "app may ignore window messages; call show_window, then retry with method='sendinput'".
3. `method="sendinput"` skips step 1.

Both take `window_lock(ctx, hwnd)` and `policy.check_app`, emit overlay (`emit(ctx, hwnd, "drag")` /
`"click"`), and set `ctx.meta["method"]`, `ctx.meta["window"]`.

`_real_input(ctx, win, fn)` in act.py: checks mode ("visible" rules above, parked -> ToolError), then
`inputsim.require_idle`, then `inputsim.mouse_lease(ctx.agent, cfg.real_input_wait_seconds)`, then
`inputsim.foreground(win.hwnd)`, then fn(). Used by click, type, key, click_at, drag.

`screenshot` tool text gains: `; client area at +dx,+dy` (window coords of client (0,0), before scaling) so
agents can map image pixels to client coords: `client = image_px / scale - (dx, dy)`.

## get_state / find (observe agent; actions agent wires the params in server.py)

```python
observe.tool_get_state(cfg, window, depth, mode, root, page, list_items, agent="",
                       groups: list[str] | None = None, max_lines: int | None = None) -> str
observe.tool_find(cfg, window, query, role, limit, agent="") -> str   # signature unchanged
observe.popup_windows(win: Win) -> list[int]
```

server.py params:
- `groups: list[str] | None` "Only subtrees of named containers (Group, ToolBar, Pane, Menu, Tab, List, ...)
  whose name contains one of these substrings, case-insensitive. Example for Paint: ['Инструменты','Фигуры']."
- `max_lines: int | None` (10..2000) "Cap on element lines; default from config (0 = no cap)."

Behaviour:
- groups: a matching container prints its ancestor path as one line `path: Window "x" > Pane "y" > Group "z"`,
  then its subtree as usual. Non-matching branches are walked but not printed. No match -> line
  `no group matched; named groups: a, b, c` (up to 40 names).
- max_lines: after N element lines stop and append
  `-- truncated at N lines. Narrow with groups=[...] (named groups: a, b, c ...) or root=<id> --`.
  Applied before pagination.
- Popups: `popup_windows(win)` = visible top-level windows of the same process (not `win.hwnd`) that are owned
  by `win.hwnd` (GW_OWNER chain) OR whose class name contains "Popup" (PopupHost, Xaml_WindowedPopupClass)
  OR class "#32768" (menu). get_state prints them FIRST, each as `popup 0x<hwnd> class=<cls>` followed by its
  UIA subtree (same filter/depth), then the main tree. Element ids are stored with `top=win.hwnd` (the parent)
  so actions lock and check the parent window. find() searches popups too; read_text(window) includes them.
  Skip popups when `root` is given.

## Tests (tests agent)

- `tests/test_draw_paint.py`: opens mspaint with `hidden=false`, finds the canvas, `drag` a 2-point line and a
  5-point polyline, `click_at` with fill, asserts `changed: true` or reports which method worked. Real-input
  steps run only when env `CMCP_REAL_INPUT_TESTS=1`; without it they are skipped with a printed note.
  Closes Paint without saving at the end (key alt+f4 then the "Не сохранять"/"Don't save" button via find).
- `tests/test_get_state_filters.py`: Paint get_state with `max_lines=40` -> output has "truncated at 40";
  `groups=[...]` picked from that list -> only that group; open a ribbon dropdown (click a SplitButton or
  "Text" tool) and assert a `popup 0x` line appears or report that none did.
- Existing tests: asserts `res.startswith("ok:")` on clicks where no change is guaranteed become
  `not res.startswith("error")`. Keep the rest.
- README.md: document click_at, drag, coords, result format, get_state groups/max_lines/popups, real input
  modes, mouse lease.
