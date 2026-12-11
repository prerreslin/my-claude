"""Live view of an agent window, like watching the agent's tab in a browser extension.

The window stays where it is (usually hidden off-screen); the viewer only copies its picture ~8 times a second
and draws the agent's cursor and the element frame on top. Nothing is clicked or focused in the target.
"""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import capture, workspace
from . import win32 as w
from .overlay import Overlay
from .policy import PANEL_TITLE

FRAME_MS = 125


class Canvas(QWidget):
    def __init__(self, viewer: "Viewer"):
        super().__init__()
        self.viewer = viewer
        self.setMinimumSize(480, 300)
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def paintEvent(self, _):
        v = self.viewer
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#DCE1E5"))
        if v.image is None:
            p.setPen(QColor("#5E6B76"))
            p.setFont(QFont("Bahnschrift", 11))
            p.drawText(self.rect(), Qt.AlignCenter, v.empty_text)
            p.end()
            return
        fw, fh = v.image.width(), v.image.height()
        s = min(self.width() / fw, self.height() / fh)
        ox, oy = (self.width() - fw * s) / 2, (self.height() - fh * s) / 2
        p.drawImage(QRectF(ox, oy, fw * s, fh * s), v.image)
        last = v.overlay.last.get(v.hwnd)
        if last is None or v.pos is None:
            p.end()
            return
        color = v.overlay.color_for(last.agent)
        age = time.monotonic() - last.at
        fade = 1.0 if age < 6 else max(0.25, 1 - (age - 6) / 6)
        if last.rel and age < 4:
            l, t, r, b = last.rel
            Overlay._frame(p, QRectF(ox + l * s, oy + t * s, (r - l) * s, (b - t) * s), color, fade)
        at = QPointF(ox + v.pos.x() * s, oy + v.pos.y() * s)
        Overlay._cursor(p, at, color, fade)
        v.overlay._label(p, at, last.label, color, fade)
        p.end()


class Viewer(QWidget):
    def __init__(self, overlay: Overlay, hwnd: int, closed):
        super().__init__(None, Qt.Window)
        self.overlay, self.hwnd, self._closed = overlay, hwnd, closed
        self.image: QImage | None = None
        self.empty_text = "Жду кадр..."
        self.pos: QPointF | None = None
        self._from = self._to = None
        self._t0 = 0.0
        self._seen_at = 0.0
        self.setObjectName("panel")
        self.resize(900, 620)

        self.title = QLabel()
        self.title.setObjectName("status")
        self.title.setStyleSheet("font-size:13pt;")
        self.doing = QLabel()
        self.doing.setObjectName("muted")
        self.back = QPushButton("Вернуть окно на экран")
        self.back.setObjectName("primary")
        self.back.clicked.connect(self._unpark)
        head = QHBoxLayout()
        text = QVBoxLayout()
        text.addWidget(self.title)
        text.addWidget(self.doing)
        head.addLayout(text, 1)
        head.addWidget(self.back)
        self.canvas = Canvas(self)
        note = QLabel("Только просмотр: здесь ничего не нажимается, агенту это не мешает.")
        note.setObjectName("muted")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 10)
        lay.addLayout(head)
        lay.addWidget(self.canvas, 1)
        lay.addWidget(note)

        overlay.targeted.connect(self._on_target)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._frame)
        self.timer.start(FRAME_MS)
        self.anim = QTimer(self)
        self.anim.timeout.connect(self._step)
        self._on_target(hwnd)
        self._frame()

    def _on_target(self, hwnd: int):
        if hwnd != self.hwnd:
            return
        last = self.overlay.last.get(hwnd)
        if last is None or last.at == self._seen_at:
            return
        self._seen_at = last.at
        if last.rel:
            l, t, r, b = last.rel
            goal = QPointF((l + r) / 2, (t + b) / 2)
        else:
            wl, wt_, wr, wb = w.window_rect(hwnd)
            goal = QPointF((wr - wl) / 2, (wb - wt_) / 2)
        self._from = self.pos or QPointF(goal.x() - 60, goal.y() + 40)
        self._to, self._t0 = goal, time.monotonic()
        self.doing.setText(last.label)
        self.anim.start(16)

    def _step(self):
        move = max(self.overlay.cfg().overlay_move_ms, 1) / 1000
        k = min(1.0, (time.monotonic() - self._t0) / move)
        e = 1 - (1 - k) ** 3
        self.pos = QPointF(self._from.x() + (self._to.x() - self._from.x()) * e,
                           self._from.y() + (self._to.y() - self._from.y()) * e)
        self.canvas.update()
        if k >= 1:
            self.anim.stop()

    def _frame(self):
        if not w.IsWindow(self.hwnd):
            self.image, self.empty_text = None, "Окно закрыто."
            self.timer.stop()
            self.back.setEnabled(False)
            self.canvas.update()
            return
        title = w.window_text(self.hwnd) or "(без заголовка)"
        hidden = workspace.is_parked(self.hwnd)
        self.setWindowTitle(f"{PANEL_TITLE}: просмотр {title}")
        self.title.setText(title)
        self.back.setVisible(hidden)
        grabbed = capture.grab_raw(self.hwnd)
        if grabbed is None:
            self.image = None
            self.empty_text = "Окно свёрнуто, у него сейчас нет изображения." if w.IsIconic(self.hwnd) \
                else "Не удалось получить кадр."
        else:
            fw, fh, data = grabbed
            self.image = QImage(data, fw, fh, fw * 4, QImage.Format_RGB32).copy()
        if not self.doing.text():
            self.doing.setText("Агент ещё ничего не делал в этом окне." if hidden else "")
        self.canvas.update()

    def _unpark(self):
        workspace.unpark(self.hwnd, activate=True)
        self.back.setVisible(False)

    def closeEvent(self, event):
        self.timer.stop()
        self.anim.stop()
        self._closed(self.hwnd)
        super().closeEvent(event)
