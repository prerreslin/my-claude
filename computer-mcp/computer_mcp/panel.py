"""Control panel, tray icon, confirmations, overlay host and the hub every MCP server connects to.

Run: .venv\\Scripts\\pythonw.exe -m computer_mcp.panel   (servers start it automatically)
"""
import ctypes
import json
import os
import socket
import sys
import threading
import time
from ctypes import wintypes

os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"  # work in physical pixels, same as UI Automation

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtNetwork import QHostAddress, QTcpServer, QTcpSocket
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu,
                               QPushButton, QSystemTrayIcon, QVBoxLayout, QWidget)

from . import win32 as w
from . import workspace
from .config import ROOT, store
from .errors import ToolError
from .inputsim import parse_combo
from .overlay import Overlay, verb_ru
from .viewer import Viewer
from .policy import PANEL_TITLE

STATE_FILE = ROOT / ".runtime" / "state.json"
MOD_FLAGS = {"ctrl": w.MOD_CONTROL, "alt": w.MOD_ALT, "shift": w.MOD_SHIFT, "win": w.MOD_WIN}
VK_PAUSE, VK_CANCEL = 0x13, 0x03

STEEL, SURFACE, INK, MUTED, LINE = "#DCE1E5", "#EEF1F3", "#1F2A33", "#5E6B76", "#C3CBD2"
SIGNAL, SIGNAL_DIM, GUARD = "#C8261D", "#9C6A66", "#F2C230"
STATUS = {"idle": ("Ждёт команд", "#3E8E2F"), "working": ("Работает", "#2F5BD3"),
          "paused": ("Пауза", "#B26A00"), "stopped": ("Остановлен", SIGNAL)}
TOOL_RU = {"list_windows": "окна", "get_state": "смотрит окно", "find": "ищет", "read_text": "читает текст",
           "screenshot": "снимок", "click": "клик", "double_click": "открывает", "right_click": "меню",
           "click_at": "клик", "drag": "рисует",
           "type": "вводит текст", "key": "клавиша", "open_app": "запускает", "hide_window": "прячет окно",
           "show_window": "показывает окно"}


class Hotkey(QObject):
    pressed = Signal()

    def __init__(self, combo: str):
        super().__init__()
        self.combo = combo
        self.ok = False
        self.error = ""
        self._tid = 0
        self._ready = threading.Event()
        threading.Thread(target=self._run, name="hotkey", daemon=True).start()
        self._ready.wait(2)

    def _run(self):
        self._tid = w.GetCurrentThreadId()
        try:
            mods, _, vk = parse_combo(self.combo)
        except ToolError as e:
            self.error = str(e)
            self._ready.set()
            return
        flags = w.MOD_NOREPEAT
        for m in mods:
            flags |= MOD_FLAGS[m]
        variants = [vk] + ([VK_CANCEL] if vk == VK_PAUSE and "ctrl" in mods else [])  # Ctrl+Pause is VK_CANCEL
        for i, v in enumerate(variants, start=1):
            if w.RegisterHotKey(None, i, flags, v):
                self.ok = True
        if not self.ok:
            self.error = f"{self.combo} занята другой программой"
        self._ready.set()
        msg = wintypes.MSG()
        while w.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == w.WM_HOTKEY:
                self.pressed.emit()
        for i in range(1, len(variants) + 1):
            w.UnregisterHotKey(None, i)

    def close(self):
        if self._tid:
            w.PostThreadMessageW(self._tid, w.WM_QUIT, 0, 0)


