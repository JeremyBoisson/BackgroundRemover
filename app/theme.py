# -*- coding: utf-8 -*-
"""BackgroundRemover - thème façon Windows 11 (clair / sombre, couleur d'accent du système)."""
import math
import os
import sys
import tempfile

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QColor, QPalette, QGuiApplication, QPixmap, QPainter, QPen, QIcon, QPainterPath,
                           QBrush)

current = None  # thème actif (instance de Theme)


# ---------------------------------------------------------------------------
# Réglages du système
# ---------------------------------------------------------------------------
def system_is_dark():
    try:
        cs = QGuiApplication.styleHints().colorScheme()
        if cs == Qt.ColorScheme.Dark:
            return True
        if cs == Qt.ColorScheme.Light:
            return False
    except Exception:
        pass
    if sys.platform == "win32":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                               r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
        except Exception:
            pass
    return False


def system_accent():
    if sys.platform == "win32":
        try:
            import winreg
            k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\DWM")
            v = winreg.QueryValueEx(k, "AccentColor")[0]  # 0xAABBGGRR
            return QColor(v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
        except Exception:
            pass
    try:
        c = QGuiApplication.palette().color(QPalette.ColorRole.Accent)
        if c.isValid() and c.saturation() > 40:
            return c
    except Exception:
        pass
    return QColor("#0078D4")


def _with_lightness(c, lo=None, hi=None):
    h, s, l, a = c.getHslF()
    if h < 0:
        h = 0.58
    if lo is not None:
        l = max(l, lo)
    if hi is not None:
        l = min(l, hi)
    return QColor.fromHslF(h, s, l, 1.0)


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() * (1 - t) + b.red() * t), round(a.green() * (1 - t) + b.green() * t),
                  round(a.blue() * (1 - t) + b.blue() * t))


# ---------------------------------------------------------------------------
class Theme:
    def __init__(self, dark, accent):
        self.dark = dark
        acc = QColor(accent)
        if dark:
            self.accent = _with_lightness(acc, lo=0.68)
            self.on_accent = QColor("#000000")
            self.accent_hover = _mix(self.accent, "#000000", 0.08)
            self.accent_pressed = _mix(self.accent, "#000000", 0.18)
            self.accent_text = self.accent
            self.bg = QColor("#202020")
            self.surface = QColor("#2B2B2B")
            self.ctrl = QColor("#373737")
            self.ctrl_hover = QColor("#3D3D3D")
            self.ctrl_pressed = QColor("#323232")
            self.input = QColor("#2F2F2F")
            self.input_focus = QColor("#1F1F1F")
            self.border = QColor("#3B3B3B")
            self.border_strong = QColor("#4A4A4A")
            self.subtle = QColor(255, 255, 255, 14)
            self.subtle_hover = QColor(255, 255, 255, 24)
            self.text = QColor("#FFFFFF")
            self.text2 = QColor("#CFCFCF")
            self.text3 = QColor("#8F8F8F")
            self.viewer = QColor("#1B1B1B")
            self.track = QColor("#8A8A8A")
            self.scroll = QColor("#6E6E6E")
            self.menu = QColor("#2C2C2C")
            self.checker = (QColor("#3A3A3A"), QColor("#2E2E2E"))
            self.disabled_bg = QColor("#3A3A3A")
            self.success = QColor("#6CCB5F")
        else:
            self.accent = _with_lightness(acc, hi=0.42)
            self.on_accent = QColor("#FFFFFF")
            self.accent_hover = _mix(self.accent, "#FFFFFF", 0.10)
            self.accent_pressed = _mix(self.accent, "#FFFFFF", 0.22)
            self.accent_text = self.accent
            self.bg = QColor("#F3F3F3")
            self.surface = QColor("#FFFFFF")
            self.ctrl = QColor("#FDFDFD")
            self.ctrl_hover = QColor("#F6F6F6")
            self.ctrl_pressed = QColor("#F0F0F0")
            self.input = QColor("#FFFFFF")
            self.input_focus = QColor("#FFFFFF")
            self.border = QColor("#E2E2E2")
            self.border_strong = QColor("#C8C8C8")
            self.subtle = QColor(0, 0, 0, 10)
            self.subtle_hover = QColor(0, 0, 0, 16)
            self.text = QColor("#1B1B1B")
            self.text2 = QColor("#5D5D5D")
            self.text3 = QColor("#8C8C8C")
            self.viewer = QColor("#EBEBEB")
            self.track = QColor("#8A8A8A")
            self.scroll = QColor("#A8A8A8")
            self.menu = QColor("#F9F9F9")
            self.checker = (QColor("#FFFFFF"), QColor("#E3E3E3"))
            self.disabled_bg = QColor("#D5D5D5")
            self.success = QColor("#0F7B0F")


