"""GPU-instanced box renderer. Only repaints on camera/geometry changes."""

import moderngl as gl
import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from .geometry import basis, frame_guide, part_bounds
from .renderer import Renderer, frame, pack


class Axes(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(84, 84)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont("Segoe UI", 8, 600))
        start = QPointF(42, 42)
        axes = basis(self.parent().yaw, self.parent().pitch)
        for i in np.argsort(-axes[2]):
            color = QColor(("#FF7D78", "#7BDEAC", "#7CAEFA")[i])
            end = start + QPointF(axes[0, i] * 29, -axes[1, i] * 29)
            p.setPen(QPen(color, 2))
            p.drawLine(start, end)
            p.setBrush(color)
            p.drawEllipse(end, 8, 8)
            p.setPen(QColor("#12202D"))
            p.drawText(
                int(end.x()) - 9, int(end.y()) - 9, 18, 18, Qt.AlignCenter, "XYZ"[i]
            )
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#CBD5E0"))
        p.drawEllipse(start, 3, 3)


class Viewport(QOpenGLWidget):
    zoom_changed = Signal(int)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        fmt = QSurfaceFormat()
        fmt.setDepthBufferSize(24)
        fmt.setSamples(0)
        fmt.setVersion(3, 3)
        fmt.setProfile(QSurfaceFormat.CoreProfile)
        self.setFormat(fmt)
        self.setCursor(Qt.OpenHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.ctx = None
        self.data = None
        self.grid = False
        self.surroundings = True
        self.default = (27, 7)
        self.evening = False
        self.refine = QTimer(self, singleShot=True, interval=150)
        self.refine.timeout.connect(self.update)
        self.start = None
        self.axes = Axes(self)
        self.home()

    def home(self):
        self.yaw, self.pitch = self.default
        self.pan = np.zeros(2)
        self.axes.update()
        self.set_zoom(1.075 if getattr(self, "site", (0, 0, 0))[2] >= 4 else 1.0)

    def set_zoom(self, z):
        self.zoom = min(6.0, max(0.25, z))
        self.zoom_changed.emit(round(self.zoom * 100))
        self.update()

    def street_level(self):
        if self.data is None:
            return
        self.home()
        self.yaw = 17.0
        # Derive pitch from the orbit distance so the lens sits at 6 studs above grade.
        result = frame(
            self.center,
            self.extent,
            self.yaw,
            0,
            self.width() / max(self.height(), 1),
            1,
            self.pan,
            self.guide,
        )
        distance = np.linalg.norm(result[2] - self.center)
        self.pitch = float(
            np.degrees(np.arcsin(np.clip((6 - self.center[1]) / distance, -0.95, 0.95)))
        )
        self.axes.update()
        self.set_zoom(1.04)

    def set_scene(self, scene, kind="apartment"):
        self.data = pack(scene.parts)
        lamps = [
            (*p.position, 15 if p.name == "Diffuser" else 8)
            for p in scene.parts
            if p.name in ("Diffuser", "Lamp", "Canopy light") and p.material == "Neon"
        ]
        self.lights = np.zeros((32, 4), dtype="f4")
        self.light_count = min(len(lamps), 32)
        if lamps:
            self.lights[: self.light_count] = lamps[:32]
        lo, hi = part_bounds(scene.parts)
        low, high = lo.min(axis=0), hi.max(axis=0)
        self.center = (high + low) * 0.5
        self.extent = high - low
        floor = scene.parts[0]
        self.site = (
            floor.size[0] / 2,
            floor.size[2] / 2 + floor.position[2],
            {"apartment": 1, "city": 2, "park": 3, "azura": 4, "drive": 5}.get(kind, 0),
        )
        default = {
            "apartment": (27, 7),
            "city": (32, 23),
            "park": (30, 21),
            "azura": (19, -5),
            "drive": (14, 4),
        }.get(kind, (34, 23))
        self.guide = frame_guide(lo, hi, self.center, default)
        if self.default != default:
            self.default = default
            self.home()
        self.dirty = True
        self.update()

    def initializeGL(self):
        try:
            self.ctx = gl.create_context(require=330)
            self.renderer = Renderer(self.ctx)
            self.dirty = True
        except Exception as e:  # noqa: BLE001 - report driver errors on the native UI.
            self.ctx = None
            self.failed.emit(str(e))

    def paintGL(self):
        if self.ctx is None or self.data is None:
            return
        target = self.ctx.detect_framebuffer(self.defaultFramebufferObject())
        w = round(self.width() * self.devicePixelRatioF())
        h = round(self.height() * self.devicePixelRatioF())
        if w and h:
            self.renderer.draw(self, target, w, h, self.refine.isActive())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.axes.move(12, self.height() - 97)

    def mousePressEvent(self, e):
        self.start = e.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.start is None:
            return
        delta = e.position() - self.start
        self.start = e.position()
        self.refine.start()
        if (
            e.buttons() & (Qt.RightButton | Qt.MiddleButton)
            or e.modifiers() & Qt.ShiftModifier
        ):
            self.pan += [delta.x() * 2 / self.width(), -delta.y() * 2 / self.height()]
        else:
            self.yaw -= delta.x() * 0.38
            # Keep the camera out of the pavement even on shallow scenes.
            result = frame(
                self.center,
                self.extent,
                self.yaw,
                0,
                self.width() / max(self.height(), 1),
                1,
                self.pan,
                self.guide,
            )
            distance = np.linalg.norm(result[2] - self.center)
            low = float(
                np.degrees(
                    np.arcsin(np.clip((2 - self.center[1]) / distance, -0.95, 0))
                )
            )
            self.pitch = max(low, min(88, self.pitch + delta.y() * 0.32))
            self.axes.update()
        self.update()

    def mouseReleaseEvent(self, e):
        self.start = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.home()

    def wheelEvent(self, e):
        self.refine.start()
        self.set_zoom(self.zoom * 1.12 ** (e.angleDelta().y() / 120))
