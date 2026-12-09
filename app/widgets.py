# -*- coding: utf-8 -*-
"""BackgroundRemover - composants d'interface (style Windows 11)."""
from PySide6.QtCore import Qt, Signal, QPointF, QRectF, QSize, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QPainterPath, QPixmap, QFont, QFontMetrics
from PySide6.QtWidgets import (QAbstractButton, QWidget, QHBoxLayout, QGridLayout, QLabel, QSlider, QSpinBox,
                               QDoubleSpinBox, QPushButton, QButtonGroup, QColorDialog, QAbstractSpinBox,
                               QSizePolicy, QComboBox, QToolButton)

import theme as T
from i18n import tr


# ---------------------------------------------------------------------------
# Interrupteur (ToggleSwitch Windows 11) : libellé à gauche, interrupteur à droite
# ---------------------------------------------------------------------------
class ToggleSwitch(QAbstractButton):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._pos = 0.0
        self._anim = QVariantAnimation(self, duration=120, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        self.toggled.connect(self._start_anim)
        self._hover = False

    def _on_anim(self, v):
        self._pos = float(v)
        self.update()

    def _start_anim(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def sizeHint(self):
        fm = QFontMetrics(self.font())
        return QSize(fm.horizontalAdvance(self.text()) + 64, 30)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, e):
        t = T.current
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        tw, th = 40, 20
        tr = QRectF(self.width() - tw - 1, (self.height() - th) / 2, tw, th)
        p.setPen(t.text if self.isEnabled() else t.text3)
        p.drawText(QRectF(0, 0, tr.left() - 8, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap, self.text())
        on = self._pos
        if on > 0.5:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(t.accent_hover if self._hover else t.accent)
        else:
            p.setPen(QPen(t.text2, 1))
            p.setBrush(t.subtle_hover if self._hover else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(tr.adjusted(0.5, 0.5, -0.5, -0.5), th / 2, th / 2)
        k = 14 if self._hover else 12
        cx = tr.left() + 10 + on * (tw - 20)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(t.on_accent if on > 0.5 else t.text2)
        p.drawEllipse(QPointF(cx, tr.center().y()), k / 2, k / 2)


# ---------------------------------------------------------------------------
# Contrôles sans molette « accidentelle » : la molette ne les modifie qu'en mode édition
# ---------------------------------------------------------------------------
class JumpSlider(QSlider):
    """Curseur qui saute directement là où on clique (puis se fait glisser normalement)."""

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.maximum() > self.minimum():
            from PySide6.QtWidgets import QStyle, QStyleOptionSlider
            opt = QStyleOptionSlider()
            self.initStyleOption(opt)
            groove = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt,
                                                 QStyle.SubControl.SC_SliderGroove, self)
            handle = self.style().subControlRect(QStyle.ComplexControl.CC_Slider, opt,
                                                 QStyle.SubControl.SC_SliderHandle, self)
            if not handle.contains(e.position().toPoint()):
                if self.orientation() == Qt.Orientation.Horizontal:
                    lo, span = groove.x() + handle.width() / 2, groove.width() - handle.width()
                    pos = e.position().x()
                else:
                    lo, span = groove.y() + handle.height() / 2, groove.height() - handle.height()
                    pos = e.position().y()
                v = QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), int(round(pos - lo)),
                                                   max(1, int(span)), opt.upsideDown)
                self.setValue(v)
        # la poignée est maintenant sous la souris : le glisser continue normalement
        super().mousePressEvent(e)


class EditSlider(QSlider):
    """Curseur : un clic le passe en mode édition (molette active), clic ailleurs ou Échap pour en sortir."""
    editing = Signal(bool)

    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.clearFocus()
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        self.editing.emit(True)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.editing.emit(False)


class NoWheelSpin(QSpinBox):
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


class NoWheelDoubleSpin(QDoubleSpinBox):
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, e):
        if self.hasFocus():
            super().wheelEvent(e)
        else:
            e.ignore()


class NoWheelCombo(QComboBox):
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, e):
        if self.hasFocus() and self.view().isVisible():
            super().wheelEvent(e)
        else:
            e.ignore()


class IconButton(QToolButton):
    """Petit bouton icône qui se redessine avec les couleurs du thème actif."""

    def __init__(self, icon_name, tip="", role="text2", size=16):
        super().__init__()
        self.icon_name, self.role, self.isize = icon_name, role, size
        self.setObjectName("icon")
        self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(size + 12, size + 12)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = getattr(T.current, self.role) if self.isEnabled() else T.current.text3
        r = QRectF((self.width() - self.isize) / 2, (self.height() - self.isize) / 2, self.isize, self.isize)
        T.draw_icon(p, self.icon_name, r, col)