def c(col):
    """Couleur -> texte CSS."""
    col = QColor(col)
    if col.alpha() < 255:
        return f"rgba({col.red()},{col.green()},{col.blue()},{col.alpha()})"
    return col.name()


# ---------------------------------------------------------------------------
# Icônes dessinées (pas de dépendance à une police d'icônes)
# ---------------------------------------------------------------------------
def icon(name, color, size=20):
    return QIcon(pixmap(name, color, size))


def pixmap(name, color, size=20):
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(ratio)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw_icon(p, name, QRectF(0, 0, size, size), QColor(color))
    p.end()
    return pm


def draw_icon(p, name, r, col):
    s = r.width() / 20.0
    p.save()
    p.translate(r.topLeft())
    p.scale(s, s)
    pen = QPen(col, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    if name == "play":
        path = QPainterPath()
        path.moveTo(6.5, 4.5)
        path.lineTo(15.5, 10)
        path.lineTo(6.5, 15.5)
        path.closeSubpath()
        p.setBrush(col)
        p.drawPath(path)
    elif name == "pause":
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(5.5, 4.5, 3, 11), 1, 1)
        p.drawRoundedRect(QRectF(11.5, 4.5, 3, 11), 1, 1)
    elif name == "plus":
        p.drawLine(QPointF(10, 4), QPointF(10, 16))
        p.drawLine(QPointF(4, 10), QPointF(16, 10))
    elif name == "sun":
        p.drawEllipse(QPointF(10, 10), 3.5, 3.5)
        for k in range(8):
            a = k * math.pi / 4
            p.drawLine(QPointF(10 + 5.8 * math.cos(a), 10 + 5.8 * math.sin(a)),
                       QPointF(10 + 7.8 * math.cos(a), 10 + 7.8 * math.sin(a)))
    elif name == "moon":
        path = QPainterPath()
        path.addEllipse(QPointF(10, 10), 6.5, 6.5)
        cut = QPainterPath()
        cut.addEllipse(QPointF(13.5, 7), 5.5, 5.5)
        p.drawPath(path.subtracted(cut))
    elif name == "system":
        p.drawEllipse(QPointF(10, 10), 6.5, 6.5)
        path = QPainterPath()
        path.moveTo(10, 3.5)
        path.arcTo(QRectF(3.5, 3.5, 13, 13), 90, 180)
        path.closeSubpath()
        p.setBrush(col)
        p.drawPath(path)
    elif name == "save":
        p.drawLine(QPointF(10, 3.5), QPointF(10, 12.5))
        p.drawPolyline([QPointF(6.5, 9), QPointF(10, 12.5), QPointF(13.5, 9)])
        p.drawPolyline([QPointF(4, 12.5), QPointF(4, 16), QPointF(16, 16), QPointF(16, 12.5)])
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3, 6)
        path.lineTo(3, 15.5)
        path.lineTo(17, 15.5)
        path.lineTo(17, 7.5)
        path.lineTo(9.5, 7.5)
        path.lineTo(8, 5)
        path.lineTo(3.8, 5)
        path.closeSubpath()
        p.drawPath(path)
    elif name in ("step_prev", "step_next"):
        d = -1 if name == "step_prev" else 1
        x0 = 10 - 2.5 * d
        p.drawPolyline([QPointF(x0, 5), QPointF(x0 + 5 * d, 10), QPointF(x0, 15)])
        p.drawLine(QPointF(10 + 5.5 * d, 5), QPointF(10 + 5.5 * d, 15))
    elif name in ("chevron_down", "chevron_up"):
        y0, y1 = (8, 12) if name == "chevron_down" else (12, 8)
        p.drawPolyline([QPointF(6, y0), QPointF(10, y1), QPointF(14, y0)])
    elif name == "close":
        p.drawLine(QPointF(6, 6), QPointF(14, 14))
        p.drawLine(QPointF(14, 6), QPointF(6, 14))
    elif name == "undo":
        path = QPainterPath()
        path.moveTo(5, 9)
        path.cubicTo(7, 5, 15, 5, 15.5, 11)
        path.cubicTo(15.8, 14, 13, 16, 10, 16)
        p.drawPath(path)
        p.drawPolyline([QPointF(4.5, 5), QPointF(5, 9), QPointF(9, 8.5)])
    elif name == "brush":
        p.drawLine(QPointF(16, 4), QPointF(9, 11))
        path = QPainterPath()
        path.moveTo(9, 11)
        path.cubicTo(6, 10, 4.5, 12.5, 4.5, 15.5)
        path.cubicTo(7.5, 15.5, 10, 14, 9, 11)
        p.setBrush(col)
        p.drawPath(path)
    elif name == "eraser":
        path = QPainterPath()
        path.moveTo(4, 12.5)
        path.lineTo(11, 5.5)
        path.lineTo(16, 10.5)
        path.lineTo(10.5, 16)
        path.lineTo(7.5, 16)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(7.5, 9), QPointF(12.5, 14))
        p.drawLine(QPointF(10.5, 16), QPointF(16.5, 16))
    elif name == "fit":
        for (x, y, dx, dy) in ((4, 4, 1, 1), (16, 4, -1, 1), (4, 16, 1, -1), (16, 16, -1, -1)):
            p.drawPolyline([QPointF(x, y + 4 * dy), QPointF(x, y), QPointF(x + 4 * dx, y)])
    elif name == "side":
        p.drawRoundedRect(QRectF(3, 5, 6, 10), 1.5, 1.5)
        p.drawRoundedRect(QRectF(11, 5, 6, 10), 1.5, 1.5)
    elif name == "split":
        p.drawRoundedRect(QRectF(3, 5, 14, 10), 1.5, 1.5)
        p.drawLine(QPointF(10, 3), QPointF(10, 17))
    elif name == "image":
        p.drawRoundedRect(QRectF(3, 4, 14, 12), 2, 2)
        p.drawEllipse(QPointF(7.5, 8), 1.3, 1.3)
        p.drawPolyline([QPointF(3.5, 14.5), QPointF(8, 10.5), QPointF(11, 13), QPointF(13, 11), QPointF(16.5, 14.5)])
    elif name == "trash":
        p.drawLine(QPointF(4, 6), QPointF(16, 6))
        p.drawPolyline([QPointF(8, 6), QPointF(8, 4), QPointF(12, 4), QPointF(12, 6)])
        p.drawPolyline([QPointF(5.5, 6), QPointF(6.5, 16), QPointF(13.5, 16), QPointF(14.5, 6)])
    elif name == "pipette":
        # compte-gouttes incliné : poire en haut à droite, pointe en bas à gauche
        p.translate(10, 10)
        p.rotate(45)
        p.setBrush(col)
        p.drawRoundedRect(QRectF(-2.6, -9.2, 5.2, 5.0), 2.4, 2.4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(-3.6, -3.6), QPointF(3.6, -3.6))
        p.drawRoundedRect(QRectF(-1.7, -3.6, 3.4, 9.0), 1.0, 1.0)
        p.drawLine(QPointF(0, 5.4), QPointF(0, 8.6))
    elif name == "objsel":
        dash = QPen(col, 1.4, Qt.PenStyle.DashLine, Qt.PenCapStyle.FlatCap)
        dash.setDashPattern([2.2, 1.8])
        p.setPen(dash)
        p.drawRoundedRect(QRectF(2.5, 2.5, 11, 11), 2, 2)
        p.setPen(pen)
        path = QPainterPath()
        path.moveTo(9, 8)
        path.lineTo(17.5, 11.5)
        path.lineTo(13.6, 13)
        path.lineTo(16.5, 17)
        path.lineTo(15, 18)
        path.lineTo(12.2, 14.2)
        path.lineTo(9.6, 16.8)
        path.closeSubpath()
        p.setBrush(col)
        p.drawPath(path)
    elif name == "frames":
        p.drawRoundedRect(QRectF(3, 4.5, 14, 11), 1.6, 1.6)
        p.drawLine(QPointF(7.5, 4.5), QPointF(7.5, 15.5))
        p.drawLine(QPointF(12.5, 4.5), QPointF(12.5, 15.5))
    elif name == "copy":
        p.drawRoundedRect(QRectF(7, 7, 9.5, 10), 1.8, 1.8)
        p.drawPolyline([QPointF(4, 13), QPointF(4, 4.5), QPointF(4.8, 3.5), QPointF(12.5, 3.5)])
    elif name == "gear":
        p.drawEllipse(QPointF(10, 10), 2.4, 2.4)
        path = QPainterPath()
        teeth = 8
        for k in range(teeth * 2):
            a0 = k * math.pi / teeth - math.pi / (teeth * 2)
            a1 = a0 + math.pi / teeth
            r = 7.6 if k % 2 == 0 else 5.6
            pts = [QPointF(10 + r * math.cos(a0 + (a1 - a0) * t), 10 + r * math.sin(a0 + (a1 - a0) * t))
                   for t in (0.12, 0.88)]
            if k == 0:
                path.moveTo(pts[0])
            else:
                path.lineTo(pts[0])
            path.lineTo(pts[1])
        path.closeSubpath()
        p.drawPath(path)
    elif name == "reset":
        path = QPainterPath()
        path.arcMoveTo(QRectF(4, 4, 12, 12), 120)
        path.arcTo(QRectF(4, 4, 12, 12), 120, -300)
        p.drawPath(path)
        p.drawPolyline([QPointF(4.2, 4.6), QPointF(6.6, 5.6), QPointF(6.2, 8.4)])
    elif name == "globe":
        p.drawEllipse(QPointF(10, 10), 7, 7)
        p.drawEllipse(QPointF(10, 10), 3, 7)
        p.drawLine(QPointF(3, 10), QPointF(17, 10))
    elif name == "bolt":
        path = QPainterPath()
        path.moveTo(11.5, 2.5)
        path.lineTo(5, 11)
        path.lineTo(9.5, 11)
        path.lineTo(8.5, 17.5)
        path.lineTo(15, 9)
        path.lineTo(10.5, 9)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "palette":
        p.drawEllipse(QPointF(10, 10), 7, 7)
        p.setBrush(col)
        for (x, y) in ((7, 7.5), (11, 6), (13.8, 9.2)):
            p.drawEllipse(QPointF(x, y), 1.1, 1.1)
    elif name == "check":
        p.drawPolyline([QPointF(5, 10.5), QPointF(8.5, 14), QPointF(15, 6.5)])
    elif name == "info":
        p.drawEllipse(QPointF(10, 10), 7, 7)
        p.drawLine(QPointF(10, 9), QPointF(10, 14))
        p.setBrush(col)
        p.drawEllipse(QPointF(10, 6.4), 0.6, 0.6)
    elif name == "update":
        p.drawArc(QRectF(3.5, 3.5, 13, 13), 60 * 16, 270 * 16)
        p.drawPolyline([QPointF(13.2, 2.8), QPointF(13.6, 5.6), QPointF(10.8, 6.2)])
        p.drawLine(QPointF(10, 7), QPointF(10, 13))
        p.drawPolyline([QPointF(7.8, 10.8), QPointF(10, 13), QPointF(12.2, 10.8)])
    elif name == "sparkle":
        path = QPainterPath()
        path.moveTo(10, 2.5)
        path.quadTo(10.8, 9.2, 17.5, 10)
        path.quadTo(10.8, 10.8, 10, 17.5)
        path.quadTo(9.2, 10.8, 2.5, 10)
        path.quadTo(9.2, 9.2, 10, 2.5)
        p.setBrush(col)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(path)
    elif name == "bg":
        p.drawRoundedRect(QRectF(3.5, 3.5, 13, 13), 2, 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        p.drawRect(QRectF(3.5, 3.5, 6.5, 6.5))
        p.drawRect(QRectF(10, 10, 6.5, 6.5))
    p.restore()


def _asset(name, color):
    d = os.path.join(tempfile.gettempdir(), "bgremover_theme")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, f"{name}_{QColor(color).name()[1:]}.png")
    if not os.path.isfile(f):
        pixmap(name, color, 12).save(f)
    return f.replace("\\", "/")


