"""Read-only tools: list_windows, get_state, find, read_text."""
import re
import time

from comtypes import COMError

from . import policy, uia, workspace
from . import win32 as w
from .config import Config
from .errors import ToolError
from .uia import EXPAND_NAMES, ROLE_IDS, TOGGLE_NAMES, Node, auto, store
from .windows import Win, list_windows, resolve, top_level_hwnds

INTERACTIVE = {"Button", "CheckBox", "ComboBox", "Edit", "Hyperlink", "ListItem", "MenuItem", "RadioButton",
               "Slider", "Spinner", "SplitButton", "TabItem", "TreeItem", "DataItem", "HeaderItem", "Document",
               "Calendar"}
CONTAINERS = {"Window", "Pane", "Group", "List", "Tree", "Table", "DataGrid", "Menu", "MenuBar", "ToolBar",
              "Tab", "Custom", "Header", "StatusBar", "AppBar"}
SKIP_SUBTREE = {"ScrollBar", "TitleBar", "Thumb"}
ACTION_PATTERNS = {"invoke", "value", "toggle", "expand", "select"}


def q(s: str, limit: int = 80) -> str:
    s = s.replace("\\", "\\\\").replace('"', '\\"').replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")
    return '"' + (s if len(s) <= limit else s[:limit] + "...") + '"'


_INVIS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
ROW_ROLES = {"ListItem", "DataItem", "TreeItem"}
CELL_ROLES = {"Edit", "Text"}
# window chrome and per-column filter buttons: hidden unless filter=all or verbose
NOISE_NAMES = {"minimize", "maximize", "restore", "close", "свернуть", "развернуть", "восстановить", "закрыть",
               "свернуть окно", "развернуть окно", "свернуть группу", "non client input sink window",
               "фильтр с раскрывающимся списком", "системное меню", "system"}


def clean(s: str) -> str:
    return _INVIS.sub("", s)


def fmt(eid: str, n: Node, rects: bool = True, compact: bool = False, hide_name: bool = False) -> str:
    parts = [f"[{eid}] {n.role}"]
    name = clean(n.name) if compact else n.name
    if name and not hide_name:
        parts.append(q(name, 60 if compact else 80))
    if n.value is not None and n.role != "Document":
        value = clean(n.value) if compact else n.value
        if n.password:
            parts.append("value=***")
        elif value != name and not (compact and not value):
            parts.append(f"value={q(value)}")
    if not n.enabled:
        parts.append("disabled")
    if n.focused:
        parts.append("focused")
    if n.toggle in TOGGLE_NAMES:
        parts.append(TOGGLE_NAMES[n.toggle])
    if n.expand in EXPAND_NAMES:
        parts.append(EXPAND_NAMES[n.expand])
    if n.selected:
        parts.append("selected")
    if n.password:
        parts.append("password")
    if rects:
        x, y, wd, ht = n.rect
        parts.append(f"@{x},{y} {wd}x{ht}")
    return " ".join(parts)


def window_header(win: Win) -> str:
    desk = "" if win.on_current_desktop else f" desktop={win.desktop}(other)"
    state = "hidden(agent workspace)" if workspace.is_parked(win.hwnd) else win.state
    return f'window 0x{win.hwnd:X} {q(win.title, 120)} {win.proc} pid={win.pid} {state}{desk}'


def checked_window(cfg: Config, spec: str) -> Win:
    win = resolve(spec)
    policy.check_app(cfg, win.proc, win.title)
    return win


PARKED_NOTE = ("note: this app empties its UI tree while minimized, so the window was moved into the hidden agent "
               "workspace (restored off-screen, user does not see it). Call show_window when the user should see it.")


