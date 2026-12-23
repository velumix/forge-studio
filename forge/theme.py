"""Shared native widgets and Forge's dark palette."""

import qtawesome as qta
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QAbstractButton,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from .core import PALETTES

ORANGE = "#ff925d"
TEXT = "#e6e9ef"
DIM = "#9ca8ba"
PANEL = "#171b22"
CSS = """
QWidget { color:#e6e9ef; font: 13px "Segoe UI"; }
QToolTip { color:white; background:#313948; border:1px solid #475164; padding:5px; }
QMainWindow, QDialog, QMessageBox, QInputDialog, QMenu {background:#171b22;}
QFrame#panel, QFrame#rail {background:#171b22;}
QFrame#header {background:#151920; border-bottom:1px solid #2a303a;}
QFrame#bar {background:#191e26; border-bottom:1px solid #2a303a;}
QFrame#footer {background:#12161c; border-top:1px solid #2a303a;}
QFrame#rule {background:#2c333e; border:none;}
QFrame#float {background:#181d25; border:1px solid #394350; border-radius:9px;}
QLabel {background:transparent;}
QLabel#title {color:#f6f7f9; font-size:15px; font-weight:600;}
QLabel#strong {font-weight:600;}
QLabel#category {font-size:11px; color:#94a1b3; font-weight:650; letter-spacing:1.3px;}
QLabel#dim {font-size:12px;color:#9ca8ba;}
QLabel#mono {font:12px "Consolas"; color:#b3bfd0;}
QLabel#number {background:#272d37; border-radius:5px; padding:1px 5px; color:#aab4c4; font:11px "Consolas";}
QLabel#brand {font-size:21px; font-weight:700;letter-spacing:-.55px;}
QLabel#dialog {font-size:19px; font-weight:650;}
QPushButton {background:#232a34; border:1px solid #363d49; border-radius:6px; padding:6px 12px; font-weight:550;}
QPushButton:hover {background:#303844; border-color:#475162;}
QPushButton:pressed {background:#363f4d;}
QPushButton:disabled {color:#788295;}
QPushButton:focus {border-color:#c48766;}
QPushButton#primary {background:#ff8b52;border:none;color:#221811;font-weight:650;padding:7px 15px;}
QPushButton#primary:hover {background:#ffa06d;}
QPushButton#primary:pressed {background:#e5733b;}
QPushButton#primary:disabled {background:#86553e;color:#d0b0a0;}
QPushButton#flat, QPushButton#tool, QPushButton#project, QPushButton#nav, QPushButton#tab {background:transparent;border:none;padding:0px;color:#bac4d2;}
QPushButton#flat {padding:0 6px;}
QPushButton#project, QPushButton#nav {text-align:left;padding-left:11px;font-weight:500;font-size:13px;}
QPushButton#nav {font-weight:600; font-size:14px;}
QPushButton#tab {border-radius:0; border-bottom:2px solid transparent; padding:0px 10px;}
QPushButton#tool:hover, QPushButton#flat:hover, QPushButton#project:hover, QPushButton#nav:hover,QPushButton#tab:hover {background:#252c37; color:white;}
QPushButton#nav:checked {background:#3b2b26; color:#ff9a66;}
QPushButton#project:checked {background:#262d39; color:#f7f9ff;}
QPushButton#tab:checked {color:#fcfcff;border-bottom:2px solid #ff8d54;}
QPushButton#tool:checked {background:#313846;}
QPushButton#flat:disabled,QPushButton#tool:disabled {color:#505b69;}
QMenu {border:1px solid #404956; padding:4px;}
QMenu::item {padding:8px 24px 8px 10px; border-radius:4px;}
QMenu::item:selected {background:#313947;}
QMenu::separator {height:1px; background:#343b46; margin:4px;}
QSlider::groove:horizontal {height:4px; border-radius:2px; background:#38404d;}
QSlider::sub-page:horizontal {background:#ed8650;border-radius:2px;}
QSlider::handle:horizontal {background:#ff995d; width:12px; margin:-4px 0; border-radius:6px;}
QSlider::handle:horizontal:hover {background:#ffc699;}
QSpinBox,QLineEdit,QComboBox {background:#10141b; border-radius:5px; border:1px solid #343b47; padding:4px 6px; selection-background-color:#985431;}
QSpinBox:focus,QLineEdit:focus,QComboBox:focus {border:1px solid #ff8b52;}
QSpinBox {font:13px "Consolas";}
QComboBox QAbstractItemView {background:#232933; selection-background-color:#414959;}
QScrollArea {border:none; background:transparent;}
QScrollArea > QWidget > QWidget {background:transparent;}
QScrollBar:vertical {width:7px;background:transparent;}
QScrollBar:horizontal {height:7px;background:transparent;}
QScrollBar::handle {background:#434d5b; border-radius:3px;min-height:25px; min-width:25px;}
QScrollBar::add-line,QScrollBar::sub-line {width:0px;height:0px;}
QScrollBar::add-page,QScrollBar::sub-page {background:none;}
QPlainTextEdit,QTreeWidget {background:#12171f;border:none;selection-background-color:#594335;}
QPlainTextEdit {font:13px "Consolas";padding:12px; color:#c9d7e8;}
QTreeWidget::item {height:30px;}
QHeaderView::section {background:#222a35; padding:6px; border:none; border-right:1px solid #353d49;}
"""


