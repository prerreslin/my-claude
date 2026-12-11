"""Click-through overlay: one cursor per agent plus a frame around the element it works on.

Lives in the panel process. Coordinates are physical pixels (Qt high-DPI scaling is disabled there),
the same space UI Automation reports.
"""
import ctypes
import math
import time
from ctypes import wintypes
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import win32 as w
from . import workspace

AGENT_COLORS = ["#D97757", "#2F5BD3", "#0F8A7E", "#B8338A", "#B26A00", "#6B4FC8"]  # first = Claude clay
VERBS = {"click": "клик", "double-click": "открывает", "right-click": "меню", "type": "вводит текст",
         "reading": "читает", "shown": "показал окно", "drag": "рисует"}
WDA_EXCLUDEFROMCAPTURE = 0x11
GWL_EXSTYLE = -20


def verb_ru(verb: str) -> str:
    if verb.startswith("key "):
        return "клавиша " + verb[4:]
    return VERBS.get(verb, verb)


@dataclass
class Agent:
    name: str
    color: QColor
    pos: QPointF | None = None
    start: QPointF | None = None
    goal: QPointF | None = None
    t0: float = 0.0
    rect: QRectF | None = None
    label: str = ""
    seen: float = 0.0
    hwnd: int = 0
    visible: bool = False
    busy_at: float = 0.0


@dataclass
class Flash:
    rect: QRectF
    color: QColor
    until: float


@dataclass
class LastAction:
    agent: str
    rel: tuple[int, int, int, int] | None
    label: str
    was_hidden: bool
    at: float = 0.0


