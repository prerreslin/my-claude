"""Thin layer over IUIAutomation (comtypes). All callers run in MTA threads."""
import threading
from collections import OrderedDict
from dataclasses import dataclass

import comtypes
import comtypes.client
from comtypes import COMError

from .errors import ToolError

UIA = comtypes.client.GetModule("UIAutomationCore.dll")

ROLES = {50000 + i: n for i, n in enumerate(
    "Button Calendar CheckBox ComboBox Edit Hyperlink Image ListItem List Menu MenuBar MenuItem "
    "ProgressBar RadioButton ScrollBar Slider Spinner StatusBar Tab TabItem Text ToolBar ToolTip Tree "
    "TreeItem Custom Group Thumb DataGrid DataItem Document SplitButton Window Pane Header HeaderItem "
    "Table TitleBar Separator SemanticZoom AppBar".split())}
ROLE_IDS = {n.casefold(): i for i, n in ROLES.items()}

PROPS = {
    "name": UIA.UIA_NamePropertyId,
    "ctype": UIA.UIA_ControlTypePropertyId,
    "rect": UIA.UIA_BoundingRectanglePropertyId,
    "enabled": UIA.UIA_IsEnabledPropertyId,
    "focused": UIA.UIA_HasKeyboardFocusPropertyId,
    "offscreen": UIA.UIA_IsOffscreenPropertyId,
    "password": UIA.UIA_IsPasswordPropertyId,
    "hwnd": UIA.UIA_NativeWindowHandlePropertyId,
    "aid": UIA.UIA_AutomationIdPropertyId,
    "rid": UIA.UIA_RuntimeIdPropertyId,
    "focusable": UIA.UIA_IsKeyboardFocusablePropertyId,
    "invoke_p": UIA.UIA_IsInvokePatternAvailablePropertyId,
    "value_p": UIA.UIA_IsValuePatternAvailablePropertyId,
    "toggle_p": UIA.UIA_IsTogglePatternAvailablePropertyId,
    "expand_p": UIA.UIA_IsExpandCollapsePatternAvailablePropertyId,
    "select_p": UIA.UIA_IsSelectionItemPatternAvailablePropertyId,
    "text_p": UIA.UIA_IsTextPatternAvailablePropertyId,
    "value": UIA.UIA_ValueValuePropertyId,
    "readonly": UIA.UIA_ValueIsReadOnlyPropertyId,
    "toggle": UIA.UIA_ToggleToggleStatePropertyId,
    "expand": UIA.UIA_ExpandCollapseExpandCollapseStatePropertyId,
    "selected": UIA.UIA_SelectionItemIsSelectedPropertyId,
}

PATTERNS = {
    "invoke": (UIA.UIA_InvokePatternId, UIA.IUIAutomationInvokePattern),
    "value": (UIA.UIA_ValuePatternId, UIA.IUIAutomationValuePattern),
    "toggle": (UIA.UIA_TogglePatternId, UIA.IUIAutomationTogglePattern),
    "expand": (UIA.UIA_ExpandCollapsePatternId, UIA.IUIAutomationExpandCollapsePattern),
    "select": (UIA.UIA_SelectionItemPatternId, UIA.IUIAutomationSelectionItemPattern),
    "text": (UIA.UIA_TextPatternId, UIA.IUIAutomationTextPattern),
    "legacy": (UIA.UIA_LegacyIAccessiblePatternId, UIA.IUIAutomationLegacyIAccessiblePattern),
}

TOGGLE_NAMES = {0: "unchecked", 1: "checked", 2: "mixed"}
EXPAND_NAMES = {0: "collapsed", 1: "expanded", 2: "partially-expanded"}


def _plain(v):
    if isinstance(v, (str, bool, int, float, tuple)):
        return v
    return None


def as_int_handle(v) -> int:
    if v is None:
        return 0
    if hasattr(v, "value"):
        return v.value or 0
    return int(v)


@dataclass
class Node:
    el: object
    role: str
    name: str
    rect: tuple[int, int, int, int]
    enabled: bool
    focused: bool
    offscreen: bool
    password: bool
    hwnd: int
    aid: str
    rid: tuple
    focusable: bool
    pats: frozenset
    value: str | None
    readonly: bool
    toggle: int | None
    expand: int | None
    selected: bool | None