def open_root(cfg: Config, win: Win, agent: str = ""):
    """Root element of the window. XAML apps (Explorer, Settings...) have no tree while minimized."""
    a = auto()
    root = a.root_of(win.hwnd)
    if not win.minimized or len(a.descendants(root)) > 12:
        return root, ""
    if not cfg.park_empty_minimized:
        return root, ("note: this app empties its UI tree while minimized. Ask the user to restore the window, "
                      "or they can set [workspace] park_empty_minimized = true.")
    workspace.park(win.hwnd, hide_taskbar=False, agent=agent)
    for _ in range(30):
        time.sleep(0.1)
        root = a.root_of(win.hwnd)
        if len(a.descendants(root)) > 12:
            break
    win.minimized = bool(w.IsIconic(win.hwnd))
    return root, PARKED_NOTE


def paginate(header: str, lines: list[str], page: int, max_chars: int, how_to_next: str) -> str:
    pages: list[list[str]] = [[]]
    size = 0
    step = max(200, max_chars - 200)
    pieces = [ln[i:i + step] for ln in lines for i in range(0, max(len(ln), 1), step)]
    for line in pieces:
        if size + len(line) + 1 > max_chars and pages[-1]:
            pages.append([])
            size = 0
        pages[-1].append(line)
        size += len(line) + 1
    total = len(pages)
    if page < 1 or page > total:
        raise ToolError(f"page {page} out of range 1..{total}")
    body = "\n".join(pages[page - 1])
    out = f"{header}\n{body}" if body else f"{header}\n(no matching elements)"
    if total > 1:
        out += f"\n-- truncated: page {page}/{total}. Next: {how_to_next.format(page=page + 1)} --" \
            if page < total else f"\n-- page {page}/{total} (last) --"
    return out


def tool_list_windows(cfg: Config, name: str = "") -> str:
    rows = []
    wanted = name.strip().casefold()
    hidden = workspace.parked()
    for win in list_windows():
        rule = policy.app_rule(cfg, win.proc, win.title)
        desk = "" if win.on_current_desktop else f" desktop=other:{win.desktop}"
        state = "hidden(agent workspace)" if win.hwnd in hidden else win.state
        state = "" if state == "normal" else f" {state}"
        # a blocked title must not be guessable through the filter
        if wanted and wanted not in win.proc.casefold() and (rule or wanted not in win.title.casefold()):
            continue
        if rule:
            rows.append(f"0x{win.hwnd:X} [blocked by user config] {win.proc}{state}{desk}")
        else:
            rows.append(f"0x{win.hwnd:X} {q(win.title, 60)} {win.proc}{state}{desk}")
    return "\n".join(rows) if rows else (f"no window matches {q(name)}" if wanted else "no windows")


def _shown(n: Node, mode: str, minimized: bool) -> tuple[bool, bool]:
    """Returns (show line, descend into children)."""
    if mode == "all":
        return True, True
    if n.role in SKIP_SUBTREE:
        return False, False
    if n.offscreen and not minimized and n.role not in ("Window", "Pane"):
        return False, False
    if n.role in INTERACTIVE or n.pats & ACTION_PATTERNS:
        return True, True
    if n.name and (n.role in CONTAINERS or n.role == "Text" or n.focusable):
        return True, True
    return False, True


GROUP_ROLES = CONTAINERS | {"Group", "ToolBar", "Pane", "Menu", "MenuBar", "Tab", "List", "Tree", "AppBar", "Custom"}


_LAST: dict = {}  # shortcut: last tree per window/root kept in memory, never written to disk


class _Stop(Exception):
    pass


def popup_windows(win: Win) -> list[int]:
    out = []
    for h in top_level_hwnds():
        if h == win.hwnd or not w.IsWindowVisible(h) or w.thread_pid(h)[1] != win.pid:
            continue
        cls = w.class_name(h)
        owner, owned = h, False
        for _ in range(8):
            owner = w.GetWindow(owner, w.GW_OWNER)
            if not owner:
                break
            if owner == win.hwnd:
                owned = True
                break
        if owned or "Popup" in cls or cls == "#32768":
            out.append(h)
    return out


def _in_main_tree(a, el, top: int) -> bool:
    """WinUI/XAML popups are already children of the main window in the UIA tree."""
    try:
        parent = a.raw_walker.GetParentElement(el)
    except COMError:
        return False
    h = a.hwnd_of(parent) if parent else 0
    return bool(h) and w.GetAncestor(h, w.GA_ROOT) == top