def _repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class ParamRow(QWidget):
    """Base des lignes de réglage : libellé, état « modifié », bouton de restauration."""
    reset = Signal()

    def __init__(self, label):
        super().__init__()
        self.setObjectName("paramrow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.lab = QLabel(label)
        self.lab.setProperty("modified", False)
        self.b_reset = IconButton("reset", tr("Revenir à la valeur du profil"), "accent_text", 14)
        self.b_reset.setFixedSize(24, 24)
        self.b_reset.clicked.connect(self.reset.emit)
        self.b_reset.setVisible(False)

    def set_modified(self, on):
        if self.lab.property("modified") != on:
            self.lab.setProperty("modified", on)
            _repolish(self.lab)
        self.b_reset.setVisible(on)

    def set_editing(self, on):
        self.setProperty("editing", on)
        _repolish(self)


class SliderRow(ParamRow):
    changed = Signal(float)

    def __init__(self, label, lo, hi, value, decimals=0, suffix="", tip=""):
        super().__init__(label)
        self.f = 10 ** decimals
        g = QGridLayout(self)
        g.setContentsMargins(6, 3, 6, 3)
        g.setVerticalSpacing(0)
        g.setHorizontalSpacing(4)
        if decimals:
            self.spin = NoWheelDoubleSpin()
            self.spin.setDecimals(decimals)
            self.spin.setSingleStep(0.1 if decimals == 1 else 0.05)
        else:
            self.spin = NoWheelSpin()
            self.spin.setSingleStep(1)
        self.spin.setRange(lo, hi)
        self.spin.setSuffix(suffix)
        self.spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.UpDownArrows)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.spin.setFixedWidth(88)
        self.spin.setKeyboardTracking(False)
        self.slider = EditSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(int(lo * self.f), int(hi * self.f))
        self.slider.editing.connect(self.set_editing)
        g.addWidget(self.lab, 0, 0)
        g.addWidget(self.b_reset, 0, 1)
        g.addWidget(self.spin, 0, 2)
        g.addWidget(self.slider, 1, 0, 1, 3)
        g.setColumnStretch(0, 1)
        if tip:
            for w in (self.lab, self.spin, self.slider):
                w.setToolTip(tip)
        self.slider.valueChanged.connect(lambda v: self._set(v / self.f, True))
        self.spin.valueChanged.connect(lambda v: self._set(v, False))
        self.set_value(value)

    def _set(self, v, from_slider):
        w = self.spin if from_slider else self.slider
        w.blockSignals(True)
        if from_slider:
            self.spin.setValue(v if self.f > 1 else int(round(v)))
        else:
            self.slider.setValue(int(round(v * self.f)))
        w.blockSignals(False)
        self.changed.emit(float(v))

    def set_value(self, v):
        for w in (self.slider, self.spin):
            w.blockSignals(True)
        self.slider.setValue(int(round(v * self.f)))
        self.spin.setValue(v if self.f > 1 else int(round(v)))
        for w in (self.slider, self.spin):
            w.blockSignals(False)

    def value(self):
        return self.spin.value()


class ToggleRow(ParamRow):
    toggled = Signal(bool)

    def __init__(self, label, tip=""):
        super().__init__(label)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 3)
        lay.setSpacing(4)
        self.lab.setWordWrap(True)
        self.switch = ToggleSwitch("")
        self.switch.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.switch.setFixedWidth(44)
        lay.addWidget(self.lab, 1)
        lay.addWidget(self.b_reset)
        lay.addWidget(self.switch)
        if tip:
            self.lab.setToolTip(tip)
            self.switch.setToolTip(tip)
        self.switch.toggled.connect(self.toggled.emit)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.lab.geometry().contains(e.position().toPoint()):
            self.switch.toggle()

    def set_value(self, on):
        self.switch.blockSignals(True)
        self.switch.setChecked(bool(on))
        self.switch.blockSignals(False)

    def isChecked(self):
        return self.switch.isChecked()


class HeaderRow(ParamRow):
    """Libellé + restauration au-dessus d'un contrôle (liste déroulante, couleur...)."""

    def __init__(self, label):
        super().__init__(label)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 3, 6, 0)
        lay.addWidget(self.lab, 1)
        lay.addWidget(self.b_reset)


