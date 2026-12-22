"""GPU-instanced box renderer. Only repaints on camera/geometry changes."""

import moderngl as gl
import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QWidget

from .geometry import basis
from .moods import MOODS, resolve
from .preview_cache import Snapshot
from .renderer import Renderer, frame
from .view import collision_view, defaults, pack_preview, prepare, street_pitch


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
        self.show_collisions = False
        self.surroundings = True
        self.default = defaults("apartment").angles
        self.home_zoom = 1.0
        self.cut_y = 0.0
        self.evening = False
        self.refine = QTimer(self, singleShot=True, interval=150)
        self.refine.timeout.connect(self.update)
        self.start = None
        self.axes = Axes(self)
        self.home()

    @property
    def mood(self):
        return self._mood

    @mood.setter
    def mood(self, value):
        self._mood = resolve(value)
        self.update()

    @property
    def evening(self):
        return self.mood != MOODS[0]

    @evening.setter
    def evening(self, enabled):
        self.mood = MOODS[1] if enabled else MOODS[0]

    @property
    def night(self):
        return self.mood == MOODS[2]

    def home(self):
        self.yaw, self.pitch = self.default
        self.pan = np.zeros(2)
        self.axes.update()
        self.set_zoom(self.home_zoom)

    def set_zoom(self, z):
        self.zoom = min(6.0, max(0.25, z))
        self.zoom_changed.emit(round(self.zoom * 100))
        self.update()

    def street_level(self):
        if self.data is None:
            return
        self.home()
        self.yaw = 17.0
        self.pitch = street_pitch(self, self.width() / max(self.height(), 1))
        self.axes.update()
        self.set_zoom(1.04)

    def set_cut_y(self, value):
        self.cut_y = float(value)
        self.update()

    def set_scene(self, scene, kind="apartment"):
        previous = self.default
        if not isinstance(scene, Snapshot):
            prepare(self, scene, kind)
        else:
            prepared = scene.view
            config = defaults(kind)
            self.default, self.home_zoom = config.angles, config.zoom
            self.material_ids = prepared["material_ids"]
            self.material_seed = prepared["material_seed"]
            self.realism = prepared["realism"]
            self.signs = prepared["signs"]
            self.data = prepared["data"]
            if self.show_collisions:
                self.data, self.material_ids = pack_preview(
                    collision_view(scene.scene), bool(self.material_ids), self.signs
                )
            self.lamp_colors = prepared["lamp_colors"]
            self.center, self.extent = prepared["center"], prepared["extent"]
            self.lights, self.light_count = prepared["lights"], prepared["light_count"]
            self.guide, self.site = prepared["guide"], prepared["site"]
            self.dirty = True
            self.refine.start()
        if previous != self.default:
            self.home()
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