class Automation:
    def __init__(self):
        self.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        self.cr = self.uia.CreateCacheRequest()
        for pid in PROPS.values():
            self.cr.AddProperty(pid)
        self.view = self.uia.ControlViewCondition
        self.raw_walker = self.uia.RawViewWalker

    def root_of(self, hwnd: int):
        try:
            return self.uia.ElementFromHandleBuildCache(hwnd, self.cr)
        except COMError as e:
            raise ToolError(f"cannot open UI tree of window 0x{hwnd:X}: {e.args[1] if len(e.args) > 1 else e}")

    def children(self, el) -> list:
        try:
            arr = el.FindAllBuildCache(UIA.TreeScope_Children, self.view, self.cr)
        except COMError:
            return []
        if not arr:
            return []
        return [arr.GetElement(i) for i in range(arr.Length)]

    def descendants(self, el, cond=None) -> list:
        cond = self.view if cond is None else self.uia.CreateAndCondition(self.view, cond)
        try:
            arr = el.FindAllBuildCache(UIA.TreeScope_Descendants, cond, self.cr)
        except COMError:
            return []
        if not arr:
            return []
        return [arr.GetElement(i) for i in range(arr.Length)]

    def name_condition(self, text: str):
        flags = UIA.PropertyConditionFlags_IgnoreCase | UIA.PropertyConditionFlags_MatchSubstring
        by_name = self.uia.CreatePropertyConditionEx(UIA.UIA_NamePropertyId, text, flags)
        by_aid = self.uia.CreatePropertyConditionEx(UIA.UIA_AutomationIdPropertyId, text, flags)
        return self.uia.CreateOrCondition(by_name, by_aid)

    def role_condition(self, ctype: int):
        return self.uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, ctype)

    def hwnd_of(self, el) -> int:
        """Nearest window handle at or above the element."""
        cur = el
        for _ in range(64):
            try:
                h = as_int_handle(cur.CurrentNativeWindowHandle)
            except COMError:
                return 0
            if h:
                return h
            try:
                cur = self.raw_walker.GetParentElement(cur)
            except COMError:
                return 0
            if not cur:
                return 0
        return 0


def node(el) -> Node:
    def g(key):
        try:
            return _plain(el.GetCachedPropertyValue(PROPS[key]))
        except COMError:
            return None

    r = g("rect")
    rect = tuple(int(x) for x in r) if isinstance(r, tuple) and len(r) == 4 else (0, 0, 0, 0)
    pats = frozenset(k for k in ("invoke", "value", "toggle", "expand", "select", "text") if g(k + "_p"))
    value = g("value") if "value" in pats else None
    return Node(
        el=el,
        role=ROLES.get(g("ctype") or 0, "Unknown"),
        name=(g("name") or "").strip(),
        rect=rect,
        enabled=bool(g("enabled")),
        focused=bool(g("focused")),
        offscreen=bool(g("offscreen")),
        password=bool(g("password")),
        hwnd=int(g("hwnd") or 0),
        aid=g("aid") or "",
        rid=g("rid") or (),
        focusable=bool(g("focusable")),
        pats=pats,
        value=value if isinstance(value, str) else None,
        readonly=bool(g("readonly")),
        toggle=g("toggle") if "toggle" in pats else None,
        expand=g("expand") if "expand" in pats else None,
        selected=bool(g("selected")) if "select" in pats else None,
    )


def pattern(el, kind: str):
    pid, iface = PATTERNS[kind]
    try:
        p = el.GetCurrentPattern(pid)
    except COMError:
        return None
    if not p:
        return None
    try:
        return p.QueryInterface(iface)
    except COMError:
        return None


def element_text(el) -> str | None:
    """Full text of one element: TextPattern, then ValuePattern."""
    tp = pattern(el, "text")
    if tp is not None:
        try:
            return tp.DocumentRange.GetText(-1)
        except COMError:
            pass
    vp = pattern(el, "value")
    if vp is not None:
        try:
            return vp.CurrentValue
        except COMError:
            pass
    return None


@dataclass
class Entry:
    el: object
    top: int
    role: str
    name: str
    password: bool
    rid: tuple


class Store:
    """Short ids (e1, e2, ...) for UIA elements. Same RuntimeId keeps the same id across calls."""

    def __init__(self, cap: int = 20000):
        self.cap = cap
        self.items: OrderedDict[str, Entry] = OrderedDict()
        self.by_rid: dict[tuple, str] = {}
        self.n = 0
        self.lock = threading.Lock()

    def put(self, n: Node, top: int) -> str:
        key = (top, n.rid) if n.rid else None
        with self.lock:
            eid = self.by_rid.get(key) if key else None
            if eid is None or eid not in self.items:
                self.n += 1
                eid = f"e{self.n}"
                if key:
                    self.by_rid[key] = eid
            self.items[eid] = Entry(n.el, top, n.role, n.name, n.password, key or ())
            self.items.move_to_end(eid)
            while len(self.items) > self.cap:
                old, entry = self.items.popitem(last=False)
                self.by_rid.pop(entry.rid, None)
            return eid

    def get(self, eid: str) -> Entry:
        eid = eid.strip()
        with self.lock:
            entry = self.items.get(eid)
        if entry is None:
            raise ToolError(f"unknown element id '{eid}'. Call get_state or find to get fresh ids.")
        try:
            entry.el.CurrentProcessId
        except COMError:
            raise ToolError(f"element {eid} no longer exists. Call get_state again.")
        return entry


_shared: dict = {}
_shared_lock = threading.Lock()


def auto() -> Automation:
    with _shared_lock:
        if "a" not in _shared:
            _shared["a"] = Automation()
        return _shared["a"]


store = Store()