class Hub(QObject):
    changed = Signal()
    feed = Signal(dict)
    target = Signal(dict)
    confirm = Signal(object, dict)
    present = Signal()

    def __init__(self, port: int):
        super().__init__()
        self.server = QTcpServer(self)
        if not self.server.listen(QHostAddress.LocalHost, port):
            raise OSError(f"port {port} busy: {self.server.errorString()}")
        self.server.newConnection.connect(self._accept)
        self.clients: dict[QTcpSocket, bytes] = {}
        self.active: dict[tuple[int, int], dict] = {}
        self.last_target: dict[int, float] = {}
        self.state, self.epoch = self._load()

    def _load(self) -> tuple[str, int]:
        try:
            data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            return data.get("state", "running"), int(data.get("epoch", 0))
        except (OSError, ValueError):
            return "running", 0

    def set_state(self, state: str):
        if state == "stopped":
            self.epoch += 1
            self.active.clear()
        if state == self.state and state != "stopped":
            return
        self.state = state
        STATE_FILE.parent.mkdir(exist_ok=True)
        STATE_FILE.write_text(json.dumps({"state": state, "epoch": self.epoch}), encoding="utf-8")
        for sock in list(self.clients):
            self._send_state(sock)
        self.feed.emit({"kind": "state", "state": state})
        self.changed.emit()

    def status(self) -> str:
        if self.state != "running":
            return self.state
        return "working" if self.active else "idle"

    def reply(self, sock: QTcpSocket, msg: dict):
        if sock in self.clients:
            sock.write((json.dumps(msg) + "\n").encode())
            sock.flush()

    def _send_state(self, sock: QTcpSocket):
        self.reply(sock, {"type": "state", "state": self.state, "epoch": self.epoch})

    def _accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            self.clients[sock] = b""
            sock.readyRead.connect(lambda s=sock: self._read(s))
            sock.disconnected.connect(lambda s=sock: self._gone(s))
            self._send_state(sock)
        self.changed.emit()

    def _gone(self, sock: QTcpSocket):
        self.clients.pop(sock, None)
        for k in [k for k in self.active if k[0] == id(sock)]:
            del self.active[k]
        sock.deleteLater()
        self.changed.emit()

    def _read(self, sock: QTcpSocket):
        buf = self.clients.get(sock, b"") + bytes(sock.readAll().data())
        *lines, rest = buf.split(b"\n")
        self.clients[sock] = rest
        for raw in lines:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            kind = msg.get("type")
            if kind == "activity":
                self._activity(id(sock), msg)
            elif kind == "target":
                self.last_target[int(msg.get("hwnd", 0))] = time.monotonic()
                self.target.emit(msg)
            elif kind == "confirm":
                self.confirm.emit(sock, msg)
            elif kind == "present":
                self.present.emit()
        self.changed.emit()

    def _activity(self, key: int, msg: dict):
        call = (key, int(msg.get("id", 0)))
        if msg.get("phase") == "start":
            self.active[call] = msg
            return
        start = self.active.pop(call, {})
        self.feed.emit({"kind": "call", "agent": msg.get("agent", ""), "tool": msg.get("tool", ""),
                        "summary": start.get("summary", msg.get("tool", "")), "ok": msg.get("ok"),
                        "method": msg.get("method", ""), "result": msg.get("result", "")})