def icon(name, color=DIM, on=None):
    try:
        return qta.icon(
            "ph." + name,
            color=color,
            color_active=color,
            color_disabled="#505968",
            color_on=on or color,
            scale_factor=1.16,
        )
    except Exception:  # noqa: BLE001 - QtAwesome raises Exception for unknown plugin icons.
        return qta.icon("ph.cube", color=color)


def _draw_mark_pixmap(size, badge=None):
    """Render the layered Forge diamond at an exact pixel size so Windows 16px tray icons stay razor sharp."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 128.0, size / 128.0)
    p.setPen(Qt.NoPen)
    for offset, color in [(56, "#e25b32"), (30, "#ff8245"), (4, "#ffac6f")]:
        p.setBrush(QColor(color))
        p.drawPolygon(
            QPolygonF(
                [
                    QPointF(x, y + offset)
                    for x, y in [(64, 0), (124, 31), (64, 63), (4, 31)]
                ]
            )
        )
        if offset:
            p.setBrush(QColor("#151920"))
            p.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x, y + offset)
                        for x, y in [
                            (4, 8),
                            (64, 39),
                            (124, 8),
                            (124, 18),
                            (64, 49),
                            (4, 18),
                        ]
                    ]
                )
            )
    if badge:
        # Enlarge status dot slightly at tiny 16-24px tray sizes so it's readable without a microscope.
        outer_r = 30.0 if size <= 24 else 25.0
        inner_r = 21.0 if size <= 24 else 18.0
        cx = 98.0 if size <= 24 else 101.0
        p.setBrush(QColor("#151920"))
        p.drawEllipse(QPointF(cx, cx), outer_r, outer_r)
        p.setBrush(QColor(badge))
        p.drawEllipse(QPointF(cx, cx), inner_r, inner_r)
    p.end()
    return pix


def mark(badge=None):
    # Pack every standard Windows DPI size explicitly because Windows downscaling a single 128px PNG looks like mashed potatoes.
    ico = QIcon()
    for size in (16, 20, 24, 32, 48, 64, 128, 256):
        ico.addPixmap(_draw_mark_pixmap(size, badge=badge))
    return ico


def write_ico(path):
    """Export a true multi-resolution Windows .ico file directly from Forge's vector mark (no Qt needed)."""
    from pathlib import Path

    from PIL import Image, ImageDraw

    def render(size):
        # Supersample 4x and Lanczos-downscale for crisp anti-aliased edges at 16px..256px.
        ss = size * 4
        img = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        scale = ss / 128.0

        def pts(coords, dy):
            return [(x * scale, (y + dy) * scale) for x, y in coords]

        for offset, color in [(56, "#e25b32"), (30, "#ff8245"), (4, "#ffac6f")]:
            d.polygon(pts([(64, 0), (124, 31), (64, 63), (4, 31)], offset), fill=color)
            if offset:
                d.polygon(
                    pts(
                        [(4, 8), (64, 39), (124, 8), (124, 18), (64, 49), (4, 18)],
                        offset,
                    ),
                    fill="#151920",
                )
        return img.resize((size, size), Image.Resampling.LANCZOS)

    dest = Path(path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [render(s) for s in sizes]
    frames[-1].save(dest, format="ICO", append_images=frames[:-1])
    return dest


def label(text="", kind=""):
    w = QLabel(text)
    w.setObjectName(kind)
    w.setTextFormat(Qt.PlainText)
    return w


def symbol(name, size=18, color=DIM):
    w = label()
    w.setPixmap(icon(name, color).pixmap(QSize(size, size), w.devicePixelRatioF()))
    w.setFixedSize(size, size)
    return w


def btn(name="", text="", tip="", kind="tool", size=18, color=DIM):
    w = QPushButton()
    w.setObjectName(kind)
    if name:
        w.setIcon(icon(name, color, ORANGE if kind == "nav" else TEXT))
        w.setIconSize(QSize(size, size))
    if text:
        w.setText(("  " if name else "") + text.replace("&", "&&"))
    w.setAccessibleName(tip or text)
    w.setToolTip(tip)
    w.setCursor(Qt.PointingHandCursor)
    if kind == "tool":
        w.setFixedSize(32, 32)
    else:
        w.setFixedHeight(34)
    return w


def box(horizontal=False, margin=0, gap=0, kind=""):
    w = QFrame()
    w.setObjectName(kind)
    l = (QHBoxLayout if horizontal else QVBoxLayout)(w)
    if isinstance(margin, int):
        margin = (margin,) * 4
    l.setContentsMargins(*margin)
    l.setSpacing(gap)
    return w, l


def rule(vertical=False):
    w = QFrame()
    w.setObjectName("rule")
    if vertical:
        w.setFixedWidth(1)
    else:
        w.setFixedHeight(1)
    return w


class Toggle(QCheckBox):
    def __init__(self, text):
        super().__init__(text)
        self.setFixedHeight(29)
        self.setCursor(Qt.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor(TEXT))
        p.drawText(self.rect(), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        x = self.width() - 33
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(ORANGE if self.isChecked() else "#424b57"))
        p.drawRoundedRect(x, 6, 33, 18, 9, 9)
        p.setBrush(QColor("#181b23" if self.isChecked() else "#d3d9e1"))
        p.drawEllipse(x + (18 if self.isChecked() else 3), 9, 12, 12)
        if self.hasFocus():
            p.setPen(QPen(QColor("#ffffff"), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(x, 6, 33, 18, 9, 9)


class Swatch(QAbstractButton):
    def __init__(self, name):
        super().__init__()
        self.setCheckable(True)
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setFixedHeight(37)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.colors = PALETTES[name]

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w = self.width()
        p.setBrush(QColor("#" + self.colors[0]))
        p.drawRoundedRect(4, 4, w - 8, 29, 4, 4)
        p.setBrush(QColor("#" + self.colors[1]))
        p.drawRoundedRect(w // 2, 4, w - w // 2 - 4, 29, 4, 4)
        p.drawRect(w // 2, 4, 5, 29)
        p.setBrush(QColor("#" + self.colors[2]))
        p.drawRoundedRect(4, 20, w - 8, 13, 4, 4)
        p.drawRect(4, 20, w - 8, 5)
        if self.isChecked() or self.underMouse() or self.hasFocus():
            p.setPen(QPen(QColor(ORANGE if self.isChecked() else "#748296"), 1.8))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(1, 1, w - 2, 35), 6, 6)
