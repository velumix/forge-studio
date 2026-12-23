"""GPU-instanced box renderer with Orbit and R15 First-Person Walkthrough modes."""

from time import monotonic

import moderngl as gl
import numpy as np
from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QSurfaceFormat
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtWidgets import QLabel, QWidget

from .geometry import basis, part_bounds
from .moods import MOODS, resolve
from .preview_cache import Snapshot
from .renderer import Renderer, frame, frame_first_person
from .view import (
    compose_preview_parts,
    defaults,
    pack_preview,
    prepare,
    street_pitch,
)
from .walk import WalkController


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
        view = self.parent()
        if view.walk_mode:
            axes = basis(view.walker.yaw, -view.walker.pitch)
        else:
            axes = basis(view.yaw, view.pitch)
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
    walk_mode_changed = Signal(bool)
    part_picked = Signal(object, tuple, object)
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
        self.show_qa = False
        self.qa_parts = ()
        self.surroundings = True
        self.default = defaults("apartment").angles
        self.home_zoom = 1.0
        self.cut_y = 0.0
        self.evening = False
        self.walk_mode = False
        self.walker = WalkController()
        self._pick_parts = ()
        self._pick_lo = None
        self._pick_hi = None
        self._last_hit = None
        self._keys = set()
        self._walk_tick = 0.0
        self._walk_timer = QTimer(self, interval=16)
        self._walk_timer.timeout.connect(self._step_walk)
        self.refine = QTimer(self, singleShot=True, interval=150)
        self.refine.timeout.connect(self.update)
        self.start = None
        self.axes = Axes(self)
        self.hud = QLabel(self)
        self.hud.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hud.setStyleSheet(
            "background:rgba(18, 22, 29, 215); color:#f1f4f9; "
            "border:1px solid #424d5e; border-radius:8px; "
            "padding:6px 12px; font:12px 'Segoe UI'; font-weight:600;"
        )
        self.hud.hide()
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

    def _update_hud(self):
        if not self.walk_mode:
            self.hud.hide()
            return
        mode = "FREE FLY" if self.walker.noclip else "R15 WALK"
        self.hud.setText(
            f"{mode}  ·  {self.walker.floor_label}  ·  "
            "WASD Move  ·  Drag Look  ·  Space Jump  ·  Shift Sprint  ·  N Fly  ·  R Reset  ·  Esc Exit"
        )
        self.hud.adjustSize()
        self.hud.move(max(12, (self.width() - self.hud.width()) // 2), 14)
        self.hud.show()

    def set_walk_mode(self, enabled):
        enabled = bool(enabled)
        if enabled == self.walk_mode:
            return
        self.walk_mode = enabled
        self._keys.clear()
        if enabled:
            self._walk_tick = monotonic()
            self._walk_timer.start()
            self.setFocus()
            self._update_hud()
        else:
            self._walk_timer.stop()
            self.hud.hide()
        self.axes.update()
        self.walk_mode_changed.emit(enabled)
        self.update()

    def _step_walk(self):
        if not self.walk_mode:
            return
        now = monotonic()
        dt = now - self._walk_tick
        self._walk_tick = now
        forward = float(
            (Qt.Key_W in self._keys or Qt.Key_Up in self._keys)
            - (Qt.Key_S in self._keys or Qt.Key_Down in self._keys)
        )
        strafe = float(
            (Qt.Key_D in self._keys or Qt.Key_Right in self._keys)
            - (Qt.Key_A in self._keys or Qt.Key_Left in self._keys)
        )
        vertical = float(
            (Qt.Key_Space in self._keys or Qt.Key_E in self._keys)
            - (
                Qt.Key_C in self._keys
                or Qt.Key_Control in self._keys
                or Qt.Key_Q in self._keys
            )
        )
        sprint = Qt.Key_Shift in self._keys
        moved = self.walker.step(
            dt,
            forward=forward,
            strafe=strafe,
            vertical=vertical,
            sprint=sprint,
        )
        if moved:
            self._update_hud()
            self.refine.start()
            self.update()

    def set_qa_markers(self, parts):
        self.qa_parts = tuple(parts)

    def home(self):
        if self.walk_mode:
            self.walker.reset()
            self._update_hud()
            self.axes.update()
            self.update()
            return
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
        if self.walk_mode:
            self.set_walk_mode(False)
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
        raw_scene = scene.scene if isinstance(scene, Snapshot) else scene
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
            extra_qa = self.qa_parts if self.show_qa else ()
            if self.show_collisions or extra_qa:
                parts = compose_preview_parts(
                    scene.scene,
                    show_collisions=self.show_collisions,
                    qa_parts=extra_qa,
                )
                self.data, self.material_ids = pack_preview(
                    parts, bool(self.material_ids), self.signs
                )
            self.lamp_colors = prepared["lamp_colors"]
            self.center, self.extent = prepared["center"], prepared["extent"]
            self.lights, self.light_count = prepared["lights"], prepared["light_count"]
            self.guide, self.site = prepared["guide"], prepared["site"]
            self.dirty = True
            self.refine.start()
        self.walker.load_scene(raw_scene, reset=not self.walk_mode)
        self._pick_parts = tuple(
            p for p in getattr(raw_scene, "parts", ()) if p.transparency < 0.99
        )
        if self._pick_parts:
            self._pick_lo, self._pick_hi = part_bounds(self._pick_parts)
        else:
            self._pick_lo = self._pick_hi = None
        self._last_hit = None
        if self.walk_mode:
            self._update_hud()
        if previous != self.default and not self.walk_mode:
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
        if self.walk_mode:
            self._update_hud()

    def keyPressEvent(self, e):
        if not self.walk_mode:
            super().keyPressEvent(e)
            return
        key = e.key()
        if key in (Qt.Key_Escape, Qt.Key_V):
            self.set_walk_mode(False)
            return
        if key == Qt.Key_N and not e.isAutoRepeat():
            self.walker.toggle_noclip()
            self._update_hud()
            return
        if key == Qt.Key_R and not e.isAutoRepeat():
            self.walker.reset()
            self._update_hud()
            self.axes.update()
            self.update()
            return
        if key == Qt.Key_Space and not e.isAutoRepeat():
            self.walker.jump()
        self._keys.add(key)
        e.accept()

    def keyReleaseEvent(self, e):
        if self.walk_mode:
            self._keys.discard(e.key())
            e.accept()
            return
        super().keyReleaseEvent(e)

    def focusOutEvent(self, e):
        self._keys.clear()
        super().focusOutEvent(e)

    def _pick_at(self, pos, *, measure=False):
        """Vectorized ray-AABB pick under the cursor (< 0.5ms even on 6k-part landmarks)."""
        if not self._pick_parts or self._pick_lo is None or self.data is None:
            return
        w, h = max(1, self.width()), max(1, self.height())
        nx = (2.0 * pos.x() / w) - 1.0
        ny = 1.0 - (2.0 * pos.y() / h)
        if self.walk_mode:
            _, rot, eye, _, slope, _, offset = frame_first_person(
                self.walker.eye, self.extent, self.walker.yaw, self.walker.pitch, w / h
            )
        else:
            _, rot, eye, _, slope, _, offset = frame(
                self.center,
                self.extent,
                self.yaw,
                self.pitch,
                w / h,
                self.zoom,
                self.pan,
                self.guide,
            )
        # Unproject NDC into a unit world-space ray.
        ray_cam = np.array(
            [(nx - offset[0]) * slope[0], (ny - offset[1]) * slope[1], -1.0],
            dtype="f8",
        )
        ray_dir = rot.T @ ray_cam
        ray_dir /= max(1e-12, float(np.linalg.norm(ray_dir)))
        inv = np.where(np.abs(ray_dir) > 1e-12, 1.0 / np.where(np.abs(ray_dir) > 1e-12, ray_dir, 1.0), 1e12)

        t1 = (self._pick_lo - eye) * inv
        t2 = (self._pick_hi - eye) * inv
        tmin = np.minimum(t1, t2).max(axis=1)
        tmax = np.maximum(t1, t2).min(axis=1)
        mask = (tmax >= np.maximum(tmin, 0.05))
        if self.cut_y > 0:
            mask &= self._pick_lo[:, 1] <= self.cut_y
        hits = np.flatnonzero(mask)
        if not len(hits):
            return
        best = int(hits[np.argmin(tmin[hits])])
        dist = float(max(0.0, tmin[best]))
        hit_pt = tuple(round(float(v), 2) for v in (eye + ray_dir * dist))
        part = self._pick_parts[best]
        delta = None
        if measure and self._last_hit is not None:
            dx = hit_pt[0] - self._last_hit[0]
            dy = hit_pt[1] - self._last_hit[1]
            dz = hit_pt[2] - self._last_hit[2]
            delta = (
                round(float(np.linalg.norm([dx, dy, dz])), 2),
                round(dx, 2),
                round(dy, 2),
                round(dz, 2),
            )
        self._last_hit = hit_pt
        self.part_picked.emit(part, hit_pt, delta)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and (e.modifiers() & Qt.AltModifier):
            self._pick_at(e.position(), measure=bool(e.modifiers() & Qt.ShiftModifier))
            e.accept()
            return
        self.start = e.position()
        self.setCursor(Qt.ClosedHandCursor)
        if self.walk_mode:
            self.setFocus()

    def mouseMoveEvent(self, e):
        if self.start is None:
            return
        delta = e.position() - self.start
        self.start = e.position()
        self.refine.start()
        if self.walk_mode:
            self.walker.look(-delta.x() * 0.28, -delta.y() * 0.24)
            self.axes.update()
            self.update()
            return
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
        if self.walk_mode:
            direction = 1.0 if e.angleDelta().y() > 0 else -1.0
            if self.walker.step(0.05, forward=direction * 2.5):
                self._update_hud()
                self.update()
            return
        self.set_zoom(self.zoom * 1.12 ** (e.angleDelta().y() / 120))