class StopButton(QWidget):
    """Emergency stop: red mushroom on a yellow guard ring."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(176, 176)
        self.setCursor(Qt.PointingHandCursor)
        self.armed = True
        self.hover = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Стоп")

    def set_armed(self, armed: bool):
        self.armed = armed
        self.setCursor(Qt.PointingHandCursor if armed else Qt.ArrowCursor)
        self.update()

    def enterEvent(self, _):
        self.hover = True
        self.update()

    def leaveEvent(self, _):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if self.armed and self.rect().contains(e.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, e):
        if self.armed and e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.clicked.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QRectF(self.rect()).center()
        p.setPen(QPen(QColor(INK), 2))
        p.setBrush(QColor(GUARD))
        p.drawEllipse(c, 84, 84)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#00000022"))
        p.drawEllipse(QPointF(c.x(), c.y() + 4), 62, 62)
        red = QColor(SIGNAL if self.armed else SIGNAL_DIM)
        if self.armed and self.hover:
            red = red.lighter(112)
        p.setBrush(red)
        p.setPen(QPen(red.darker(130), 3))
        p.drawEllipse(c, 62, 62)
        if self.hasFocus():
            p.setPen(QPen(QColor(INK), 2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 88, 88)
        f = QFont("Bahnschrift", 19)
        f.setWeight(QFont.Bold)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QRectF(c.x() - 60, c.y() - 20, 120, 40), Qt.AlignCenter, "Стоп" if self.armed else "Стоп нажат")


class ConfirmCard(QWidget):
    """Asks the user before an action listed in confirm_actions. Shown without taking focus."""

    def __init__(self, hub: Hub, sock: QTcpSocket, msg: dict, color: QColor):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_StyledBackground)
        self.hub, self.sock, self.msg = hub, sock, msg
        self.deadline = time.monotonic() + 58
        self.setObjectName("confirm")
        self.setStyleSheet(f"""
            QWidget#confirm {{ background:{SURFACE}; border:2px solid {INK}; }}
            QLabel {{ color:{INK}; font-family:'Bahnschrift'; font-size:11pt; }}
            QLabel#who {{ color:{color.name()}; font-weight:600; }}
            QPushButton {{ font-family:'Bahnschrift'; font-size:11pt; padding:7px 16px; border:1px solid {INK};
                           background:{STEEL}; color:{INK}; }}
            QPushButton#allow {{ background:{INK}; color:white; }}""")
        who = QLabel(f"{msg.get('agent', 'агент')} просит разрешения")
        who.setObjectName("who")
        what = QLabel(msg.get("summary") or msg.get("tool", ""))
        what.setWordWrap(True)
        self.left = QLabel()
        allow, deny = QPushButton("Разрешить"), QPushButton("Отклонить")
        allow.setObjectName("allow")
        allow.clicked.connect(lambda: self._answer(True))
        deny.clicked.connect(lambda: self._answer(False))
        row = QHBoxLayout()
        row.addWidget(self.left, 1)
        row.addWidget(deny)
        row.addWidget(allow)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.addWidget(who)
        lay.addWidget(what)
        lay.addLayout(row)
        self.setFixedWidth(380)
        self.adjustSize()
        geo = QApplication.primaryScreen().availableGeometry()
        self.move(geo.right() - self.width() - 16, geo.bottom() - self.height() - 16)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(250)
        self._tick()

    def _tick(self):
        left = int(self.deadline - time.monotonic())
        if left <= 0 or self.hub.state == "stopped":
            self._answer(False)
            return
        self.left.setText(f"{left} с, потом отказ")

    def _answer(self, allow: bool):
        self.timer.stop()
        self.hub.reply(self.sock, {"type": "confirm_result", "id": self.msg.get("id"), "allow": allow})
        self.close()


def tray_icon(state: str) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(INK), 4))
    p.setBrush(QColor(GUARD))
    p.drawEllipse(QPointF(32, 32), 28, 28)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(STATUS[state][1]))
    p.drawEllipse(QPointF(32, 32), 17, 17)
    p.end()
    return QIcon(pm)