class Overlay(QWidget):
    targeted = Signal(int)

    def __init__(self, cfg_getter):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.cfg = cfg_getter
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.agents: dict[str, Agent] = {}
        self.flashes: list[Flash] = []
        self.last: dict[int, LastAction] = {}
        self.font_label = QFont("Bahnschrift SemiCondensed", 9)
        self.font_label.setWeight(QFont.DemiBold)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self._watch_restores)
        self.watch.start(250)
        self._fit_screen()

    def color_for(self, name: str) -> QColor:
        if name not in self.agents:
            self.agents[name] = Agent(name, QColor(AGENT_COLORS[len(self.agents) % len(AGENT_COLORS)]))
        return self.agents[name].color

    def _fit_screen(self):
        l, t, r, b = w.virtual_screen()
        self.setGeometry(l, t, r - l, b - t)

    def _make_clickthrough(self):
        hwnd = int(self.winId())
        ex = w.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
        w.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex | w.WS_EX_LAYERED | w.WS_EX_TRANSPARENT | w.WS_EX_NOACTIVATE
                            | w.WS_EX_TOOLWINDOW)
        ctypes.windll.user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), WDA_EXCLUDEFROMCAPTURE)

    def _ensure_shown(self):
        if not self.isVisible():
            self._fit_screen()
            self.show()
            self._make_clickthrough()
        if not self.timer.isActive():
            self.timer.start(16)

    @staticmethod
    def _visible_at(hwnd: int, x: int, y: int) -> bool:
        if not w.IsWindow(hwnd) or w.IsIconic(hwnd) or w.is_cloaked(hwnd) or workspace.is_offscreen(hwnd):
            return False
        hit = w.WindowFromPoint(wintypes.POINT(x, y))
        return bool(hit) and w.GetAncestor(hit, w.GA_ROOT) == hwnd

    def on_target(self, msg: dict):
        cfg = self.cfg()
        if not cfg.overlay_enabled:
            return
        name = msg.get("agent") or "agent"
        color = self.color_for(name)
        agent = self.agents[name]
        hwnd = int(msg.get("hwnd", 0))
        wl, wt_, wr, wb = msg.get("wrect") or (0, 0, 0, 0)
        rect = msg.get("rect")
        label = f"{name}: {verb_ru(msg.get('verb', ''))}"
        if msg.get("name"):
            label += f" «{msg['name'][:28]}»"
        if rect:
            l, t, r, b = rect
            rel = (l - wl, t - wt_, r - wl, b - wt_)
        else:
            l, t, r, b = wl, wt_, wr, wb
            rel = None
        cx, cy = (l + r) // 2, (t + b) // 2
        visible = self._visible_at(hwnd, cx, cy)
        self.last[hwnd] = LastAction(name, rel, label, not visible, time.monotonic())
        self.targeted.emit(hwnd)
        agent.hwnd, agent.label, agent.seen, agent.visible = hwnd, label, time.monotonic(), visible
        if not visible:
            agent.rect = None
            return
        goal = QPointF(cx - self.x(), cy - self.y())
        agent.start = agent.pos or QPointF(goal.x() - 60, goal.y() + 40)
        agent.goal, agent.t0 = goal, time.monotonic()
        agent.rect = QRectF(l - self.x(), t - self.y(), r - l, b - t) if rect else None
        self._ensure_shown()

    def _watch_restores(self):
        """Window was hidden/minimized during the action and the user just opened it: flash the spot for 2 s."""
        for hwnd, last in list(self.last.items()):
            if not w.IsWindow(hwnd):
                del self.last[hwnd]
                continue
            visible = not w.IsIconic(hwnd) and not w.is_cloaked(hwnd) and not workspace.is_offscreen(hwnd)
            if last.was_hidden and visible:
                last.was_hidden = False
                wl, wt_, wr, wb = w.window_rect(hwnd)
                rel = last.rel or (0, 0, wr - wl, wb - wt_)
                rect = QRectF(wl + rel[0] - self.x(), wt_ + rel[1] - self.y(), rel[2] - rel[0], rel[3] - rel[1])
                self.flashes.append(Flash(rect, self.color_for(last.agent), time.monotonic() + 2.0))
                a = self.agents[last.agent]
                if a.hwnd == hwnd:  # agent still works here: show its cursor at the last spot
                    goal = rect.center()
                    a.start, a.goal, a.pos, a.t0 = goal, goal, goal, time.monotonic()
                    a.visible, a.seen, a.label = True, time.monotonic(), last.label
                self._ensure_shown()
            elif not visible:
                last.was_hidden = True

    def _tick(self):
        now = time.monotonic()
        move = max(self.cfg().overlay_move_ms, 1) / 1000
        alive = False
        for a in self.agents.values():
            if a.goal is None:
                continue
            k = min(1.0, (now - a.t0) / move)
            e = 1 - (1 - k) ** 3
            a.pos = QPointF(a.start.x() + (a.goal.x() - a.start.x()) * e,
                            a.start.y() + (a.goal.y() - a.start.y()) * e)
            if now - a.seen < 4.0:
                alive = True
            if a.visible and a.hwnd and int(now * 4) % 2 == 0 and not self._visible_at(
                    a.hwnd, int(a.goal.x() + self.x()), int(a.goal.y() + self.y())):
                a.visible = False
        self.flashes = [f for f in self.flashes if f.until > now]
        self.update()
        if not alive and not self.flashes:
            self.timer.stop()
            self.hide()

    def paintEvent(self, _):
        now = time.monotonic()
        hold = self.cfg().overlay_highlight_seconds
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for f in self.flashes:
            pulse = 0.55 + 0.45 * math.sin((f.until - now) * 9)
            self._frame(p, f.rect, f.color, pulse)
        for a in self.agents.values():
            if not a.visible or a.pos is None:
                continue
            age = now - a.seen
            fade = 1.0 if age < hold else max(0.0, 1 - (age - hold) / 2.4)
            if fade <= 0:
                continue
            if a.hwnd and w.IsWindow(a.hwnd):
                wl, wt_, wr, wb = w.window_rect(a.hwnd)
                breathe = 0.75 + 0.25 * math.sin(now * 3)
                self._glow(p, QRectF(wl - self.x(), wt_ - self.y(), wr - wl, wb - wt_), a.color, fade * breathe)
            if a.rect is not None and age < hold + 0.6:
                self._frame(p, a.rect, a.color, fade)
            self._cursor(p, a.pos, a.color, fade)
            self._label(p, a.pos, a.label, a.color, fade)
        p.end()

    @staticmethod
    def _frame(p: QPainter, r: QRectF, color: QColor, alpha: float):
        fill = QColor(color)
        fill.setAlphaF(0.10 * alpha)
        edge = QColor(color)
        edge.setAlphaF(0.95 * alpha)
        p.setPen(QPen(edge, 2))
        p.setBrush(QBrush(fill))
        p.drawRoundedRect(r.adjusted(-3, -3, 3, 3), 4, 4)

    @staticmethod
    def _glow(p: QPainter, r: QRectF, color: QColor, alpha: float):
        """Soft inner glow along the window edge, like Claude in Chrome's 'working' border."""
        p.setBrush(Qt.NoBrush)
        for i, a in enumerate((0.85, 0.35, 0.18, 0.08)):
            c = QColor(color)
            c.setAlphaF(a * alpha)
            p.setPen(QPen(c, 3 + i * 3))
            inset = 1.5 + i * 1.5
            p.drawRoundedRect(r.adjusted(inset, inset, -inset, -inset), 8, 8)

    @staticmethod
    def _cursor(p: QPainter, at: QPointF, color: QColor, alpha: float):
        x, y = at.x(), at.y()
        path = QPainterPath(QPointF(x, y))
        for dx, dy in ((0, 19), (4.6, 14.6), (8.2, 22.4), (11.4, 21), (7.9, 13.4), (14, 13.4)):
            path.lineTo(x + dx * 1.35, y + dy * 1.35)
        path.closeSubpath()
        body = QColor(color)
        body.setAlphaF(alpha)
        rim = QColor(255, 255, 255)
        rim.setAlphaF(alpha)
        p.setPen(QPen(rim, 1.6))
        p.setBrush(body)
        p.drawPath(path)

    def _label(self, p: QPainter, at: QPointF, text: str, color: QColor, alpha: float):
        fm = QFontMetrics(self.font_label)
        tw = fm.horizontalAdvance(text)
        box = QRectF(at.x() + 16, at.y() + 20, tw + 14, fm.height() + 6)
        bg = QColor(color)
        bg.setAlphaF(0.92 * alpha)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        fg = QColor(255, 255, 255)
        fg.setAlphaF(alpha)
        p.setPen(fg)
        p.setFont(self.font_label)
        p.drawText(box, Qt.AlignCenter, text)