def _popup_roots(win: Win) -> list[tuple[int, str, object]]:
    a = auto()
    roots = []
    for h in popup_windows(win):
        try:
            el = a.root_of(h)
        except ToolError:
            continue
        if not _in_main_tree(a, el, win.hwnd):
            roots.append((h, w.class_name(h), el))
    return roots


def _group_names(start, a) -> list[str]:
    out: list[str] = []
    for el in a.descendants(start):
        n = uia.node(el)
        if n.name and n.role in GROUP_ROLES and n.name not in out:
            out.append(n.name)
            if len(out) >= 15:
                break
    return out


def tool_get_state(cfg: Config, window: str, depth: int, mode: str, root: str | None, page: int,
                   list_items: int | None, agent: str = "", groups: list[str] | None = None,
                   max_lines: int | None = None, rects: bool = False, verbose: bool = False, diff: bool = False) -> str:
    if mode not in ("interactive", "all"):
        raise ToolError("filter must be 'interactive' or 'all'")
    win = checked_window(cfg, window)
    a = auto()
    note = ""
    if root:
        entry = store.get(root)
        if entry.top != win.hwnd:
            raise ToolError(f"{root} belongs to another window (0x{entry.top:X})")
        start = entry.el
    else:
        start, note = open_root(cfg, win, agent)
    limit_items = list_items or cfg.list_items
    wanted = [g.casefold() for g in groups or [] if g and g.strip()]
    cap = max_lines or 0
    lines: list[str] = []
    names: list[str] = []
    visited = 0
    capped = False
    matched = False
    emitted = 0
    compact = not verbose
    pad = " " if compact else "  "
    printed: set[str] = set()

    def emit(line: str):
        nonlocal emitted
        if cap and emitted >= cap:
            raise _Stop
        lines.append(line)
        emitted += 1

    def walk(el, n: Node, level: int, indent: int, path: list[str], active: bool, shown_name: str = ""):
        nonlocal visited, capped, matched
        show, descend = _shown(n, mode, win.minimized)
        if level == 0:
            show, descend = True, True
        elif n.role == "Text" and mode == "interactive" and n.name == shown_name:
            show = False
        elif compact and mode == "interactive":
            if n.role == "Button" and not n.enabled:
                return  # disabled buttons cannot be used; filter=all shows them
            if n.name.casefold() in NOISE_NAMES and n.role in ("Button", "MenuItem", "Pane", "Window", "Text"):
                return
            if not clean(n.name) and n.role in ("AppBar", "Group", "Pane", "Custom"):
                show = False
            elif n.role == "Edit" and n.value and shown_name and clean(n.value) == clean(shown_name):
                show = False  # group header repeated as an Edit
        if wanted:
            label = n.role + (f" {q(n.name, 60)}" if n.name else "")
            if n.name and n.role in GROUP_ROLES:
                if n.name not in names:
                    names.append(n.name)
                if not active and any(g in n.name.casefold() for g in wanted):
                    active, matched, indent, show = True, True, 0, True
                    lines.append("path: " + " > ".join(path + [label]))
            show = show and active
            if n.name or level == 0:
                path = path + [label]
        child_indent = indent
        row = False
        if show:
            eid = store.put(n, win.hwnd)
            if compact and level and n.rid and eid in printed:
                return  # same element reached twice (e.g. Document inside Group): print once
            printed.add(eid)
            hide = compact and bool(n.name) and bool(shown_name) and n.name in shown_name and n.role in ROW_ROLES | {"Group", "Pane"}
            row = compact and mode == "interactive" and n.role in ROW_ROLES and descend and level < depth
            head = fmt(eid, n, rects, compact, hide)
            if row:
                kids0 = [uia.node(k) for k in a.children(el)]
                visited += len(kids0)
                if kids0 and len(kids0) <= 12 and all(k.role in CELL_ROLES and not k.password for k in kids0):
                    cells = []
                    for k in kids0:
                        store.put(k, win.hwnd)  # children keep their ids for click/type/root=
                        c = clean(k.value if k.value is not None else k.name)
                        if c and c != clean(n.name) and c not in clean(n.name):
                            cells.append(c)
                        elif not c:
                            cells.append("")
                    while cells and not cells[-1]:
                        cells.pop()
                    emit(pad * indent + head + "".join(" | " + c.replace("\n", " ") for c in cells))
                    return
            emit(pad * indent + head)
            child_indent = indent + 1
            shown_name = n.name
        if not descend or level >= depth:
            return
        if visited >= cfg.max_nodes:
            capped = True
            return
        kids = a.children(el)
        visited += len(kids)
        nodes = [uia.node(k) for k in kids]
        cut = len(nodes) > limit_items + 5
        seq = nodes[:limit_items] if cut else nodes
        i = 0
        while i < len(seq):
            kn = seq[i]
            j = i
            while compact and mode == "interactive" and j < len(seq) and seq[j].role == "SplitButton" and not wanted:
                j += 1
            if j - i >= 3:  # breadcrumb: one line, ids kept
                emit(pad * child_indent + "SplitButtons " + " > ".join(f"[{store.put(b, win.hwnd)}]{clean(b.name)}" for b in seq[i:j]))
                i = j
                continue
            walk(kn.el, kn, level + 1, child_indent, path, active, shown_name)
            i += 1
        if cut and (active or not wanted):
            rest = nodes[limit_items:]
            roles: dict[str, int] = {}
            for r in rest:
                roles[r.role] = roles.get(r.role, 0) + 1
            summary = ", ".join(f"{k}x{v}" for k, v in sorted(roles.items(), key=lambda kv: -kv[1]))
            pid = store.put(n, win.hwnd)
            lines.append(pad * child_indent + f"... +{len(rest)} more ({summary}). "
                         f"Use find() or get_state(root=\"{pid}\", list_items={len(nodes)})")

    stopped = False
    try:
        if not root:
            for h, cls, pel in _popup_roots(win):
                before = len(lines)
                head = f"popup 0x{h:X} class={cls}"
                if not wanted:
                    emit(head)
                walk(pel, uia.node(pel), 0, 0, [], False)
                if wanted and len(lines) > before:
                    lines.insert(before, head)
        walk(start, uia.node(start), 0, 0, [], False)
    except _Stop:
        stopped = True
    if wanted and not matched and not stopped:
        shown = ", ".join(names[:40])
        lines.append(f"no group matched; named groups: {shown}" if shown else "no group matched; no named groups")
    if stopped:
        listed = ", ".join(names[:15] or _group_names(start, a))
        lines.append(f"-- truncated at {cap} lines. Narrow with groups=[...] (named groups: {listed} ...) "
                     f"or root=<id> --")
    elif capped:
        lines.append(f"-- truncated: node limit {cfg.max_nodes} reached; use root=<id> to inspect a subtree --")
    args = f'window="0x{win.hwnd:X}"' + (f', root="{root}"' if root else "") + (", filter=\"all\"" if mode == "all" else "") \
        + (", rects=true" if rects else "")
    header = window_header(win) + (f"\n{note}" if note else "")
    if diff and page == 1:
        key = (win.hwnd, root or "", mode, tuple(wanted))
        cur = [ln.strip() for ln in lines]
        prev = _LAST.get(key)
        _LAST[key] = cur
        if prev is not None:
            ps, cs = set(prev), set(cur)
            added = [ln for ln in cur if ln not in ps]
            gone = [ln for ln in prev if ln not in cs]
            body = ["+ " + ln for ln in added] + ["- " + ln for ln in gone]
            return (header + f"\n-- diff vs previous get_state: +{len(added)} -{len(gone)}, {len(cs & ps)} unchanged "
                    "(call without diff for the full tree) --\n" + "\n".join(body or ["(no changes)"]))
    return paginate(header, lines, page, cfg.max_chars, f"get_state({args}, page={{page}})")