class Panel(QWidget):
    def __init__(self, hub: Hub, hotkey: Hotkey, overlay: Overlay):
        super().__init__()
        self.hub, self.overlay = hub, overlay
        self.setWindowTitle(PANEL_TITLE)
        self.setObjectName("panel")
        self.setMinimumWidth(400)
        self.resize(420, 720)

        self.status_dot = QLabel()
        self.status_dot.setFixedSize(14, 14)
        self.status = QLabel()
        self.status.setObjectName("status")
        self.count = QLabel()
        self.count.setObjectName("muted")
        head = QHBoxLayout()
        head.setSpacing(10)
        head.addWidget(self.status_dot)
        head.addWidget(self.status, 1)
        head.addWidget(self.count)

        self.stop = StopButton()
        self.stop.clicked.connect(lambda: hub.set_state("stopped"))
        hint = QLabel(f"или {hotkey.combo.replace('ctrl', 'Ctrl').replace('alt', 'Alt').replace('pause', 'Pause')}"
                      if hotkey.ok else f"Горячая клавиша не работает: {hotkey.error}")
        hint.setObjectName("muted" if hotkey.ok else "warn")
        hint.setAlignment(Qt.AlignCenter)
        self.pause = QPushButton()
        self.pause.setObjectName("primary")
        self.pause.clicked.connect(self._toggle_pause)

        self.agents = QListWidget()
        self.agents.setObjectName("agents")
        self.agents.setFocusPolicy(Qt.NoFocus)
        self.agents.setFixedHeight(84)
        self.hidden_title = QLabel()
        self.hidden_title.setObjectName("section")
        self.hidden = QListWidget()
        self.hidden.setObjectName("hidden")
        self.hidden.setFixedHeight(96)
        self.show_all = QPushButton("Показать все")
        self.show_all.clicked.connect(self._show_all)
        hidden_head = QHBoxLayout()
        hidden_head.addWidget(self.hidden_title, 1)
        hidden_head.addWidget(self.show_all)
        self.watch_btn = QPushButton("Смотреть")
        self.watch_btn.clicked.connect(lambda: self._selected_hidden(self._watch))
        self.back_btn = QPushButton("Вернуть на экран")
        self.back_btn.clicked.connect(lambda: self._selected_hidden(self._unpark))
        hidden_actions = QHBoxLayout()
        hidden_actions.addWidget(self.watch_btn, 1)
        hidden_actions.addWidget(self.back_btn, 1)
        self.viewers: dict[int, Viewer] = {}

        self.feed = QListWidget()
        self.feed.setObjectName("feed")
        self.feed.setWordWrap(True)
        self.feed.setFocusPolicy(Qt.NoFocus)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(8)
        lay.addLayout(head)
        lay.addSpacing(6)
        lay.addWidget(self.stop, 0, Qt.AlignHCenter)
        lay.addWidget(hint)
        lay.addWidget(self.pause)
        lay.addSpacing(8)
        lay.addWidget(self._section("Агенты"))
        lay.addWidget(self.agents)
        lay.addLayout(hidden_head)
        lay.addWidget(self.hidden)
        lay.addLayout(hidden_actions)
        lay.addWidget(self._section("Что происходило"))
        lay.addWidget(self.feed, 1)

        hub.changed.connect(self.refresh)
        hub.feed.connect(self._add_feed)
        hub.target.connect(overlay.on_target)
        hub.confirm.connect(self._confirm)
        hub.present.connect(self._present)
        hotkey.pressed.connect(self._hotkey)
        self.hidden.itemActivated.connect(lambda it: self._watch(it.data(Qt.UserRole)))
        self.agents.itemDoubleClicked.connect(lambda it: self._watch_agent(it.data(Qt.UserRole)))

        self.tray = QSystemTrayIcon(tray_icon("idle"), self)
        menu = QMenu()
        self.act_stop = QAction("Стоп", self, triggered=lambda: hub.set_state("stopped"))
        self.act_pause = QAction("Пауза", self, triggered=self._toggle_pause)
        menu.addAction(self.act_stop)
        menu.addAction(self.act_pause)
        menu.addSeparator()
        menu.addAction(QAction("Смотреть, что делает агент", self, triggered=self._watch_latest))
        menu.addAction(QAction("Открыть панель", self, triggered=self._present))
        menu.addAction(QAction("Вернуть все скрытые окна", self, triggered=self._show_all))
        menu.addSeparator()
        menu.addAction(QAction("Выйти", self, triggered=self._quit))
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self._present() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        self._last_status = ""
        self._hidden_sig = None
        self.refresh()

    @staticmethod
    def _section(text: str) -> QLabel:
        lab = QLabel(text)
        lab.setObjectName("section")
        return lab

    def _present(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _hotkey(self):
        if self.hub.state != "stopped":
            self.hub.set_state("stopped")
        self.tray.showMessage("computer-mcp", "Агент остановлен. Продолжить можно в панели.",
                              tray_icon("stopped"), 3000)

    def _toggle_pause(self):
        self.hub.set_state("running" if self.hub.state in ("paused", "stopped") else "paused")

    def _confirm(self, sock, msg: dict):
        card = ConfirmCard(self.hub, sock, msg, self.overlay.color_for(msg.get("agent") or "agent"))
        card.show()

    def _unpark(self, hwnd: int):
        workspace.unpark(hwnd, activate=True)
        self._refresh_hidden()

    def _selected_hidden(self, action):
        item = self.hidden.currentItem() or (self.hidden.item(0) if self.hidden.count() == 1 else None)
        if item is not None and item.data(Qt.UserRole):
            action(item.data(Qt.UserRole))

    def _watch(self, hwnd: int):
        if not hwnd or not w.IsWindow(hwnd):
            return
        viewer = self.viewers.get(hwnd)
        if viewer is None:
            viewer = Viewer(self.overlay, hwnd, lambda h: self.viewers.pop(h, None))
            viewer.setStyleSheet(QSS)
            self.viewers[hwnd] = viewer
        viewer.show()
        viewer.raise_()
        viewer.activateWindow()

    def _watch_agent(self, name: str | None):
        if not name:
            return
        mine = [(last.at, h) for h, last in self.overlay.last.items() if last.agent == name and w.IsWindow(h)]
        if mine:
            self._watch(max(mine)[1])

    def _watch_latest(self):
        recent = [(last.at, h) for h, last in self.overlay.last.items() if w.IsWindow(h)]
        if recent:
            self._watch(max(recent)[1])
        else:
            self.tray.showMessage("computer-mcp", "Агент пока ни в одном окне не работал.", tray_icon("idle"), 2500)

    def _show_all(self):
        for h in list(workspace.parked()):
            workspace.unpark(h)
        self._refresh_hidden()

    def _quit(self):
        workspace.unpark_all()
        QApplication.quit()

    def _add_feed(self, ev: dict):
        ts = time.strftime("%H:%M")
        if ev["kind"] == "state":
            text, color = f"{ts}   {STATUS.get(ev['state'], (ev['state'], INK))[0]}", INK
            if ev["state"] == "running":
                text = f"{ts}   Продолжает работу"
        else:
            what = TOOL_RU.get(ev["tool"], ev["tool"])
            detail = ev["summary"].split(" ", 1)[1] if " " in ev["summary"] else ""
            text = f"{ts}   {ev['agent']}   {what} {detail}".rstrip()
            if ev.get("method"):
                text += f"   ({ev['method']})"
            if not ev.get("ok"):
                text += f"\n        {ev.get('result', '')[:140]}"
            color = INK if ev.get("ok") else SIGNAL
        item = QListWidgetItem(text)
        item.setForeground(QColor(color))
        self.feed.insertItem(0, item)
        while self.feed.count() > 400:
            self.feed.takeItem(self.feed.count() - 1)

    def _refresh_agents(self):
        self.agents.clear()
        now = time.monotonic()
        busy = {}
        for msg in self.hub.active.values():
            busy[msg.get("agent", "")] = msg
            self.overlay.color_for(msg.get("agent", ""))
            self.overlay.agents[msg.get("agent", "")].busy_at = now
        rows = 0
        for name, a in self.overlay.agents.items():
            if now - max(a.seen, a.busy_at) > 600 and name not in busy:
                continue
            doing = busy.get(name)
            text = TOOL_RU.get(doing["tool"], doing["tool"]) if doing else "свободен"
            if doing and " " in doing.get("summary", ""):
                text += " " + doing["summary"].split(" ", 1)[1]
            pm = QPixmap(12, 12)
            pm.fill(a.color)
            item = QListWidgetItem(QIcon(pm), f"{name}    {text}")
            item.setData(Qt.UserRole, name)
            item.setToolTip("Двойной щелчок: смотреть, что делает агент")
            self.agents.addItem(item)
            rows += 1
        if not rows:
            self.agents.addItem(QListWidgetItem("Пока никого. Агент появится при первом вызове."))
        n = len(self.hub.clients)
        self.count.setText({0: "нет подключений", 1: "1 подключение"}.get(n, f"{n} подключения" if n < 5 else f"{n} подключений"))

    def _refresh_hidden(self):
        items = workspace.parked()
        sig = tuple(sorted((h, w.window_text(h)) for h in items))
        if sig == self._hidden_sig:
            return
        self._hidden_sig = sig
        self.hidden.clear()
        self.hidden_title.setText(f"Скрытые окна агента: {len(items)}" if items else "Скрытых окон нет")
        self.show_all.setEnabled(bool(items))
        self.watch_btn.setEnabled(bool(items))
        self.back_btn.setEnabled(bool(items))
        for h, title in sig:
            it = QListWidgetItem(f"{title or '(без заголовка)'}")
            it.setToolTip("Двойной щелчок: смотреть, что там делает агент")
            it.setData(Qt.UserRole, h)
            self.hidden.addItem(it)

    def refresh(self):
        st = self.hub.status()
        word, color = STATUS[st]
        self.status.setText(word)
        self.status_dot.setStyleSheet(f"background:{color}; border-radius:7px;")
        self.stop.set_armed(self.hub.state != "stopped")
        paused_or_stopped = self.hub.state in ("paused", "stopped")
        self.pause.setText("Продолжить" if paused_or_stopped else "Пауза")
        self.pause.setProperty("resume", paused_or_stopped)
        self.pause.style().unpolish(self.pause)
        self.pause.style().polish(self.pause)
        self.act_pause.setText(self.pause.text())
        self.act_stop.setEnabled(self.hub.state != "stopped")
        if st != self._last_status:
            self._last_status = st
            self.tray.setIcon(tray_icon(st))
            self.tray.setToolTip(f"computer-mcp: {word}")
        self._refresh_agents()
        self._refresh_hidden()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage("computer-mcp", "Панель свёрнута в трей. Стоп: Ctrl+Alt+Pause.",
                              tray_icon(self.hub.status()), 2500)


def watch_parked(hub: Hub):
    """User activated a hidden window (Alt+Tab, taskbar): bring it back on screen."""
    fg = w.GetForegroundWindow()
    if not fg or not workspace.is_offscreen(fg):
        return
    parked = workspace.parked()
    if fg in parked and not parked[fg].get("taskbar_hidden") and time.monotonic() - hub.last_target.get(fg, 0) > 1.5:
        workspace.unpark(fg, activate=True)


QSS = f"""
QWidget#panel {{ background:{STEEL}; }}
QWidget {{ color:{INK}; font-family:'Bahnschrift'; font-size:10.5pt; }}
QLabel#status {{ font-size:17pt; font-weight:600; }}
QLabel#muted {{ color:{MUTED}; }}
QLabel#warn {{ color:{SIGNAL}; }}
QLabel#section {{ color:{MUTED}; font-size:10pt; padding-top:6px; }}
QPushButton {{ background:{SURFACE}; border:1px solid {LINE}; border-radius:3px; padding:6px 12px; }}
QPushButton:hover {{ border-color:{INK}; }}
QPushButton:focus {{ border:2px solid {INK}; }}
QPushButton:disabled {{ color:{MUTED}; }}
QPushButton#primary {{ font-size:12pt; padding:10px; border:2px solid {INK}; background:{SURFACE}; }}
QPushButton#primary[resume="true"] {{ background:{INK}; color:white; }}
QListWidget {{ background:{SURFACE}; border:1px solid {LINE}; border-radius:3px; padding:4px; }}
QListWidget#feed {{ font-family:'Bahnschrift SemiCondensed'; font-size:10pt; }}
QListWidget::item {{ padding:3px 2px; }}
QListWidget::item:selected {{ background:{STEEL}; color:{INK}; }}
QMenu {{ background:{SURFACE}; border:1px solid {INK}; }}
QMenu::item {{ padding:6px 22px; }}
QMenu::item:selected {{ background:{STEEL}; }}
"""


def main():
    w.SetProcessDpiAwarenessContext(w.DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
    cfg = store.get()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    icon = ROOT / "assets" / "computer-mcp.ico"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    try:
        hub = Hub(cfg.port)
    except OSError:
        # Already running (started by a server or by the desktop shortcut): bring that panel forward.
        try:
            with socket.create_connection(("127.0.0.1", cfg.port), timeout=2) as s:
                s.sendall(b'{"type": "present"}\n')
        except OSError:
            pass
        return 0
    hotkey = Hotkey(cfg.hotkey)
    app.setStyleSheet(QSS)
    overlay = Overlay(store.get)
    panel = Panel(hub, hotkey, overlay)
    panel.setAttribute(Qt.WA_ShowWithoutActivating)
    panel.show()
    tick = QTimer()
    tick.timeout.connect(panel.refresh)
    tick.start(1000)
    guard = workspace.ParkGuard()
    parked = QTimer()
    parked.timeout.connect(lambda: watch_parked(hub))
    parked.start(300)
    code = app.exec()
    hotkey.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