# ---------------------------------------------------------------------------
# Choix (fenêtre Paramètres) : bouton radio et vignettes de thème
# ---------------------------------------------------------------------------
class RadioRow(QAbstractButton):
    def __init__(self, text, sub=""):
        super().__init__()
        self.setText(text)
        self.sub = sub
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(52 if sub else 40)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, e):
        t = T.current
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(t.border, 1))
        p.setBrush(t.ctrl_hover if self._hover else t.surface)
        p.drawRoundedRect(r, 6, 6)
        c = QPointF(22, self.height() / 2)
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(t.accent)
            p.drawEllipse(c, 9, 9)
            p.setBrush(t.on_accent)
            p.drawEllipse(c, 4, 4)
        else:
            p.setPen(QPen(t.text2, 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, 8.5, 8.5)
        p.setPen(t.text)
        if self.sub:
            p.drawText(QRectF(44, 7, self.width() - 52, 20), Qt.AlignmentFlag.AlignVCenter, self.text())
            f = QFont(self.font())
            f.setPointSizeF(8.5)
            p.setFont(f)
            p.setPen(t.text3)
            p.drawText(QRectF(44, 26, self.width() - 52, 18), Qt.AlignmentFlag.AlignVCenter, self.sub)
        else:
            p.drawText(QRectF(44, 0, self.width() - 52, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())


class ThemeTile(QAbstractButton):
    """Vignette de thème : mini-fenêtre claire / sombre / moitié-moitié + icône + libellé."""

    def __init__(self, kind, text):
        super().__init__()
        self.kind = kind
        self.setText(text)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(148, 132)
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    @staticmethod
    def _mini(p, r, dark):
        bg = QColor("#202020") if dark else QColor("#F3F3F3")
        card = QColor("#2B2B2B") if dark else QColor("#FFFFFF")
        line = QColor("#5A5A5A") if dark else QColor("#D6D6D6")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRect(r)
        p.setBrush(card)
        p.drawRoundedRect(QRectF(r.left() + 8, r.top() + 14, r.width() * 0.55, r.height() - 22), 3, 3)
        p.drawRoundedRect(QRectF(r.left() + 14 + r.width() * 0.55, r.top() + 14, r.width() * 0.45 - 22,
                                 r.height() - 22), 3, 3)
        p.setBrush(line)
        for k in range(3):
            p.drawRoundedRect(QRectF(r.left() + 14 + r.width() * 0.55, r.top() + 20 + k * 9,
                                     r.width() * 0.45 - 34, 4), 2, 2)
        p.setBrush(T.current.accent)
        p.drawRoundedRect(QRectF(r.left() + 14 + r.width() * 0.55, r.bottom() - 18, r.width() * 0.45 - 34, 7), 2, 2)

    def paintEvent(self, e):
        t = T.current
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        outer = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(t.accent if self.isChecked() else (t.border_strong if self._hover else t.border),
                      2 if self.isChecked() else 1))
        p.setBrush(t.surface)
        p.drawRoundedRect(outer, 8, 8)
        prev = QRectF(outer.left() + 8, outer.top() + 8, outer.width() - 16, 76)
        path = QPainterPath()
        path.addRoundedRect(prev, 5, 5)
        p.save()
        p.setClipPath(path)
        if self.kind == "system":
            p.save()
            half = QPainterPath()
            half.moveTo(prev.topLeft())
            half.lineTo(prev.right(), prev.top())
            half.lineTo(prev.left(), prev.bottom())
            half.closeSubpath()
            p.setClipPath(half, Qt.ClipOperation.IntersectClip)
            self._mini(p, prev, False)
            p.restore()
            p.save()
            half2 = QPainterPath()
            half2.moveTo(prev.right(), prev.top())
            half2.lineTo(prev.bottomRight())
            half2.lineTo(prev.left(), prev.bottom())
            half2.closeSubpath()
            p.setClipPath(half2, Qt.ClipOperation.IntersectClip)
            self._mini(p, prev, True)
            p.restore()
        else:
            self._mini(p, prev, self.kind == "dark")
        p.restore()
        p.setPen(QPen(t.border, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(prev, 5, 5)
        icon = {"system": "system", "light": "sun", "dark": "moon"}[self.kind]
        T.draw_icon(p, icon, QRectF(outer.left() + 12, outer.bottom() - 34, 20, 20), t.text)
        p.setPen(t.text)
        f = QFont(self.font())
        f.setWeight(QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Normal)
        p.setFont(f)
        p.drawText(QRectF(outer.left() + 38, outer.bottom() - 36, outer.width() - 44, 24),
                   Qt.AlignmentFlag.AlignVCenter, self.text())


# ---------------------------------------------------------------------------
class Segmented(QWidget):
    """Contrôle segmenté (boutons radio côte à côte)."""
    changed = Signal(int)

    def __init__(self, labels, icons=None):
        super().__init__()
        self.setObjectName("segbox")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons = []
        self.icon_names = icons or [None] * len(labels)
        for i, l in enumerate(labels):
            b = QPushButton(l)
            b.setObjectName("seg")
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(l) + 26)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            lay.addWidget(b)
            self.buttons.append(b)
        self.buttons[0].setChecked(True)
        self.group.idClicked.connect(self.changed.emit)

    def refresh_icons(self):
        for b, n in zip(self.buttons, self.icon_names):
            if n:
                b.setIcon(T.icon(n, T.current.text2))

    def set_index(self, i):
        self.buttons[i].setChecked(True)

    def index(self):
        return self.group.checkedId()


# ---------------------------------------------------------------------------
class ColorButton(QPushButton):
    color_changed = Signal(object)

    def __init__(self, rgb=(255, 255, 255), allow_auto=False):
        super().__init__()
        self.setFixedSize(48, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rgb = None
        self.allow_auto = allow_auto
        self.set_rgb(rgb)
        self.clicked.connect(self._choose)

    def set_rgb(self, rgb):
        self.rgb = tuple(int(v) for v in rgb) if rgb else None
        self.setText("" if self.rgb else tr("auto"))
        self.update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.rgb:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(T.current.border_strong, 1))
            p.setBrush(QColor(*self.rgb))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(6, 6, -6, -6), 3, 3)

    def _choose(self):
        c = QColorDialog.getColor(QColor(*(self.rgb or (255, 255, 255))), self, tr("Choisir une couleur"))
        if c.isValid():
            self.set_rgb((c.red(), c.green(), c.blue()))
            self.color_changed.emit(self.rgb)


# ---------------------------------------------------------------------------
# Visionneuse : vue simple / côte à côte / comparateur à curseur
# ---------------------------------------------------------------------------
class Viewer(QWidget):
    stroke = Signal(float, float, float, bool)  # x, y, rayon (pixels de l'aperçu), début
    stroke_end = Signal()
    picked = Signal(float, float)
    obj_hover = Signal(float, float, str)   # x, y (pixels de l'aperçu), « erase » ou « restore » (Maj)
    obj_leave = Signal()
    obj_click = Signal(float, float, str)
    obj_point = Signal(float, float, int)            # Ctrl+clic : point à inclure (1) / exclure (0)
    obj_box = Signal(float, float, float, float, str, bool)   # rectangle, mode, « ajouter sans appliquer »
    obj_box_hover = Signal(float, float, float, float)
    browse = Signal()
    files_dropped = Signal(list)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setMinimumSize(360, 300)
        self.before = None      # liste de QImage
        self.after = None       # liste de QImage ou None
        self.frame = 0
        self.max_fit = 1.0      # agrandissement max à l'ajustement (taille réelle / taille d'aperçu)
        self.mode = "side"      # "side" | "split"
        self.split = 0.5
        self.bg = "checker"
        self.bg_color = QColor(0, 177, 64)
        self.zoom = 1.0
        self.pan = QPointF(0, 0)
        self.tool = None        # None | "keep" | "erase" | "pick"
        self.brush_px = 30
        self.busy = None        # (texte, fraction 0-1 ou -1)
        self.after_label = None  # libellé de la vue « après » (ex. : aperçu GIF)
        self.obj_overlay = None  # surbrillance de l'objet survolé (QImage, taille de l'aperçu)
        self.sel_markers = []    # points de la sélection en cours : (x, y, 1 inclure / 0 exclure), pixels d'aperçu
        self.sel_box = None      # rectangle de la sélection en cours (pixels d'aperçu)
        self._obj_press = None
        self._obj_drag = None
        self.notice = ""
        self.notice_progress = None  # None : simple message ; 0-1 : barre ; -1 : barre en attente (défilante)
        self.track_info = None       # (texte, fraction) : suivi d'éléments en cours, affiché en haut de la vue
        self.refine_info = None      # (texte, fraction) : qualité supérieure en cours, affichée en haut de la vue
        self.mouse = None
        self._drag = None
        self._split_drag = False
        self._painting = False
        self._drop_hover = False

    # --- données
    def set_media(self, before):
        self.before = before
        self.after = None
        self.frame = 0
        self.zoom, self.pan = 1.0, QPointF(0, 0)
        self.update()

    def set_after(self, after):
        self.after = after
        self.update()

    def set_frame(self, i):
        self.frame = i
        self.update()

    def img_size(self):
        im = self.before[0]
        return im.width(), im.height()

    def _img(self, lst):
        if not lst:
            return None
        return lst[min(self.frame, len(lst) - 1)]

    # --- géométrie
    def panes(self):
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.after is None:
            return [(r, "before")]
        if self.mode == "side":
            gap = 10
            w = (r.width() - gap) / 2
            return [(QRectF(r.left(), r.top(), w, r.height()), "before"),
                    (QRectF(r.left() + w + gap, r.top(), w, r.height()), "after")]
        return [(r, "split")]

    def img_rect(self, pane):
        iw, ih = self.img_size()
        pad = 20
        fit = min((pane.width() - 2 * pad) / iw, (pane.height() - 2 * pad) / ih,
                  self.max_fit if max(iw, ih) > 96 else 8.0)
        s = max(fit, 0.01) * self.zoom
        w, h = iw * s, ih * s
        return QRectF(pane.center().x() - w / 2 + self.pan.x(), pane.center().y() - h / 2 + self.pan.y(), w, h)

    def split_x(self, pane):
        return pane.left() + self.split * pane.width()

    def pane_at(self, pos):
        for pane, kind in self.panes():
            if pane.contains(pos):
                return pane, kind
        return None, None

    def to_image(self, pos, pane):
        ir = self.img_rect(pane)
        iw, ih = self.img_size()
        x = (pos.x() - ir.left()) / ir.width() * iw
        y = (pos.y() - ir.top()) / ir.height() * ih
        return x, y, self.brush_px / ir.width() * iw

    # --- dessin
    def _draw_bg(self, p, r):
        t = T.current
        if self.bg == "checker":
            cell = 10
            pm = QPixmap(cell * 2, cell * 2)
            pm.fill(t.checker[0])
            q = QPainter(pm)
            q.fillRect(0, 0, cell, cell, t.checker[1])
            q.fillRect(cell, cell, cell, cell, t.checker[1])
            q.end()
            b = QBrush(pm)
            p.setBrushOrigin(r.topLeft())
            p.fillRect(r, b)
        else:
            p.fillRect(r, {"white": QColor(255, 255, 255), "black": QColor(0, 0, 0)}.get(self.bg, self.bg_color))

    def _draw_image(self, p, img, ir):
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, ir.width() < img.width() * 2.5)
        p.drawImage(ir, img)

    def _chip(self, p, text, pos, align_right=False):
        t = T.current
        f = QFont(self.font())
        f.setPointSizeF(9)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        fm = QFontMetrics(f)
        w, h = fm.horizontalAdvance(text) + 18, fm.height() + 8
        x = pos.x() - w if align_right else pos.x()
        r = QRectF(x, pos.y(), w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 140) if not t.dark else QColor(0, 0, 0, 170))
        p.drawRoundedRect(r, h / 2, h / 2)
        p.setPen(QColor(255, 255, 255))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    def paintEvent(self, ev):
        t = T.current
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.before:
            self._paint_empty(p)
            return
        for pane, kind in self.panes():
            path = QPainterPath()
            path.addRoundedRect(pane, 8, 8)
            p.save()
            p.setClipPath(path)
            p.fillRect(pane, t.viewer)
            ir = self.img_rect(pane)
            if kind in ("before", "after"):
                img = self._img(self.before if kind == "before" else self.after)
                self._draw_bg(p, ir.intersected(pane))
                self._draw_image(p, img, ir)
                if self.after is not None:
                    self._chip(p, tr("Avant") if kind == "before" else (self.after_label or tr("Après")), QPointF(pane.left() + 12, pane.top() + 12))
                if kind == "after" or self.after is None:
                    self._paint_overlays(p, pane, ir)
            else:  # comparateur
                sx = self.split_x(pane)
                left = QRectF(pane.left(), pane.top(), sx - pane.left(), pane.height())
                right = QRectF(sx, pane.top(), pane.right() - sx, pane.height())
                p.save()
                p.setClipRect(left, Qt.ClipOperation.IntersectClip)
                self._draw_bg(p, ir.intersected(pane))
                self._draw_image(p, self._img(self.before), ir)
                p.restore()
                p.save()
                p.setClipRect(right, Qt.ClipOperation.IntersectClip)
                self._draw_bg(p, ir.intersected(pane))
                self._draw_image(p, self._img(self.after), ir)
                p.restore()
                self._chip(p, tr("Avant"), QPointF(pane.left() + 12, pane.top() + 12))
                self._chip(p, self.after_label or tr("Après"), QPointF(pane.right() - 12, pane.top() + 12), align_right=True)
                self._paint_overlays(p, pane, ir)
                # barre + poignée
                p.setPen(QPen(QColor(0, 0, 0, 60), 4))
                p.drawLine(QPointF(sx, pane.top()), QPointF(sx, pane.bottom()))
                p.setPen(QPen(QColor(255, 255, 255), 2))
                p.drawLine(QPointF(sx, pane.top()), QPointF(sx, pane.bottom()))
                cy = pane.center().y()
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(0, 0, 0, 50))
                p.drawEllipse(QPointF(sx, cy + 1.5), 18, 18)
                p.setBrush(QColor(255, 255, 255))
                p.setPen(QPen(QColor(0, 0, 0, 40), 1))
                p.drawEllipse(QPointF(sx, cy), 17, 17)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(40, 40, 40))
                for d in (-1, 1):
                    tri = QPainterPath()
                    tri.moveTo(sx + d * 4, cy - 5)
                    tri.lineTo(sx + d * 10, cy)
                    tri.lineTo(sx + d * 4, cy + 5)
                    tri.closeSubpath()
                    p.drawPath(tri)
            p.restore()
        if self.tool == "object" and self.obj_overlay is not None:
            self._paint_object(p)
        if self.tool == "object":
            self._paint_selection_marks(p)
        if self.tool == "pick" and self.mouse is not None:
            self._paint_loupe(p)
        # curseur du pinceau
        if self.tool in ("keep", "erase") and self.mouse is not None and self.after is not None:
            pane, kind = self.pane_at(self.mouse)
            if kind in ("after", "split"):
                col = QColor(40, 200, 90) if self.tool == "keep" else QColor(235, 70, 70)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(0, 0, 0, 150), 3))
                p.drawEllipse(self.mouse, self.brush_px, self.brush_px)
                p.setPen(QPen(col, 1.6))
                p.drawEllipse(self.mouse, self.brush_px, self.brush_px)

    def _paint_object(self, p):
        """Surbrillance de l'objet survolé, sur toutes les vues (avant et après)."""
        for pane, kind in self.panes():
            ir = self.img_rect(pane)
            p.save()
            path = QPainterPath()
            path.addRoundedRect(pane, 8, 8)
            p.setClipPath(path)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawImage(ir, self.obj_overlay)
            p.restore()

    def _paint_selection_marks(self, p):
        """Rectangle en cours de tracé, rectangle et points de la sélection en cours."""
        t = T.current
        if self._obj_press is not None and self._obj_drag is not None:
            r = QRectF(self._obj_press[0], self._obj_drag).normalized()
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(0, 0, 0, 160), 3))
            p.drawRect(r)
            pen = QPen(QColor(255, 255, 255), 1.5, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawRect(r)
        if not self.sel_markers and self.sel_box is None:
            return
        for pane, kind in self.panes():
            ir = self.img_rect(pane)
            iw, ih = self.img_size()
            p.save()
            path = QPainterPath()
            path.addRoundedRect(pane, 8, 8)
            p.setClipPath(path)
            if self.sel_box is not None:
                x0, y0, x1, y1 = self.sel_box
                rr = QRectF(ir.left() + x0 / iw * ir.width(), ir.top() + y0 / ih * ir.height(),
                            (x1 - x0) / iw * ir.width(), (y1 - y0) / ih * ir.height())
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.setPen(QPen(QColor(0, 0, 0, 160), 3))
                p.drawRect(rr)
                p.setPen(QPen(QColor(255, 255, 255), 1.5, Qt.PenStyle.DashLine))
                p.drawRect(rr)
            for (x, y, l) in self.sel_markers:
                c = QPointF(ir.left() + x / iw * ir.width(), ir.top() + y / ih * ir.height())
                p.setPen(QPen(QColor(255, 255, 255), 2))
                p.setBrush(QColor(40, 170, 80) if l else QColor(220, 60, 60))
                p.drawEllipse(c, 7, 7)
                p.setPen(QPen(QColor(255, 255, 255), 2))
                p.drawLine(c + QPointF(-3.5, 0), c + QPointF(3.5, 0))
                if l:
                    p.drawLine(c + QPointF(0, -3.5), c + QPointF(0, 3.5))
            p.restore()

    def object_point(self, pos):
        """Point de l'image visé par l'outil de sélection d'objets (dans n'importe quelle vue), ou None."""
        pane, kind = self.pane_at(pos)
        if pane is None or self.after is None:
            return None
        x, y, _ = self.to_image(pos, pane)
        iw, ih = self.img_size()
        if not (0 <= x < iw and 0 <= y < ih):
            return None
        return x, y

    @staticmethod
    def object_mode(modifiers):
        return "restore" if modifiers & Qt.KeyboardModifier.ShiftModifier else "erase"

    def _paint_loupe(self, p):
        """Loupe de la pipette : pixels très agrandis autour du curseur + couleur visée."""
        t = T.current
        pane, kind = self.pane_at(self.mouse)
        if pane is None:
            return
        x, y, _ = self.to_image(self.mouse, pane)
        img = self._img(self.before)
        ix, iy = int(x), int(y)
        if not (0 <= ix < img.width() and 0 <= iy < img.height()):
            return
        n, cell = 13, 9
        size = n * cell
        rad = size / 2
        cx = self.mouse.x()
        cy = self.mouse.y() - rad - 28
        if cy - rad < 4:
            cy = self.mouse.y() + rad + 28
        cx = min(max(cx, rad + 4), self.width() - rad - 4)
        center = QPointF(cx, cy)
        sub = img.copy(ix - n // 2, iy - n // 2, n, n)
        big = sub.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
        circle = QPainterPath()
        circle.addEllipse(center, rad, rad)
        p.save()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawEllipse(center + QPointF(0, 2), rad + 3, rad + 3)
        p.setClipPath(circle)
        top_left = QPointF(cx - rad, cy - rad)
        self._draw_bg(p, QRectF(top_left.x(), top_left.y(), size, size))
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.drawImage(top_left, big)
        p.setPen(QPen(QColor(128, 128, 128, 60), 1))
        for k in range(1, n):
            p.drawLine(QPointF(top_left.x() + k * cell, top_left.y()), QPointF(top_left.x() + k * cell, top_left.y() + size))
            p.drawLine(QPointF(top_left.x(), top_left.y() + k * cell), QPointF(top_left.x() + size, top_left.y() + k * cell))
        c0 = QRectF(top_left.x() + (n // 2) * cell, top_left.y() + (n // 2) * cell, cell, cell)
        p.setPen(QPen(QColor(0, 0, 0), 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(c0.adjusted(-1, -1, 1, 1))
        p.setPen(QPen(QColor(255, 255, 255), 1.5))
        p.drawRect(c0.adjusted(-1, -1, 1, 1))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255), 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(center, rad, rad)
        p.setPen(QPen(QColor(0, 0, 0, 90), 1))
        p.drawEllipse(center, rad + 1.5, rad + 1.5)
        # pastille de couleur
        col = img.pixelColor(ix, iy)
        txt = col.name().upper()
        f = QFont(self.font())
        f.setPointSizeF(9)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        fm = QFontMetrics(f)
        w = fm.horizontalAdvance(txt) + 40
        chip = QRectF(cx - w / 2, cy + rad + 8, w, 24)
        if chip.bottom() > self.height() - 2:
            chip.moveTop(cy - rad - 32)
        p.setPen(QPen(t.border, 1))
        p.setBrush(t.surface)
        p.drawRoundedRect(chip, 12, 12)
        p.setBrush(QColor(col.red(), col.green(), col.blue()))
        p.setPen(QPen(t.border_strong, 1))
        p.drawEllipse(QPointF(chip.left() + 14, chip.center().y()), 6, 6)
        p.setPen(t.text)
        p.drawText(chip.adjusted(26, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter, txt)

    def _paint_track_pill(self, p, pane, info=None, dy=0):
        """Pastille en haut de la vue pendant un calcul en arrière-plan (n'empêche pas de continuer à travailler)."""
        t = T.current
        text, frac = info or self.track_info
        f = QFont(self.font())
        f.setPointSizeF(9.5)
        p.setFont(f)
        fm = QFontMetrics(f)
        w = min(pane.width() - 24, int(fm.horizontalAdvance(text) * 1.08) + 48)
        box = QRectF(pane.center().x() - w / 2, pane.top() + 44 + dy, w, 40)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 50))
        p.drawRoundedRect(box.translated(0, 2), 9, 9)
        p.setPen(QPen(t.border, 1))
        p.setBrush(t.surface)
        p.drawRoundedRect(box, 8, 8)
        p.setPen(t.text)
        p.drawText(QRectF(box.left() + 18, box.top() + 5, box.width() - 36, 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(text, Qt.TextElideMode.ElideRight, int(box.width() - 36)))
        bar = QRectF(box.left() + 18, box.bottom() - 11, box.width() - 36, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(t.border)
        p.drawRoundedRect(bar, 2, 2)
        p.setBrush(t.accent)
        if frac < 0:
            import time as _time
            ph = (_time.time() % 1.6) / 1.6
            seg = bar.width() * 0.3
            x = bar.left() + (bar.width() - seg) * (ph * 2 if ph < 0.5 else 2 - ph * 2)
            p.drawRoundedRect(QRectF(x, bar.top(), seg, 4), 2, 2)
        else:
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(4.0, bar.width() * min(1.0, frac)), 4), 2, 2)

    def _paint_overlays(self, p, pane, ir):
        t = T.current
        if not self.busy:
            dy = 0
            if self.refine_info:
                self._paint_track_pill(p, pane, self.refine_info)
                dy = 48
            if self.track_info:
                self._paint_track_pill(p, pane, self.track_info, dy)
        if self.busy:
            text, frac = self.busy
            p.fillRect(pane, QColor(0, 0, 0, 90))
            f = QFont(self.font())
            f.setPointSizeF(10.5)
            p.setFont(f)
            fm = QFontMetrics(f)
            w = min(max(240, fm.horizontalAdvance(text) + 48), pane.width() - 24)
            box = QRectF(pane.center().x() - w / 2, pane.center().y() - 40, w, 80)
            p.setPen(QPen(t.border, 1))
            p.setBrush(t.surface)
            p.drawRoundedRect(box, 8, 8)
            p.setPen(t.text)
            p.drawText(QRectF(box.left() + 12, box.top() + 12, box.width() - 24, 26), Qt.AlignmentFlag.AlignCenter,
                       fm.elidedText(text, Qt.TextElideMode.ElideRight, int(box.width() - 24)))
            bar = QRectF(box.left() + 24, box.bottom() - 26, box.width() - 48, 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(t.border)
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(t.accent)
            if frac >= 0:
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * min(1, frac), 4), 2, 2)
            else:
                # durée inconnue : un segment qui va et vient (redessiné à chaque message de progression)
                import time as _time
                ph = (_time.time() % 1.6) / 1.6
                seg = bar.width() * 0.3
                x = bar.left() + (bar.width() - seg) * (ph * 2 if ph < 0.5 else 2 - ph * 2)
                p.drawRoundedRect(QRectF(x, bar.top(), seg, 4), 2, 2)
        elif self.notice and self.notice_progress is not None:
            self._paint_progress_card(p, pane)
        elif self.notice:
            f = QFont(self.font())
            f.setPointSizeF(9.5)
            p.setFont(f)
            fm = QFontMetrics(f)
            maxw = max(120, pane.width() - 48)
            flags = Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap
            br = fm.boundingRect(0, 0, int(maxw - 28), 1000, flags, self.notice)
            w, h = br.width() + 28, br.height() + 14
            box = QRectF(pane.center().x() - w / 2, pane.bottom() - h - 14, w, h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(t.accent)
            p.drawRoundedRect(box, min(16, h / 2), min(16, h / 2))
            p.setPen(t.on_accent)
            p.drawText(box.adjusted(14, 7, -14, -7), flags, self.notice)

    def _paint_progress_card(self, p, pane):
        """Carte en bas de la vue : message + barre de progression (sans bloquer l'image)."""
        import time as _time
        t = T.current
        f = QFont(self.font())
        f.setPointSizeF(9.5)
        p.setFont(f)
        fm = QFontMetrics(f)
        w = min(max(320, fm.horizontalAdvance(self.notice) + 40), pane.width() - 32)
        flags = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
        th = fm.boundingRect(0, 0, int(w - 32), 1000, flags, self.notice).height()
        h = th + 34
        box = QRectF(pane.center().x() - w / 2, pane.bottom() - h - 16, w, h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawRoundedRect(box.translated(0, 2), 9, 9)
        p.setPen(QPen(t.border, 1))
        p.setBrush(t.surface)
        p.drawRoundedRect(box, 8, 8)
        p.setPen(t.text)
        p.drawText(QRectF(box.left() + 16, box.top() + 9, box.width() - 32, th), flags, self.notice)
        bar = QRectF(box.left() + 16, box.bottom() - 15, box.width() - 32, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(t.border)
        p.drawRoundedRect(bar, 2, 2)
        p.setBrush(t.accent)
        frac = self.notice_progress
        if frac is not None and frac >= 0:
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(4.0, bar.width() * min(1.0, frac)), 4), 2, 2)
        else:  # attente : un segment qui défile
            seg = bar.width() * 0.3
            pos = (_time.monotonic() * 0.6) % 1.3 - 0.3
            x0 = max(bar.left(), bar.left() + pos * bar.width())
            x1 = min(bar.right(), bar.left() + pos * bar.width() + seg)
            if x1 > x0:
                p.drawRoundedRect(QRectF(x0, bar.top(), x1 - x0, 4), 2, 2)

    def _paint_empty(self, p):
        t = T.current
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(t.viewer)
        p.drawRoundedRect(r, 8, 8)
        inner = r.adjusted(24, 24, -24, -24)
        pen = QPen(t.accent if self._drop_hover else t.border_strong, 1.6, Qt.PenStyle.DashLine)
        pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.setBrush(t.subtle if self._drop_hover else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(inner, 12, 12)
        cx, cy = inner.center().x(), inner.center().y()
        circle = QRectF(cx - 36, cy - 92, 72, 72)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(t.subtle_hover)
        p.drawEllipse(circle)
        T.draw_icon(p, "image", circle.adjusted(18, 18, -18, -18), t.accent)
        f = QFont(self.font())
        f.setPointSizeF(15)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(t.text)
        p.drawText(QRectF(inner.left(), cy - 8, inner.width(), 32), Qt.AlignmentFlag.AlignCenter,
                   tr("Glissez une image ou un GIF ici"))
        f.setPointSizeF(10)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(t.text2)
        p.drawText(QRectF(inner.left(), cy + 28, inner.width(), 24), Qt.AlignmentFlag.AlignCenter,
                   tr("ou cliquez pour parcourir vos fichiers — ou collez une image (Ctrl+V)"))
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(t.text3)
        p.drawText(QRectF(inner.left(), cy + 56, inner.width(), 22), Qt.AlignmentFlag.AlignCenter,
                   tr("PNG · JPG · WebP · GIF · BMP · TIFF — plusieurs fichiers ou dossiers acceptés"))

    # --- souris
    def _near_split(self, pos):
        if self.after is None or self.mode != "split":
            return False
        pane = self.panes()[0][0]
        return abs(pos.x() - self.split_x(pane)) < 14 and pane.contains(pos)

    def mousePressEvent(self, ev):
        pos = ev.position()
        if not self.before:
            if ev.button() == Qt.MouseButton.LeftButton:
                self.browse.emit()
            return
        if ev.button() == Qt.MouseButton.LeftButton:
            if self._near_split(pos):
                self._split_drag = True
                return
            if self.tool == "object":
                pane, _k = self.pane_at(pos)
                if pane is not None and self.after is not None:
                    self._obj_press = (pos, pane, ev.modifiers())
                    self._obj_drag = None
                    return
            pane, kind = self.pane_at(pos)
            if pane is not None and self.tool == "pick":
                x, y, _ = self.to_image(pos, pane)
                self.picked.emit(x, y)
                return
            if pane is not None and self.tool in ("keep", "erase") and kind in ("after", "split"):
                self._painting = True
                self._paint_pane = pane
                self.stroke.emit(*self.to_image(pos, pane), True)
                return
        if self.tool == "object" and ev.button() == Qt.MouseButton.RightButton and \
                ev.modifiers() & Qt.KeyboardModifier.ControlModifier:
            pt = self.object_point(pos)
            if pt:
                self.obj_point.emit(pt[0], pt[1], 0)
            return
        if ev.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._drag = (pos, QPointF(self.pan))
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        self.mouse = pos
        if self._obj_press is not None:
            p0, pane, _m = self._obj_press
            if self._obj_drag is not None or (pos - p0).manhattanLength() > 6:
                self._obj_drag = pos
                b = self._box_image(p0, pos, pane)
                if b:
                    self.obj_box_hover.emit(*b)
            self.update()
            return
        if self._split_drag:
            pane = self.panes()[0][0]
            self.split = min(1.0, max(0.0, (pos.x() - pane.left()) / pane.width()))
        elif self._painting:
            self.stroke.emit(*self.to_image(pos, self._paint_pane), False)
        elif self._drag:
            self.pan = self._drag[1] + (pos - self._drag[0])
        else:
            if self.tool == "object" and not self._near_split(pos):
                pt = self.object_point(pos)
                if pt:
                    self.obj_hover.emit(pt[0], pt[1], self.object_mode(ev.modifiers()))
                elif self.obj_overlay is not None:
                    self.obj_leave.emit()
            if self._near_split(pos):
                self.setCursor(Qt.CursorShape.SplitHCursor)
            elif self.tool == "object":
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            elif self.tool:
                self.setCursor(Qt.CursorShape.CrossCursor)
            elif not self.before:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.unsetCursor()
        self.update()

    def _box_image(self, p0, p1, pane):
        iw, ih = self.img_size()
        a = self.to_image(p0, pane)
        b = self.to_image(p1, pane)
        x0, x1 = sorted((min(max(a[0], 0), iw - 1), min(max(b[0], 0), iw - 1)))
        y0, y1 = sorted((min(max(a[1], 0), ih - 1), min(max(b[1], 0), ih - 1)))
        if x1 - x0 < 3 or y1 - y0 < 3:
            return None
        return x0, y0, x1, y1

    def mouseReleaseEvent(self, ev):
        if self._obj_press is not None:
            p0, pane, mods = self._obj_press
            self._obj_press = None
            mods = ev.modifiers() | mods
            ctrl = bool(mods & Qt.KeyboardModifier.ControlModifier)
            if self._obj_drag is not None:
                b = self._box_image(p0, self._obj_drag, pane)
                self._obj_drag = None
                if b:
                    self.obj_box.emit(*b, self.object_mode(mods), ctrl)
            else:
                pt = self.object_point(p0)
                if pt:
                    if ctrl:
                        self.obj_point.emit(pt[0], pt[1], 1)
                    else:
                        self.obj_click.emit(pt[0], pt[1], self.object_mode(mods))
            self.update()
            return
        if self._painting:
            self._painting = False
            self.stroke_end.emit()
        self._split_drag = False
        if self._drag:
            self._drag = None
            self.unsetCursor()

    def leaveEvent(self, ev):
        self.mouse = None
        if self.tool == "object":
            self.obj_leave.emit()
        self.update()

    def mouseDoubleClickEvent(self, ev):
        if self.before and not self.tool and not self._near_split(ev.position()):
            self.fit()

    def fit(self):
        self.zoom, self.pan = 1.0, QPointF(0, 0)
        self.update()

    def wheelEvent(self, ev):
        if not self.before:
            return
        if self.tool in ("keep", "erase") and ev.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.brush_px = int(min(300, max(2, self.brush_px * (1.1 if ev.angleDelta().y() > 0 else 0.9))))
            self.update()
            return
        pane, _ = self.pane_at(ev.position())
        if pane is None:
            return
        old = self.img_rect(pane)
        f = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
        self.zoom = min(40.0, max(0.2, self.zoom * f))
        new = self.img_rect(pane)
        pos = ev.position()
        rx = (pos.x() - old.left()) / max(old.width(), 1)
        ry = (pos.y() - old.top()) / max(old.height(), 1)
        self.pan += QPointF(pos.x() - (new.left() + rx * new.width()), pos.y() - (new.top() + ry * new.height()))
        self.update()

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()
            self._drop_hover = True
            self.update()

    def dragLeaveEvent(self, ev):
        self._drop_hover = False
        self.update()

    def dropEvent(self, ev):
        self._drop_hover = False
        self.update()
        self.files_dropped.emit([u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()])