def tool_find(cfg: Config, window: str, query: str, role: str | None, limit: int, agent: str = "",
              verbose: bool = False) -> str:
    win = checked_window(cfg, window)
    a = auto()
    conds = []
    if query:
        conds.append(a.name_condition(query))
    if role:
        cid = ROLE_IDS.get(role.casefold())
        if cid is None:
            raise ToolError(f"unknown role '{role}'. Valid: {', '.join(sorted(r.title() for r in ROLE_IDS))}")
        conds.append(a.role_condition(cid))
    if not conds:
        raise ToolError("pass query and/or role")
    cond = conds[0] if len(conds) == 1 else a.uia.CreateAndCondition(conds[0], conds[1])
    root, note = open_root(cfg, win, agent)
    found = [("", el) for el in a.descendants(root, cond)]
    for h, _, pel in _popup_roots(win):
        found += [(f"(popup 0x{h:X}) ", el) for el in a.descendants(pel, cond)]
    if verbose:
        lines = [pre + fmt(store.put(n, win.hwnd), n) for pre, n in ((p, uia.node(el)) for p, el in found[:limit])]
    else:  # compact: [id] Role "Name" states, no value, no coordinates
        lines = []
        for pre, el in ((p, el) for p, el in found[:limit]):
            n = uia.node(el)
            n.value = None
            lines.append(pre + fmt(store.put(n, win.hwnd), n, False, True))
    if len(found) > limit:
        lines.append(f"-- {len(found) - limit} more matches; refine query or raise limit --")
    header = window_header(win) + (f"\n{note}" if note else "")
    return header + "\n" + ("\n".join(lines) if lines else "no matches")