# ---------------------------------------------------------------------------
def stylesheet(t):
    arrow = _asset("chevron_down", t.text2)
    up = _asset("chevron_up", t.text2)
    font = '"Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", sans-serif'
    return f"""
* {{ font-family: {font}; font-size: 10pt; }}
QWidget {{ color: {c(t.text)}; }}
QMainWindow, QWidget#root {{ background: {c(t.bg)}; }}
QWidget#transparent {{ background: transparent; }}
QFrame#card {{ background: {c(t.surface)}; border: 1px solid {c(t.border)}; border-radius: 8px; }}
QFrame#subcard {{ background: {c(t.subtle)}; border: 1px solid {c(t.border)}; border-radius: 6px; }}
QFrame#sep {{ background: {c(t.border)}; max-height: 1px; min-height: 1px; border: none; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 12pt; font-weight: 600; }}
QLabel#filename {{ font-size: 11.5pt; font-weight: 600; }}
QLabel#section {{ font-size: 10.5pt; font-weight: 600; padding-top: 2px; }}
QLabel#secondary {{ color: {c(t.text2)}; }}
QLabel#caption {{ color: {c(t.text3)}; font-size: 8.5pt; }}
QLabel#success {{ color: {c(t.success)}; }}

QPushButton, QToolButton#button {{
    background: {c(t.ctrl)}; border: 1px solid {c(t.border)}; border-bottom-color: {c(t.border_strong)};
    border-radius: 5px; padding: 6px 14px; min-height: 20px;
}}
QPushButton:hover, QToolButton#button:hover {{ background: {c(t.ctrl_hover)}; }}
QPushButton:pressed, QToolButton#button:pressed {{ background: {c(t.ctrl_pressed)}; color: {c(t.text2)}; }}
QPushButton:disabled {{ color: {c(t.text3)}; background: {c(t.subtle)}; }}
QPushButton:checked {{ background: {c(t.accent)}; color: {c(t.on_accent)}; border-color: {c(t.accent)}; }}
QPushButton#accent {{
    background: {c(t.accent)}; color: {c(t.on_accent)}; border: 1px solid {c(t.accent_pressed)};
    font-weight: 600;
}}
QPushButton#accent:hover {{ background: {c(t.accent_hover)}; }}
QPushButton#accent:pressed {{ background: {c(t.accent_pressed)}; }}
QPushButton#accent:disabled {{ background: {c(t.disabled_bg)}; color: {c(t.text3)}; border-color: transparent; }}
QPushButton#convert {{
    background: {c(t.accent)}; color: {c(t.on_accent)}; border: 1px solid {c(t.accent_pressed)};
    font-size: 12.5pt; font-weight: 600; border-radius: 6px; padding: 10px; min-height: 26px;
}}
QPushButton#convert:hover {{ background: {c(t.accent_hover)}; }}
QPushButton#convert:pressed {{ background: {c(t.accent_pressed)}; }}
QPushButton#convert:disabled {{ background: {c(t.disabled_bg)}; color: {c(t.text3)}; border-color: transparent; }}
QPushButton#link {{
    background: transparent; border: none; color: {c(t.accent_text)}; padding: 4px 8px; min-height: 16px;
}}
QPushButton#link:hover {{ background: {c(t.subtle)}; }}
QPushButton#link:pressed {{ color: {c(t.text2)}; }}
QToolButton#icon {{ background: transparent; border: none; border-radius: 5px; padding: 6px; }}
QToolButton#icon:hover {{ background: {c(t.subtle_hover)}; }}
QToolButton#icon:pressed {{ background: {c(t.subtle)}; }}
QToolButton#icon:checked {{ background: {c(t.subtle_hover)}; }}
QToolButton#tool {{ background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 5px; }}
QToolButton#tool:hover {{ background: {c(t.subtle_hover)}; }}
QToolButton#tool:checked {{ background: {c(QColor(t.accent.red(), t.accent.green(), t.accent.blue(), 55))};
    border: 1px solid {c(t.accent)}; }}
QFrame#vsep {{ background: {c(t.border_strong)}; border: none; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QWidget#segbox {{ background: {c(t.subtle)}; border: 1px solid {c(t.border)}; border-radius: 6px; }}
QPushButton#seg {{
    background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 4px 12px;
    color: {c(t.text2)}; min-height: 18px;
}}
QPushButton#seg:hover {{ color: {c(t.text)}; }}
QPushButton#seg:checked {{
    background: {c(t.surface if not t.dark else QColor("#4A4A4A"))}; color: {c(t.text)};
    border: 1px solid {c(t.border)};
}}

QComboBox {{
    background: {c(t.ctrl)}; border: 1px solid {c(t.border)}; border-bottom-color: {c(t.border_strong)};
    border-radius: 5px; padding: 5px 30px 5px 10px; min-height: 20px;
}}
QComboBox:hover {{ background: {c(t.ctrl_hover)}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox::down-arrow {{ image: url("{arrow}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {c(t.menu)}; border: 1px solid {c(t.border)}; border-radius: 8px; padding: 4px;
    outline: none; selection-background-color: {c(t.subtle_hover)}; selection-color: {c(t.text)};
}}
QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 0 8px; border-radius: 4px; }}

QAbstractSpinBox, QLineEdit {{
    background: {c(t.input)}; border: 1px solid {c(t.border)}; border-bottom: 1px solid {c(t.border_strong)};
    border-radius: 5px; padding: 4px 8px; selection-background-color: {c(t.accent)};
    selection-color: {c(t.on_accent)};
}}
QAbstractSpinBox:focus, QLineEdit:focus {{
    background: {c(t.input_focus)}; border-bottom: 2px solid {c(t.accent)};
}}
QAbstractSpinBox {{ padding-right: 20px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{
    subcontrol-origin: border; width: 18px; border: none; background: transparent; border-radius: 3px;
}}
QAbstractSpinBox::up-button {{ subcontrol-position: top right; margin: 2px 2px 0 0; }}
QAbstractSpinBox::down-button {{ subcontrol-position: bottom right; margin: 0 2px 2px 0; }}
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover {{ background: {c(t.subtle_hover)}; }}
QAbstractSpinBox::up-arrow {{ image: url("{up}"); width: 9px; height: 9px; }}
QAbstractSpinBox::down-arrow {{ image: url("{arrow}"); width: 9px; height: 9px; }}
QAbstractSpinBox::up-arrow:disabled, QAbstractSpinBox::up-arrow:off,
QAbstractSpinBox::down-arrow:disabled, QAbstractSpinBox::down-arrow:off {{ image: none; }}
QWidget#paramrow {{ border-radius: 6px; }}
QWidget#paramrow[editing="true"] {{ background: {c(t.subtle_hover)}; }}
QWidget#paramrow[editing="true"] QSlider::handle:horizontal {{
    border: 2px solid {c(t.accent)};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {c(t.accent)}, stop:0.62 {c(t.accent)}, stop:0.7 {c(t.ctrl)}, stop:1 {c(t.ctrl)});
}}
QLabel[modified="true"] {{ color: {c(t.accent_text)}; font-weight: 600; }}
QListWidget#nav {{ background: transparent; border: none; outline: none; }}
QListWidget#nav::item {{ padding: 8px 10px; border-radius: 5px; margin: 1px 0; color: {c(t.text)}; }}
QListWidget#nav::item:hover {{ background: {c(t.subtle)}; }}
QListWidget#nav::item:selected {{ background: {c(t.subtle_hover)}; color: {c(t.text)}; }}
QLabel#pagetitle {{ font-size: 16pt; font-weight: 600; }}

QSlider {{ min-height: 22px; }}
QSlider::groove:horizontal {{ height: 4px; background: {c(t.track)}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c(t.accent)}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 20px; height: 20px; margin: -8px 0; border-radius: 10px; border: 1px solid {c(t.border)};
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {c(t.accent)}, stop:0.48 {c(t.accent)}, stop:0.56 {c(t.ctrl)}, stop:1 {c(t.ctrl)});
}}
QSlider::handle:horizontal:hover {{
    background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
        stop:0 {c(t.accent)}, stop:0.58 {c(t.accent)}, stop:0.64 {c(t.ctrl)}, stop:1 {c(t.ctrl)});
}}
QSlider::groove:horizontal:disabled {{ background: {c(t.border)}; }}
QSlider::sub-page:horizontal:disabled {{ background: {c(t.text3)}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px 1px; }}
QScrollBar::handle:vertical {{ background: {c(t.scroll)}; border-radius: 3px; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ margin: 0 1px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 1px 2px; }}
QScrollBar::handle:horizontal {{ background: {c(t.scroll)}; border-radius: 3px; min-width: 30px; margin: 2px 0; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QToolTip {{
    background: {c(t.menu)}; color: {c(t.text)}; border: 1px solid {c(t.border)}; padding: 6px 8px;
    border-radius: 4px;
}}
QMenu {{ background: {c(t.menu)}; border: 1px solid {c(t.border)}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 7px 28px 7px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: {c(t.subtle_hover)}; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::indicator {{ width: 0; }}
QMenu::separator {{ height: 1px; background: {c(t.border)}; margin: 4px 6px; }}

QListWidget#strip {{ background: transparent; border: none; outline: none; }}
QListWidget#strip::item {{ border-radius: 6px; padding: 4px; margin: 2px; color: {c(t.text2)}; }}
QListWidget#strip::item:hover {{ background: {c(t.subtle)}; }}
QListWidget#strip::item:selected {{ background: {c(t.subtle_hover)}; color: {c(t.text)}; }}

QProgressBar {{ background: {c(t.border)}; border: none; border-radius: 2px; max-height: 4px; }}
QProgressBar::chunk {{ background: {c(t.accent)}; border-radius: 2px; }}
QMessageBox, QDialog {{ background: {c(t.surface)}; }}
"""