TEXT_ROLES = {"Text", "Hyperlink", "ListItem", "DataItem", "TreeItem", "HeaderItem", "Button", "MenuItem",
              "TabItem", "CheckBox", "RadioButton", "Header", "StatusBar", "Group"}


def _collect_text(nodes: list[Node]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for n in nodes:
        if n.password:
            continue
        text = None
        if "text" in n.pats and n.role in ("Document", "Edit"):
            text = uia.element_text(n.el)
        if not text and n.value:
            text = n.value
        if not text and n.name and n.role in TEXT_ROLES:
            text = n.name
        if text and text.strip() and text not in seen:
            seen.add(text)
            out.append(text.rstrip())
    return out


def tool_read_text(cfg: Config, target: str, page: int, agent: str = "", max_chars: int = 3000) -> str:
    a = auto()
    target = target.strip()
    more = f", max_chars={max_chars}" if max_chars != 3000 else ""
    if target.startswith("e") and target[1:].isdigit():
        entry = store.get(target)
        win = resolve(f"0x{entry.top:X}")
        policy.check_app(cfg, win.proc, win.title)
        if entry.password:
            raise ToolError("element is a password field; its text is not readable")
        text = uia.element_text(entry.el)
        chunks = [text] if text else _collect_text([uia.node(entry.el)] + list(map(uia.node, a.descendants(entry.el))))
        header = f"text of {target} in window 0x{win.hwnd:X}"
        nxt = f'read_text(target="{target}", page={{page}}{more})'
    else:
        win = checked_window(cfg, target)
        root, note = open_root(cfg, win, agent)
        nodes = [uia.node(root)] + list(map(uia.node, a.descendants(root)[: cfg.max_nodes]))
        chunks = []
        for h, cls, pel in _popup_roots(win):
            pn = [uia.node(pel)] + list(map(uia.node, a.descendants(pel)[: cfg.max_nodes]))
            chunks += [f"popup 0x{h:X} class={cls}"] + _collect_text(pn)
        chunks += _collect_text(nodes)
        header = f"text of {window_header(win)}" + (f"\n{note}" if note else "")
        nxt = f'read_text(target="0x{win.hwnd:X}", page={{page}}{more})'
    lines = "\n".join(chunks).split("\n")
    return paginate(header, lines, page,
                    max_chars, nxt)