def palette(t):
    pal = QPalette()
    for role, col in ((QPalette.ColorRole.Window, t.bg), (QPalette.ColorRole.WindowText, t.text),
                      (QPalette.ColorRole.Base, t.input), (QPalette.ColorRole.AlternateBase, t.surface),
                      (QPalette.ColorRole.Text, t.text), (QPalette.ColorRole.Button, t.ctrl),
                      (QPalette.ColorRole.ButtonText, t.text), (QPalette.ColorRole.Highlight, t.accent),
                      (QPalette.ColorRole.HighlightedText, t.on_accent), (QPalette.ColorRole.ToolTipBase, t.menu),
                      (QPalette.ColorRole.ToolTipText, t.text), (QPalette.ColorRole.PlaceholderText, t.text3),
                      (QPalette.ColorRole.Link, t.accent)):
        pal.setColor(role, col)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, t.text3)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, t.text3)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, t.text3)
    try:
        pal.setColor(QPalette.ColorRole.Accent, t.accent)
    except Exception:
        pass
    return pal


def apply_titlebar(widget, t):
    """Barre de titre Windows assortie au thème (mode sombre + couleur sous Windows 11)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.c_void_p(int(widget.winId()))
        dwm = ctypes.windll.dwmapi
        dark = ctypes.c_int(1 if t.dark else 0)
        if dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4) != 0:
            dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(dark), 4)
        bg = QColor(t.bg)
        cap = ctypes.c_uint(bg.red() | (bg.green() << 8) | (bg.blue() << 16))
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), 4)        # couleur de la barre (Windows 11)
        tx = QColor(t.text)
        txt = ctypes.c_uint(tx.red() | (tx.green() << 8) | (tx.blue() << 16))
        dwm.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(txt), 4)
    except Exception:
        pass
